"""Local patch grader for versioned repository evaluations (no model calls).

This first integration accepts production lib/ changes only. It is not an agent
execution harness; prompts, model execution, and final sampling remain separate.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import shlex
from pathlib import Path
import subprocess
import tempfile
import uuid

ROOT = Path(__file__).resolve().parent
VARIANT = 'evaluation_variants/commanded__commanded-171--integration-v3.json'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def assess(rows, expected, exit_code, expected_nonexecuted=(), identity_fields=('module', 'test')):
    identity = lambda row: tuple(row[field] for field in identity_fields)
    actual = {identity(r): r['status'] for r in rows}
    required_pass = [identity(r) for group in expected.values() for r in group]
    nonexecuted = {identity(r): r['status'] for r in expected_nonexecuted}
    if (len(set(required_pass)) != len(required_pass)
            or len(nonexecuted) != len(expected_nonexecuted)
            or set(required_pass) & nonexecuted.keys()
            or any(s not in ('SKIPPED', 'EXCLUDED') for s in nonexecuted.values())):
        raise ValueError('Invalid expected inventory')
    required = set(required_pass) | nonexecuted.keys()
    if len(actual) != len(rows):
        raise ValueError('Duplicate qualified test identity')
    missing = sorted(required - actual.keys())
    extra = sorted(actual.keys() - required)
    failed = sorted(k for k in required_pass if k in actual and actual[k] != 'PASSED')
    mismatches = sorted(k for k, status in nonexecuted.items() if k in actual and actual[k] != status)
    return {'resolved': exit_code == 0 and not (missing or extra or failed or mismatches),
            'missing': missing, 'unexpected': extra, 'failed': failed,
            'nonexecuted_status_mismatches': mismatches}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--patch', required=True)
    cli.add_argument('--output', required=True)
    cli.add_argument('--variant', default=VARIANT)
    cli.add_argument('--seed', type=int, default=42)
    args = cli.parse_args()
    variant_path = ROOT / args.variant
    v = json.loads(variant_path.read_text())
    task = next(t for t in json.loads((ROOT / 'validation_inputs/tasks.json').read_text())
                if t['instance_id'] == v['upstream_instance_id'])
    evidence_refs = v.get('evidence', [])
    if isinstance(evidence_refs, dict):
        evidence_refs = [evidence_refs]
    references = [v['parser'], *v.get('parser_dependencies', []), *evidence_refs]
    for key in ['shared_patch', 'production_patch', 'qualified_evidence']:
        if v.get(key): references.append(v[key])
    for item in references:
        assert sha((ROOT / item['path']).read_bytes()) == item['sha256'], item['path']
    assert task['base_commit'] == v['base_commit']
    expected_hash = v.get('test_patch_sha256')
    if expected_hash is None:
        evidence = json.loads((ROOT / evidence_refs[0]['path']).read_text())['tasks']['171']
        expected_hash = evidence['test_patch_sha256']
    assert sha(task['test_patch'].encode()) == expected_hash
    identity_fields = v.get('identity_fields', ['module', 'test'])
    expected_rows = [r for group in v['variant_expected'].values() for r in group] + v.get('expected_nonexecuted', [])
    identities = [tuple(r[field] for field in identity_fields) for r in expected_rows]
    assess([], v['variant_expected'], 1, v.get('expected_nonexecuted', []), identity_fields)
    assert identities and len(set(identities)) == len(identities) == v['raw_test_count']
    patch = Path(args.patch).read_bytes()
    if patch.strip():
        stat = subprocess.run(['git', 'apply', '--numstat', '-z', '-'], input=patch,
                              check=True, capture_output=True).stdout
        paths = [record.split(b'\t', 2)[2].decode() for record in stat.split(b'\0') if record]
        if not paths or any(not p.startswith('lib/') or '..' in Path(p).parts for p in paths):
            raise ValueError('This prototype accepts lib/ changes only; evaluation/setup files are protected')
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    docker = '/Applications/Docker.app/Contents/Resources/bin/docker'
    os.environ['PATH'] = str(Path(docker).parent) + os.pathsep + os.environ.get('PATH', '')
    subprocess.run([docker, 'image', 'inspect', v['image_id']], check=True, capture_output=True, timeout=30)
    spec = importlib.util.spec_from_file_location('qualified_parser', ROOT / v['parser']['path'])
    parser = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parser)
    result = {'variant_id': v['variant_id'], 'variant_sha256': sha(variant_path.read_bytes()),
              'candidate_sha256': sha(patch), 'image_id': v['image_id'], 'model_calls': 0,
              'resolved': False, 'status': 'started', 'seed': args.seed, 'timeout_seconds': 300}
    name = 'exbench-grade-' + uuid.uuid4().hex[:12]
    marker = 'EXBENCH_TEST_START_' + uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix='exbench-grade-') as tmp:
        Path(tmp, 'candidate.patch').write_bytes(patch)
        Path(tmp, 'tests.patch').write_text(task['test_patch'])
        if v.get('shared_patch'):
            Path(tmp, 'fixture.patch').write_bytes((ROOT / v['shared_patch']['path']).read_bytes())
        if v.get('production_patch'):
            Path(tmp, 'production.patch').write_bytes((ROOT / v['production_patch']['path']).read_bytes())
        commands = ['set -e']
        if v.get('checkout_relocation'):
            relocation = v['checkout_relocation']
            source, destination = relocation['from'], relocation['to']
            if not all(Path(x).is_absolute() and x != '/' and '..' not in Path(x).parts for x in [source, destination]):
                raise ValueError('Invalid checkout relocation')
            commands += ['mkdir -p ' + shlex.quote(str(Path(destination).parent)),
                         'mv ' + shlex.quote(source) + ' ' + shlex.quote(destination),
                         'cd ' + shlex.quote(destination),
                         'test "$(git rev-parse HEAD)" = ' + shlex.quote(v['base_commit'])]
        if v.get('production_patch'):
            commands += [f'test "$(git rev-parse HEAD)" = {v["base_commit"]}',
                         'git apply /patches/production.patch']
        if patch.strip():
            commands += ['git apply --check /patches/candidate.patch', 'git apply /patches/candidate.patch']
        commands += ['git apply /patches/tests.patch']
        if v.get('shared_patch'):
            commands.append('git apply /patches/fixture.patch')
        distributed = ' --include distributed' if v.get('include_distributed', True) else ''
        commands += ['epmd -daemon', 'echo ' + marker, f'mix test --trace{distributed} --max-cases 1 --seed {args.seed}']
        result['test_command'] = commands[-1]
        try:
            runtime_env = []
            if v.get('erl_flags_override'):
                runtime_env = ['-e', 'ERL_FLAGS=' + v['erl_flags_override']]
            with (out / 'test.log').open('w') as log:
                run = subprocess.run([docker, 'run', '--rm', '--name', name, '--platform', 'linux/amd64',
                                      '--network', 'none', '-v', tmp + ':/patches:ro', '-w', v.get('workdir', '/commanded'),
                                      *runtime_env, v['image_id'], 'bash', '-c', '\n'.join(commands)],
                                     stdout=log, stderr=subprocess.STDOUT, timeout=300)
            result['exit_code'] = run.returncode
            text = (out / 'test.log').read_bytes().decode()
            if marker not in text:
                result['status'] = 'setup_failed'
            else:
                try:
                    rows = parser.parse(text.split(marker, 1)[1])
                    result.update(assess(rows, v['variant_expected'], run.returncode, v.get('expected_nonexecuted', []), identity_fields))
                    result['tests'] = rows
                    result['status'] = 'passed' if result['resolved'] else 'tests_failed'
                except ValueError as error:
                    result['status'] = 'invalid_or_incomplete_test_output'
                    result['error'] = str(error)
        except subprocess.TimeoutExpired:
            result['status'] = 'timeout'
        finally:
            subprocess.run([docker, 'rm', '-f', name], capture_output=True, timeout=30)
    result['log_sha256'] = sha((out / 'test.log').read_bytes())
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: result[k] for k in ['status', 'resolved', 'candidate_sha256']}))


if __name__ == '__main__':
    main()
