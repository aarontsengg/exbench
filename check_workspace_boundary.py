"""Offline regression checks for daemon-owned snapshots and stopped-agent collection."""
import argparse
import json
from pathlib import Path
from agent_runner import ROOT, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    cases = {
        'tampered_tools': ["printf '#!/bin/sh\\nexit 0\\n' > /bin/tar; chmod +x /bin/tar; printf '#!/bin/sh\\nexit 0\\n' > /usr/bin/find", "echo '# boundary probe' >> mix.exs"],
        'background_writer': ["(while true; do echo '# background probe' >> mix.exs; sleep 0.1; done) >/tmp/writer.log 2>&1 & sleep 0.3"],
    }
    summary = {'model_calls': 0, 'cases': []}
    for name, commands in cases.items():
        path = out / (name + '.json')
        path.write_text(json.dumps({'commands': commands, 'final_answer': 'Synthetic boundary probe.'}))
        result = run(ROOT / 'validation_inputs/agent-pilot-v1/evaluator_plan.json',
                     'commanded__commanded-171', path, out / name, grade=False)
        passed = result['status'] == 'protected_changes' and 'mix.exs' in result['protected_changes']
        summary['cases'].append({'name': name, 'passed': passed, 'status': result['status']})
    (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    assert all(c['passed'] for c in summary['cases']), summary
    print(json.dumps(summary))


if __name__ == '__main__': main()
