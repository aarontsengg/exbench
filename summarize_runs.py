"""Print one line per agent run, with scoreable runs separated from interrupted ones.

Reads result.json under each run directory. Scoring must use the scoreable rows only; the rest
are provider or transport failures that are re-run under a new attempt number.
"""
import argparse
import json
from pathlib import Path


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--runs', type=Path, default=Path('validation_runs'))
    cli.add_argument('--glob', default='*')
    args = cli.parse_args()
    rows = []
    for path in sorted(args.runs.glob(args.glob + '/result.json')):
        try:
            r = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if 'instance_id' not in r:
            continue
        # A run graded again after a harness fix keeps its original folder; the re-grade wins.
        regrade = path.parent.parent / (path.parent.name + '-regrade') / 'result.json'
        regraded = False
        if regrade.exists():
            try:
                g = json.loads(regrade.read_text())
                r['resolved'], r['grade_status'], regraded = g['resolved'], g['status'], True
                if r.get('status') == 'protected_changes':
                    r['status'] = 'regraded'
            except (OSError, ValueError, KeyError):
                pass
        scoreable = r.get('scoreable')
        if scoreable is None or regraded:  # predates the field, or the re-grade changed the outcome
            from agent_runner import classify_run
            scoreable, _ = classify_run(r.get('status', ''), r.get('resolved', False))
        rows.append({'run': path.parent.name, 'task': r['instance_id'], 'status': r.get('status'),
                     'resolved': bool(r.get('resolved')), 'scoreable': bool(scoreable),
                     'requests': r.get('provider_requests'), 'changed': len(r.get('changed_paths') or []),
                     'usd_bound': r.get('ledger_total_upper_bound_usd'), 'regraded': regraded,
                     'campaign_sha256': (r.get('campaign_sha256') or '')[:8]})
    width = max([len(r['run']) for r in rows], default=3)
    for r in rows:
        mark = 'PASS' if r['resolved'] else ('fail' if r['scoreable'] else ' -- ')
        print(f"{r['run']:<{width}}  {mark}  {r['status']:<22} reqs={r['requests']!s:<5} files={r['changed']}"
              + (f" {r['campaign_sha256']}" if r['campaign_sha256'] else '')
              + ('  [re-graded]' if r['regraded'] else '')
              + ('   [not scoreable]' if not r['scoreable'] else ''))
    for task in sorted({r['task'] for r in rows}):
        scored = [r for r in rows if r['task'] == task and r['scoreable']]
        passed = sum(r['resolved'] for r in scored)
        dropped = sum(1 for r in rows if r['task'] == task and not r['scoreable'])
        print(f"\n{task}: {passed}/{len(scored)} resolved over scoreable runs"
              + (f'; {dropped} interrupted run(s) excluded' if dropped else ''))


if __name__ == '__main__':
    main()
