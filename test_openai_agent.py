import json
from pathlib import Path
import tempfile
import unittest
from openai_agent import AgentStop, Ledger, OpenAIController, OpenAITransport, TASKS


class FakeTransport:
    synthetic = True
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []
    def post(self, route, payload, timeout):
        self.requests.append((route, json.loads(json.dumps(payload))))
        if route.endswith('input_tokens'):
            return {'input_tokens': 100}
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


def reply(items):
    return {'status': 'completed', 'model': 'gpt-6.1-sol', 'service_tier': 'default',
            'usage': {'input_tokens': 100, 'output_tokens': 20}, 'output': items}


def finish():
    return reply([{'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': 'Done.'}]}])


def command(text='pwd'):
    return reply([{'type': 'function_call', 'call_id': 'call1', 'name': 'shell', 'arguments': json.dumps({'command': text})}])


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)
        self.ledger = Ledger(self.out / 'budget.sqlite')

    def test_live_transport_disabled(self):
        with self.assertRaisesRegex(AgentStop, 'live_calls_disabled'):
            OpenAITransport('not-a-key')

    def test_tool_loop_and_final(self):
        transport = FakeTransport([command(), finish()])
        agent = OpenAIController(transport, self.ledger, TASKS[0])
        gen = agent.commands({'instance_id': TASKS[0]}, self.out)
        self.assertEqual(next(gen), 'pwd')
        agent.observe({'exit_code': 7, 'output': 'failed'})
        with self.assertRaises(StopIteration): next(gen)
        self.assertEqual(agent.final_answer, 'Done.')
        self.assertIn('failed', json.dumps(transport.requests[-1]))
        self.assertGreater(self.ledger.total(), 0)

    def test_timeout_keeps_reservation_and_no_retry(self):
        transport = FakeTransport([TimeoutError('unknown billing')])
        agent = OpenAIController(transport, self.ledger, TASKS[0])
        with self.assertRaises(TimeoutError): next(agent.commands({'instance_id': TASKS[0]}, self.out))
        self.assertEqual(agent.calls, 1)
        self.assertGreater(self.ledger.total(), .04)
        reopened = Ledger(self.out / 'budget.sqlite')
        self.assertEqual(reopened.total(), self.ledger.total())
        with self.assertRaisesRegex(AgentStop, 'already_started'): reopened.begin(TASKS[0])
        reopened.begin(TASKS[0], 2)  # a different attempt number is allowed

    def test_per_task_and_global_cap(self):
        for task in TASKS:
            self.ledger.begin(task)
            for _ in range(9): self.ledger.reserve(task, 200000, 4096)
            with self.assertRaisesRegex(AgentStop, 'budget_limit'): self.ledger.reserve(task, 200000, 4096)
        self.assertLessEqual(self.ledger.total(), 10)

    def test_invalid_usage_keeps_reservation(self):
        self.ledger.begin(TASKS[0]); r = self.ledger.reserve(TASKS[0], 100, 10)
        before = self.ledger.total()
        for value in [-1, True, 101]:
            with self.assertRaises(AgentStop): self.ledger.settle(r, {'input_tokens': value, 'output_tokens': 0})
            self.assertEqual(before, self.ledger.total())

    def test_settle_once_and_reasoning_not_double_counted(self):
        self.ledger.begin(TASKS[0]); r = self.ledger.reserve(TASKS[0], 100, 20)
        self.ledger.settle(r, {'input_tokens': 50, 'output_tokens': 10, 'output_tokens_details': {'reasoning_tokens': 9}})
        self.assertAlmostEqual(self.ledger.total(), (50*2500 + 10*10000)/1e9)
        with self.assertRaises(AgentStop): self.ledger.settle(r, {'input_tokens': 50, 'output_tokens': 10})

    def test_cached_input_is_billed_at_the_cached_rate_when_reported(self):
        from openai_agent import CACHED_INPUT_RATE
        ledger = Ledger(self.out / 'cached.sqlite', cached_input_rate=CACHED_INPUT_RATE)
        ledger.begin(TASKS[0]); r = ledger.reserve(TASKS[0], 1000, 20)
        ledger.settle(r, {'input_tokens': 1000, 'output_tokens': 10,
                          'cache_hit_tokens': 800, 'cache_miss_tokens': 200})
        self.assertAlmostEqual(ledger.total(), (800 * CACHED_INPUT_RATE + 200 * 2500 + 10 * 10000) / 1e9)

    def test_inconsistent_cache_split_is_billed_as_all_uncached(self):
        ledger = Ledger(self.out / 'bad-split.sqlite', cached_input_rate=100)
        ledger.begin(TASKS[0]); r = ledger.reserve(TASKS[0], 1000, 20)
        ledger.settle(r, {'input_tokens': 1000, 'output_tokens': 10,
                          'cache_hit_tokens': 900, 'cache_miss_tokens': 50})
        self.assertAlmostEqual(ledger.total(), (1000 * 2500 + 10 * 10000) / 1e9)

    def test_bad_tool_not_executed(self):
        response = command(); response['output'][0]['name'] = 'other'
        agent = OpenAIController(FakeTransport([response]), self.ledger, TASKS[0])
        with self.assertRaisesRegex(AgentStop, 'invalid_tool'): next(agent.commands({'instance_id': TASKS[0]}, self.out))

    def test_incomplete_not_executed(self):
        response = command(); response['status'] = 'incomplete'
        agent = OpenAIController(FakeTransport([response]), self.ledger, TASKS[0])
        with self.assertRaisesRegex(AgentStop, 'incomplete'): next(agent.commands({'instance_id': TASKS[0]}, self.out))

    def test_turn_limit(self):
        agent = OpenAIController(FakeTransport([command()]), self.ledger, TASKS[0], max_turns=1)
        gen = agent.commands({'instance_id': TASKS[0]}, self.out)
        next(gen); agent.observe({'exit_code': 0})
        with self.assertRaisesRegex(AgentStop, 'turn_limit'): next(gen)

    def test_overrun_records_real_spend_and_stops(self):
        self.ledger.begin(TASKS[0]); r = self.ledger.reserve(TASKS[0], 100, 10)
        before = self.ledger.total()
        with self.assertRaisesRegex(AgentStop, 'exceeds_reservation'):
            self.ledger.settle(r, {'input_tokens': 100, 'output_tokens': 5000})
        self.assertGreater(self.ledger.total(), before)
        self.assertAlmostEqual(self.ledger.total(), (100*2500 + 5000*10000)/1e9)
        with self.assertRaises(AgentStop): self.ledger.settle(r, {'input_tokens': 1, 'output_tokens': 1})

    def test_unexpected_model_rejected_after_accounting(self):
        response = command(); response['model'] = 'some-other-model'
        agent = OpenAIController(FakeTransport([response]), self.ledger, TASKS[0])
        with self.assertRaisesRegex(AgentStop, 'unexpected_model'): next(agent.commands({'instance_id': TASKS[0]}, self.out))
        self.assertAlmostEqual(self.ledger.total(), (100*2500 + 20*10000)/1e9)

    def test_dated_snapshot_of_same_model_accepted(self):
        response = command(); response['model'] = 'gpt-6.1-sol-2026-10-01'
        agent = OpenAIController(FakeTransport([response]), self.ledger, TASKS[0])
        self.assertEqual(next(agent.commands({'instance_id': TASKS[0]}, self.out)), 'pwd')

    def test_malformed_tool_arguments_are_controlled_stop(self):
        for bad in ['{not json', '[]', '"x"', json.dumps({'command': 'pwd', 'extra': 1})]:
            response = command(); response['output'][0]['arguments'] = bad
            temp = Ledger(self.out / ('b%d.sqlite' % hash(bad)))
            agent = OpenAIController(FakeTransport([response]), temp, TASKS[0])
            with self.assertRaisesRegex(AgentStop, 'invalid_tool_arguments'):
                next(agent.commands({'instance_id': TASKS[0]}, self.out))


if __name__ == '__main__': unittest.main()
