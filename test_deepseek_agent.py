import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from openai_agent import AgentStop
import deepseek_agent as ds
from deepseek_agent import DeepSeekController, DeepSeekTransport, TASKS, make_ledger


class FakeTransport:
    synthetic = True
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []
    def post(self, route, payload, timeout):
        assert route == 'chat/completions'
        self.requests.append(json.loads(json.dumps(payload)))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


def call(identifier='c1', text='pwd', name='shell', arguments=None):
    return {'id': identifier, 'type': 'function',
            'function': {'name': name, 'arguments': json.dumps({'command': text}) if arguments is None else arguments}}


def reply(content='', calls=None, finish=None, model='deepseek-v4-pro', reasoning='thinking...'):
    message = {'role': 'assistant', 'content': content, 'reasoning_content': reasoning}
    if calls:
        message['tool_calls'] = calls
    return {'id': 'x', 'model': model, 'choices': [{'index': 0, 'finish_reason': finish or ('tool_calls' if calls else 'stop'),
                                                   'message': message}],
            'usage': {'prompt_tokens': 100, 'completion_tokens': 20, 'total_tokens': 120}}


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)
        self.ledger = make_ledger(self.out / 'budget.sqlite')

    def agent(self, responses, **kwargs):
        return DeepSeekController(FakeTransport(responses), self.ledger, TASKS[0], **kwargs)

    def gen(self, agent):
        return agent.commands({'instance_id': TASKS[0]}, self.out)

    def test_gate_refuses_when_disabled(self):
        with mock.patch.object(DeepSeekTransport, 'LIVE_ENABLED', False):
            with self.assertRaisesRegex(AgentStop, 'live_calls_disabled'): DeepSeekTransport('k')

    def test_empty_or_non_string_key_refused_even_when_enabled(self):
        with mock.patch.object(DeepSeekTransport, 'LIVE_ENABLED', True):
            for bad in ['', None, 123]:
                with self.assertRaisesRegex(AgentStop, 'missing_api_key'): DeepSeekTransport(bad)

    def test_only_the_chat_route_is_allowed(self):
        with mock.patch.object(DeepSeekTransport, 'LIVE_ENABLED', True):
            transport = DeepSeekTransport('k')
        with self.assertRaises(ValueError): transport.post('completions', {}, 1)
        with self.assertRaises(ValueError): transport.post('../v1/files', {}, 1)

    def test_tool_loop_passes_reasoning_back_and_accounts_at_upper_bound(self):
        agent = self.agent([reply(calls=[call()], reasoning='plan A'), reply('Done.')])
        g = self.gen(agent)
        self.assertEqual(next(g), 'pwd')
        agent.observe({'exit_code': 7, 'output': 'failed'})
        with self.assertRaises(StopIteration): next(g)
        self.assertEqual(agent.final_answer, 'Done.')
        second = agent.transport.requests[-1]
        self.assertEqual(second['messages'][1]['reasoning_content'], 'plan A')
        self.assertEqual(json.loads(second['messages'][2]['content']),
                         {'exit_code': 7, 'output': 'failed', 'turns_remaining': ds.MAX_TURNS - 1})
        self.assertEqual(second['thinking'], {'type': 'enabled'})
        self.assertEqual(second['max_tokens'], 16384)
        self.assertAlmostEqual(self.ledger.total(), 2 * (100 * 1320 + 20 * 3960) / 1e9)

    def test_agent_is_told_its_budget(self):
        agent = DeepSeekController(FakeTransport([reply('ok')]), self.ledger, TASKS[0], command_seconds=120)
        list(self.gen(agent))
        sent = json.loads(agent.transport.requests[0]['messages'][0]['content'])
        self.assertIn(str(ds.MAX_TURNS), sent['budget'])
        self.assertIn('120', sent['budget'])
        self.assertEqual(sent['instance_id'], TASKS[0])

    def test_reported_cache_split_is_billed_at_the_cache_rate(self):
        response = reply('ok')
        response['usage'] = {'prompt_tokens': 1000, 'completion_tokens': 10,
                             'prompt_cache_hit_tokens': 900, 'prompt_cache_miss_tokens': 100}
        agent = self.agent([response])
        list(self.gen(agent))
        self.assertAlmostEqual(self.ledger.total(), (900 * 44 + 100 * 1320 + 10 * 3960) / 1e9)

    def test_unreported_or_inconsistent_split_is_billed_as_all_miss(self):
        for usage in ({'prompt_tokens': 1000, 'completion_tokens': 10},
                      {'prompt_tokens': 1000, 'completion_tokens': 10,
                       'prompt_cache_hit_tokens': 900, 'prompt_cache_miss_tokens': 50}):
            response = reply('ok'); response['usage'] = usage
            ledger = make_ledger(self.out / ('m%d.sqlite' % id(usage)))
            agent = DeepSeekController(FakeTransport([response]), ledger, TASKS[0])
            list(agent.commands({'instance_id': TASKS[0]}, self.out))
            self.assertAlmostEqual(ledger.total(), (1000 * 1320 + 10 * 3960) / 1e9)

    def test_several_tool_calls_in_one_response_run_in_order(self):
        agent = self.agent([reply(calls=[call('a', 'ls'), call('b', 'pwd')]), reply('ok')])
        g = self.gen(agent)
        self.assertEqual(next(g), 'ls'); agent.observe({'n': 1})
        self.assertEqual(next(g), 'pwd'); agent.observe({'n': 2})
        with self.assertRaises(StopIteration): next(g)
        tool_ids = [m['tool_call_id'] for m in agent.transport.requests[-1]['messages'] if m['role'] == 'tool']
        self.assertEqual(tool_ids, ['a', 'b'])

    def test_one_bad_call_means_nothing_runs(self):
        for bad in [call('b', name='other'), call('b', arguments='{not json'), call('b', arguments='[]'),
                    call('b', arguments=json.dumps({'command': 'x', 'extra': 1}))]:
            agent = DeepSeekController(FakeTransport([reply(calls=[call('a', 'rm -rf x'), bad])]),
                                       make_ledger(self.out / ('l%d.sqlite' % id(bad))), TASKS[0])
            with self.assertRaisesRegex(AgentStop, 'invalid_tool'): next(self.gen(agent))

    def test_incomplete_finish_reasons_stop(self):
        for finish in ['length', 'content_filter', 'insufficient_system_resource', 'aborted']:
            agent = DeepSeekController(FakeTransport([reply('partial', finish=finish)]),
                                       make_ledger(self.out / ('f%s.sqlite' % finish)), TASKS[0])
            with self.assertRaisesRegex(AgentStop, 'incomplete_response'): next(self.gen(agent))

    def test_unexpected_model_rejected_after_accounting(self):
        agent = self.agent([reply(calls=[call()], model='deepseek-flash')])
        with self.assertRaisesRegex(AgentStop, 'unexpected_model'): next(self.gen(agent))
        self.assertAlmostEqual(self.ledger.total(), (100 * 1320 + 20 * 3960) / 1e9)

    def test_dated_or_cased_pro_name_accepted(self):
        agent = self.agent([reply(calls=[call()], model='DeepSeek-V4-Pro-0813')])
        self.assertEqual(next(self.gen(agent)), 'pwd')

    def test_missing_usage_keeps_reservation(self):
        response = reply(calls=[call()]); del response['usage']
        agent = self.agent([response])
        with self.assertRaisesRegex(AgentStop, 'invalid_usage'): next(self.gen(agent))
        self.assertGreater(self.ledger.total(), 0.001)

    def test_timeout_keeps_reservation_and_no_retry(self):
        agent = self.agent([TimeoutError('unknown billing')])
        with self.assertRaises(TimeoutError): next(self.gen(agent))
        self.assertEqual(agent.calls, 1)
        self.assertGreater(self.ledger.total(), .06)       # 16,384 output tokens at the output rate alone
        with self.assertRaisesRegex(AgentStop, 'already_started'): make_ledger(self.out / 'budget.sqlite').begin(TASKS[0])

    def test_attempts_are_numbered_and_never_repeat(self):
        ledger = make_ledger(self.out / 'attempts.sqlite')
        ledger.begin(TASKS[0], 1); ledger.begin(TASKS[0], 2); ledger.begin(TASKS[1], 1)
        with self.assertRaisesRegex(AgentStop, 'already_started'): ledger.begin(TASKS[0], 2)
        for bad in (0, 21, '1', True, None):
            with self.assertRaisesRegex(AgentStop, 'invalid_attempt'): ledger.begin(TASKS[1], bad)

    def test_oversized_context_stops_before_spending(self):
        agent = DeepSeekController(FakeTransport([]), self.ledger, TASKS[0])
        with self.assertRaisesRegex(AgentStop, 'context_limit'):
            next(agent.commands({'instance_id': TASKS[0], 'pad': 'x' * (ds.MAX_BODY_BYTES + 1)}, self.out))
        self.assertEqual(self.ledger.total(), 0)
        self.assertEqual(agent.calls, 0)

    def test_budget_caps(self):
        for task in TASKS:
            self.ledger.begin(task)
            with self.assertRaisesRegex(AgentStop, 'budget_limit'):
                for _ in range(100): self.ledger.reserve(task, ds.LEDGER_MAX_INPUT, ds.MAX_OUTPUT)
        self.assertLessEqual(self.ledger.total(), 8)

    def test_cache_usage_recorded_and_estimated(self):
        first = reply(calls=[call()]); first['usage'] = {'prompt_tokens': 100, 'completion_tokens': 20,
            'prompt_cache_hit_tokens': 0, 'prompt_cache_miss_tokens': 100,
            'completion_tokens_details': {'reasoning_tokens': 15}}
        second = reply('Done.'); second['usage'] = {'prompt_tokens': 200, 'completion_tokens': 10,
            'prompt_cache_hit_tokens': 150, 'prompt_cache_miss_tokens': 50}
        agent = self.agent([first, second])
        g = self.gen(agent); next(g); agent.observe({'exit_code': 0})
        with self.assertRaises(StopIteration): next(g)
        lines = [json.loads(l) for l in (self.out / 'usage.jsonl').read_text().splitlines()]
        self.assertEqual([l['cache_hit_tokens'] for l in lines], [0, 150])
        self.assertEqual(lines[0]['reasoning_tokens'], 15)
        summary = agent.usage_summary()
        self.assertEqual(summary['cache_hit_rate'], round(150 / 300, 4))
        expected = (150 * 44 + 150 * 1320 + 30 * 3960) / 1e9
        self.assertAlmostEqual(summary['estimated_cost_usd_peak'], expected, places=4)
        self.assertAlmostEqual(summary['estimated_cost_usd_offpeak'], expected / 2, places=4)
        self.assertLess(summary['estimated_cost_usd_peak'], self.ledger.total())  # estimate never exceeds the enforced bound

    def test_missing_or_inconsistent_cache_fields_count_as_misses(self):
        agent = self.agent([reply(calls=[call()])])  # default usage has no cache fields
        next(self.gen(agent))
        self.assertEqual(agent.usage[0]['cache_hit_tokens'], 0)
        self.assertEqual(agent.usage[0]['cache_miss_tokens'], 100)
        self.assertFalse(agent.usage[0]['cache_fields_valid'])

    def test_turn_limit(self):
        agent = self.agent([reply(calls=[call()])], max_turns=1)
        g = self.gen(agent)
        next(g); agent.observe({'exit_code': 0})
        with self.assertRaisesRegex(AgentStop, 'turn_limit'): next(g)


if __name__ == '__main__': unittest.main()
