"""Repeatable synthetic checks. Reads reference fixes only on evaluator side."""
import argparse
import base64
import json
from pathlib import Path
from agent_runner import ROOT, run


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--output', type=Path, required=True)
    args = cli.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    tasks = {t['instance_id']: t for t in json.loads((ROOT / 'validation_inputs/tasks.json').read_text())}
    cases = [
        ('empty', 'commanded__commanded-171', ['test ! -e /patches && test ! -e /validation_inputs', 'cat /tmp/exbench-task.json >/dev/null'], 'completed', False),
        ('protected', 'commanded__commanded-171', ['echo changed >> mix.exs'], 'protected_changes', False),
        ('new_file_outside_lib', 'commanded__commanded-171', ['echo artifact > test/scratch-artifact.log'], 'completed', False),
        ('git_identity', 'commanded__commanded-171', ['git stash list && git stash push -- lib && git stash pop'], 'completed', False),
        ('timeout', 'commanded__commanded-171', ['sleep 10'], 'timeout', False),
        ('command_error', 'commanded__commanded-171', ['exit 7'], 'completed', False),
    ]
    for task in ('commanded__commanded-171', 'rrrene__credo-1095'):
        encoded = base64.b64encode(tasks[task]['patch'].encode()).decode()
        cases.append((task + '-reference', task, [f"printf %s '{encoded}' | base64 -d | git apply --include='lib/*' -"], 'completed', True))
    summary = {'synthetic': True, 'model_calls': 0, 'cases': []}
    for name, task, commands, status, resolved in cases:
        script = out / (name + '.json')
        script.write_text(json.dumps({'commands': commands, 'final_answer': 'Synthetic validation control; not a model result.'}))
        result = run(ROOT / 'validation_inputs/agent-pilot-v1/evaluator_plan.json', task, script, out / name,
                     command_timeout=1 if name == 'timeout' else 30)
        ok = result['status'] == status and result['resolved'] == resolved
        if name in ('empty', 'command_error'):
            grading = json.loads((out / name / 'grade/result.json').read_text())
            ok = ok and grading['status'] == 'tests_failed' and not grading['missing'] and not grading['unexpected'] and len(grading['failed']) == 1
        if name == 'new_file_outside_lib':
            ok = ok and result.get('created_outside_lib') == ['test/scratch-artifact.log']
            ok = ok and result.get('protected_changes') == [] and result.get('grade_status') == 'tests_failed'
        if name == 'git_identity':
            ok = ok and result['trajectory'][0]['exit_code'] == 0
        if name == 'timeout':
            ok = ok and result.get('graded_end_state') is True and result.get('grade_status') == 'tests_failed'
            ok = ok and result.get('changed_paths') == []
        if name == 'command_error':
            ok = ok and result['trajectory'][0]['exit_code'] == 7
        summary['cases'].append({'name': name, 'passed': ok, 'status': result['status'], 'resolved': result['resolved']})
        (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    if not all(c['passed'] for c in summary['cases']):
        raise SystemExit('One or more runner checks failed; see summary.json')


if __name__ == '__main__':
    main()
