"""Offline Responses-style controller -> Docker -> grader smoke test."""
import argparse
import json
from pathlib import Path
from agent_runner import ROOT, run
from openai_agent import Ledger, OpenAIController, TASKS


class FakeProvider:
    synthetic = True
    def __init__(self):
        self.calls = 0
    def post(self, route, payload, timeout):
        if route.endswith('input_tokens'):
            return {'input_tokens': 1000}
        self.calls += 1
        if self.calls == 1:
            output = [{'type': 'function_call', 'call_id': 'fake-1', 'name': 'shell',
                       'arguments': json.dumps({'command': "printf 'exbench-observation-check'"})}]
        else:
            observation = payload['input'][-1]
            assert observation['type'] == 'function_call_output'
            assert 'exbench-observation-check' in observation['output']
            output = [{'type': 'message', 'role': 'assistant', 'content': [
                {'type': 'output_text', 'text': 'Synthetic controller received the command output. No fix attempted.'}]}]
        return {'status': 'completed', 'service_tier': 'default', 'model': 'gpt-6.1-sol',
                'usage': {'input_tokens': 1000, 'output_tokens': 100}, 'output': output}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    ledger = Ledger(args.output / 'synthetic-budget.sqlite')
    controller = OpenAIController(FakeProvider(), ledger, TASKS[0])
    result = run(ROOT / 'validation_inputs/agent-pilot-v1/evaluator_plan.json', TASKS[0], None,
                 args.output / 'attempt', max_commands=30, wall_timeout=1200, controller=controller)
    assert result['status'] == 'completed', result.get('error')
    assert result['model_calls'] == 0 and result['provider_requests'] == 2
    assert not result['resolved'] and result['grade_status'] == 'tests_failed'
    grading = json.loads((args.output / 'attempt/grade/result.json').read_text())
    assert len(grading['failed']) == 1 and not grading['missing'] and not grading['unexpected']
    summary = {'passed': True, 'synthetic': True, 'model_calls': 0, 'provider_requests': 2,
               'grade_status': result['grade_status'], 'expected_failures': len(grading['failed']),
               'simulated_upper_bound_usd': ledger.total()}
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary))


if __name__ == '__main__': main()
