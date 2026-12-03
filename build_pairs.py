"""Mechanical OTP/control classification used to cross-check the hand-tagged sample.

NOT the selection rule: the sample lives in candidate_pairs.json (MILP, seed 42, hand reviewed).

Deterministic and evidence-carrying: every classification records which criteria groups fired and
on which lines, so the label can be re-derived without rerunning this. See SAMPLE_CROSSCHECK.md.
Classification reads the reference patch, which the agent never sees, and is frozen before any run.
"""
import argparse
import collections
import json
import re
from pathlib import Path

# The four criteria groups of the adopted rule. A task is OTP when >= 2 distinct groups fire.
GROUPS = {
    'behaviour': [r'\bhandle_call\(', r'\bhandle_cast\(', r'\bhandle_info\(', r'\bhandle_continue\(',
                  r'\bterminate\(', r'\bcode_change\(', r'use\s+GenServer', r'use\s+Supervisor',
                  r'use\s+DynamicSupervisor', r'use\s+GenStage', r'@behaviour\s+(GenServer|Supervisor|GenStage)',
                  r':gen_statem'],
    'supervision': [r'\bchild_spec\(', r'\bSupervisor\.', r'\bDynamicSupervisor\.', r'restart:\s*:',
                    r'strategy:\s*:one_for_|strategy:\s*:rest_for_|strategy:\s*:simple_one_for_'],
    'lifecycle': [r'\bspawn(_link|_monitor)?\(', r'\bProcess\.(monitor|demonitor|link|unlink|exit|send_after|alive\?)',
                  r'\bGenServer\.(call|cast|reply|start|start_link|stop)', r'\breceive\s+do', r'\bsend\(',
                  r'\bTask\.(async|await|start|start_link|Supervisor)'],
    'shared_state': [r':ets\.', r'\bRegistry\.', r'\bAgent\.', r':persistent_term', r':global\.'],
}


def changed_lib_lines(patch):
    """Added and removed lines belonging to hunks of lib/ files."""
    lines, keep = [], False
    for line in (patch or '').splitlines():
        if line.startswith('diff --git '):
            match = re.match(r'diff --git a/(\S+)', line)
            keep = bool(match) and match.group(1).startswith('lib/')
        elif keep and line[:1] in '+-' and not line.startswith(('+++', '---')):
            lines.append(line[1:])
    return lines


def classify(patch):
    lines = changed_lib_lines(patch)
    body = '\n'.join(lines)
    evidence = {}
    for group, patterns in GROUPS.items():
        hits = sorted({line.strip()[:120] for line in lines
                       if any(re.search(p, line) for p in patterns)})
        if hits:
            evidence[group] = hits[:3]
    if not lines:
        return 'excluded_no_lib_change', evidence
    if len(evidence) >= 2:
        return 'otp', evidence
    if len(evidence) == 1:
        return 'excluded_single_signal', evidence
    return 'control', evidence


def lib_files(patch):
    return [f for f in re.findall(r'^diff --git a/(\S+)', patch or '', re.M) if f.startswith('lib/')]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--parquet', default='train.parquet')
    cli.add_argument('--out', type=Path, default=Path('sample/mechanical_crosscheck_pairs.json'))
    cli.add_argument('--max-per-repo', type=int, default=4)
    cli.add_argument('--file-tolerance', type=int, default=1)
    cli.add_argument('--line-ratio', type=float, default=2.0)
    args = cli.parse_args()

    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    table = pq.read_table(args.parquet, columns=['instance_id', 'language', 'repo', 'patch', 'base_commit',
                                                 'created_at', 'image_name', 'problem_statement'])
    table = table.filter(pc.equal(table.column('language'), 'elixir'))
    tasks = []
    for row in zip(*[table.column(c).to_pylist() for c in
                     ('instance_id', 'repo', 'patch', 'base_commit', 'created_at', 'image_name', 'problem_statement')]):
        iid, repo, patch, base, created, image, statement = row
        label, evidence = classify(patch)
        tasks.append({'instance_id': iid, 'repo': repo, 'project': repo.split('/')[-1].lower(),
                      'label': label, 'evidence': evidence, 'base_commit': base, 'created_at': str(created),
                      'image_name': image, 'lib_files': len(lib_files(patch)),
                      'changed_lines': len(changed_lib_lines(patch)),
                      'statement_chars': len(statement or '')})

    # A project renamed its org keeps one identity: same codebase, so same-repo matching still holds.
    orgs = collections.defaultdict(set)
    for t in tasks:
        orgs[t['project']].add(t['repo'])
    renamed = {p: sorted(r) for p, r in orgs.items() if len(r) > 1}

    counts = collections.Counter(t['label'] for t in tasks)
    pairs, unpaired = [], []
    for project in sorted({t['project'] for t in tasks}):
        otp = sorted([t for t in tasks if t['project'] == project and t['label'] == 'otp'],
                     key=lambda t: (-len(t['evidence']), t['instance_id']))
        controls = [t for t in tasks if t['project'] == project and t['label'] == 'control']
        # Feasible edges only: the rule's tolerance is files within +/-1 and changed lines within 2x.
        edges = []
        for task in otp:
            for control in controls:
                files_gap = abs(control['lib_files'] - task['lib_files'])
                lo, hi = sorted((task['changed_lines'], control['changed_lines']))
                ratio = hi / max(lo, 1)
                if files_gap <= args.file_tolerance and ratio <= args.line_ratio:
                    edges.append((files_gap, round(ratio, 3), task['instance_id'], control['instance_id'],
                                  task, control))
        edges.sort(key=lambda e: (e[0], e[1], e[2], e[3]))
        taken_otp, taken_control, made = set(), set(), 0
        for files_gap, ratio, otp_id, control_id, task, control in edges:
            if made >= args.max_per_repo or otp_id in taken_otp or control_id in taken_control:
                continue
            taken_otp.add(otp_id); taken_control.add(control_id); made += 1
            pairs.append({'project': project, 'otp': task, 'control': control,
                          'match': {'lib_files': [task['lib_files'], control['lib_files']],
                                    'changed_lines': [task['changed_lines'], control['changed_lines']],
                                    'file_gap': files_gap, 'line_ratio': ratio}})
        for task in otp:
            if task['instance_id'] in taken_otp:
                continue
            if made >= args.max_per_repo:
                reason = 'per-project cap'
            elif not any(c for c in controls):
                reason = 'no control available in project'
            else:
                reason = 'no control within matching tolerance'
            unpaired.append({'instance_id': task['instance_id'], 'reason': reason,
                             'lib_files': task['lib_files'], 'changed_lines': task['changed_lines']})
    out = {'rule': 'SAMPLE_CROSSCHECK.md (adopted 2026-12-02)', 'source': args.parquet,
           'elixir_tasks': len(tasks), 'label_counts': dict(counts), 'max_per_repo': args.max_per_repo,
           'tolerance': {'file_gap': args.file_tolerance, 'line_ratio': args.line_ratio},
           'renamed_projects': renamed, 'pairs': pairs, 'unpaired_otp': unpaired}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2, sort_keys=False) + '\n')

    print(f"elixir tasks {len(tasks)}  " + '  '.join(f'{k}={v}' for k, v in sorted(counts.items())))
    if renamed:
        print('same project under more than one org:', renamed)
    print(f'\npairs formed: {len(pairs)} (cap {args.max_per_repo} per project)')
    for p in pairs:
        m = p['match']
        print(f"  {p['project']:<16} {p['otp']['instance_id']:<34} <-> {p['control']['instance_id']:<34} "
              f"files {m['lib_files'][0]}/{m['lib_files'][1]}  lines {m['changed_lines'][0]}/{m['changed_lines'][1]}"
              f"  (x{m['line_ratio']})")
    if unpaired:
        print('\nOTP tasks left unpaired:')
        for u in unpaired:
            print(f"  {u['instance_id']:<34} {u['reason']}")


if __name__ == '__main__':
    main()
