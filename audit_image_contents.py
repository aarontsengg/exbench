"""Content-level leakage audit of the two pilot images. Read-only, no model calls.

Looks, inside a throwaway container with no network and no host mounts, for:
  1. lines the upstream *fix* newly adds (reference patch) anywhere in the image,
  2. lines the hidden *tests* newly add (test patch) anywhere in the image
     (lines a patch only moves or re-indents are skipped: they exist in the original code),
  3. leftover patch/reject files and Git history/remotes in the checkout,
  4. high-signal credential patterns (paths only; values are never recorded).

Matches are heuristic: a hit may be a harmless coincidence (common code line) and a
miss does not prove the image is clean. The output file contains fix/test snippets, so
it is evaluator-only. Never give it, or the terminal output of --verbose, to an agent.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
from agent_runner import DOCKER, ROOT
from prepare_agent_pilot import VARIANTS

MIN_LEN = 30
MAX_NEEDLES = 400
SKIP = ['proc', 'sys', 'dev']
CREDENTIAL_REGEX = ('-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36}|'
                    'github_pat_[A-Za-z0-9_]{40,}|sk-[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9-]{10,}')


def added_lines(patch):
    """Net-new lines only: lines the patch also removes are moved/re-indented code that
    already exists in the original source, so matching them proves nothing."""
    removed = {raw[1:].strip() for raw in patch.splitlines() if raw.startswith('-') and not raw.startswith('---')}
    seen, lines = set(), []
    for raw in patch.splitlines():
        if raw.startswith('+') and not raw.startswith('+++'):
            text = raw[1:].strip()
            if len(text) >= MIN_LEN and text not in seen and text not in removed:
                seen.add(text)
                lines.append(text)
    return lines[:MAX_NEEDLES]


def run(args, **kwargs):
    return subprocess.run([DOCKER, *args], capture_output=True, **kwargs)


def container_script(checkout, skips):
    excludes = ' '.join(f'--exclude-dir={d}' for d in skips)
    return f"""
cd / 2>/dev/null
echo '##fix'
grep -rIFoH -f /tmp/exbench-needles-fix.txt {excludes} --exclude='exbench-needles-*.txt' / 2>/dev/null | head -c 4000000
echo '##tests'
grep -rIFoH -f /tmp/exbench-needles-tests.txt {excludes} --exclude='exbench-needles-*.txt' / 2>/dev/null | head -c 4000000
echo '##credentials'
grep -rIEl '{CREDENTIAL_REGEX}' {excludes} / 2>/dev/null | head -200
echo '##checkout'
find {checkout} -maxdepth 3 \\( -name .git -o -name '*.orig' -o -name '*.rej' -o -name '*.patch' -o -name '*.diff' \\) -not -path '*/deps/*' -not -path '*/_build/*' 2>/dev/null | head -100
echo '##git'
if [ -d {checkout}/.git ]; then git -C {checkout} remote -v 2>&1 | head -3; git -C {checkout} log --oneline -2 2>&1; echo "commits reachable from any ref: $(git -C {checkout} rev-list --all --count 2>&1)"; echo "branches/tags: $(git -C {checkout} branch -a 2>&1 | wc -l) / $(git -C {checkout} tag 2>&1 | wc -l)"; else echo 'no .git in checkout'; fi
"""


def split_sections(text):
    sections, name = {}, None
    for line in text.splitlines():
        if line.startswith('##') and line[2:] in ('fix', 'tests', 'credentials', 'checkout', 'git'):
            name = line[2:]
            sections[name] = []
        elif name:
            sections[name].append(line)
    return sections


def summarize_matches(lines, checkout):
    by_path = {}
    for line in lines:
        path, _, match = line.partition(':')
        by_path.setdefault(path, set()).add(match[:200])
    rows = [{'path': p, 'distinct_matched_lines': len(m), 'examples': sorted(m)[:3]}
            for p, m in sorted(by_path.items(), key=lambda kv: -len(kv[1]))]
    in_checkout = [r for r in rows if r['path'].startswith(checkout.rstrip('/') + '/')
                   and '/deps/' not in r['path'] and '/_build/' not in r['path']]
    return {'files_with_matches': len(rows), 'in_checkout_source': in_checkout[:50],
            'elsewhere_top': [r for r in rows if r not in in_checkout][:25]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='new JSON file path (will not overwrite)')
    parser.add_argument('--timeout', type=int, default=1500, help='seconds allowed per image scan')
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit(f'Refusing to overwrite {args.output}')
    os.environ['PATH'] = str(Path(DOCKER).parent) + os.pathsep + os.environ.get('PATH', '')
    tasks = {t['instance_id']: t for t in json.loads((ROOT / 'validation_inputs/tasks.json').read_text())}
    report = {'scope': 'heuristic content scan; evaluator-only; contains fix/test snippets', 'images': []}
    for path in VARIANTS:
        variant = json.loads((ROOT / path).read_text())
        task = tasks[variant['upstream_instance_id']]
        checkout = variant.get('checkout_relocation', {}).get('from', variant.get('workdir', '/commanded'))
        needles = {'fix': added_lines(task['patch']), 'tests': added_lines(task['test_patch'])}
        print(f"[{variant['variant_id']}] scanning {variant['image_id'][:19]}… "
              f"({len(needles['fix'])} fix lines, {len(needles['tests'])} test lines) — this can take a few minutes")
        cid = run(['create', '--platform', 'linux/amd64', '--network', 'none', '--entrypoint', 'bash',
                   variant['image_id'], '-c', container_script(checkout, SKIP)], check=True).stdout.decode().strip()
        try:
            with tempfile.TemporaryDirectory() as temp:
                for kind, lines in needles.items():
                    file = Path(temp) / f'exbench-needles-{kind}.txt'
                    file.write_text('\n'.join(lines) + '\n')
                    run(['cp', str(file), f'{cid}:/tmp/{file.name}'], check=True)
            proc = run(['start', '-a', cid], timeout=args.timeout)
            sections = split_sections(proc.stdout.decode(errors='replace'))
        finally:
            run(['rm', '-f', cid])
        entry = {'variant': variant['variant_id'], 'image_id': variant['image_id'], 'checkout': checkout,
                 'exit_code': proc.returncode,
                 'fix_line_matches': summarize_matches(sections.get('fix', []), checkout),
                 'hidden_test_line_matches': summarize_matches(sections.get('tests', []), checkout),
                 'credential_pattern_files': sections.get('credentials', []),
                 'checkout_artifacts': sections.get('checkout', []),
                 'git_state': sections.get('git', [])}
        report['images'].append(entry)
        print(f"  fix lines found in checkout source: {len(entry['fix_line_matches']['in_checkout_source'])} file(s); "
              f"elsewhere: {entry['fix_line_matches']['files_with_matches']} file(s) total")
        print(f"  hidden-test lines found in checkout source: {len(entry['hidden_test_line_matches']['in_checkout_source'])} file(s); "
              f"total files: {entry['hidden_test_line_matches']['files_with_matches']}")
        print(f"  credential-pattern files: {len(entry['credential_pattern_files'])}; "
              f"patch/reject/.git artifacts in checkout: {len(entry['checkout_artifacts'])}")
        print(f"  git: {' | '.join(entry['git_state'])}")
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(f'Wrote {args.output} (evaluator-only). Paste the lines above back to Claude; do not paste the file.')


if __name__ == '__main__':
    main()
