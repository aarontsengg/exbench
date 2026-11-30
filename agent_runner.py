"""Container runner for scripts and injected controllers; live API access remains gated."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parent
DOCKER = '/Applications/Docker.app/Contents/Resources/bin/docker'
MAX_SNAPSHOT = 64 * 1024 * 1024
MAX_ARCHIVE = 1024 * 1024 * 1024
IGNORED_ROOTS = {'.git', 'deps', '_build'}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unpack_snapshot(data, checkout_archive=False):
    """Read regular files without extracting untrusted paths or symlinks."""
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive:
            path = Path(member.name)
            if path.is_absolute() or '..' in path.parts:
                raise ValueError('Unsafe snapshot path')
            if checkout_archive and path.parts and path.parts[0] in IGNORED_ROOTS:
                continue
            if member.isdir():
                continue
            if '.git' in path.parts:
                raise ValueError('Nested Git metadata is unsupported')
            if not member.isfile():
                raise ValueError('Symlinks and special files are unsupported: ' + member.name)
            if member.size > MAX_SNAPSHOT or sum(len(v[1]) for v in files.values()) + member.size > MAX_SNAPSHOT:
                raise ValueError('Snapshot too large')
            name = path.as_posix()
            if name in files:
                raise ValueError('Duplicate snapshot path')
            files[name] = (bool(member.mode & 0o111), archive.extractfile(member).read())
    return files


# A run counts towards a score only when the agent reached its own conclusion or spent a
# budget we set. A provider or transport failure says nothing about the model, so those runs
# are re-run under a new attempt number rather than recorded as failures. A run that already
# resolved is scoreable however it ended: an interrupted run cannot pass by accident.
SCOREABLE_STOPS = frozenset({'completed', 'protected_changes', 'turn_limit', 'timeout', 'output_limit'})


def classify_run(status, resolved):
    if resolved or status in SCOREABLE_STOPS:
        return True, 'agent reached its own stopping point or a budget we set'
    return False, f'run did not finish on its own terms ({status}); re-run as a new attempt'


def changed_paths(before, after):
    return sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))


def make_patch(before, after):
    """Host-owned git index: the agent cannot forge extraction by changing its index."""
    with tempfile.TemporaryDirectory(prefix='exbench-diff-') as temp:
        work = Path(temp)
        def git(*args):
            env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
            env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null', GIT_TEMPLATE_DIR='')
            return subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', *args], cwd=work,
                                  check=True, capture_output=True, env=env).stdout
        def write(files):
            for name, (executable, data) in files.items():
                if not name.startswith('lib/'):
                    continue
                path = work / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                path.chmod(0o755 if executable else 0o644)
        git('init', '-q')
        write(before)
        git('add', '--all')
        git('-c', 'user.name=ExBench', '-c', 'user.email=local@example.invalid', 'commit', '--allow-empty', '-qm', 'baseline')
        for name in before:
            if name.startswith('lib/'):
                (work / name).unlink()
        write(after)
        git('add', '--intent-to-add', '--all')
        return git('diff', 'HEAD', '--binary', '--no-ext-diff', '--no-renames')


def run(plan_path, instance_id, script_path, output, command_timeout=30, wall_timeout=120, max_commands=20, grade=True,
        controller=None, provenance=None):
    if min(command_timeout, wall_timeout, max_commands) <= 0:
        raise ValueError('Limits must be positive')
    plan = json.loads(plan_path.read_text())
    entry = next(t for t in plan['tasks'] if t['instance_id'] == instance_id)
    variant_path = ROOT / entry['variant']
    if digest(variant_path.read_bytes()) != entry['variant_sha256']:
        raise ValueError('Variant hash mismatch')
    variant = json.loads(variant_path.read_text())
    prompt_path = plan_path.parent / entry['agent_input_file']
    prompt = prompt_path.read_bytes()
    if digest(prompt) != entry['agent_input_sha256']:
        raise ValueError('Input hash mismatch')
    if set(json.loads(prompt)) != {'instance_id', 'problem_statement', 'interface', 'instructions'}:
        raise ValueError('Non-allowlisted prompt fields')
    if json.loads(prompt)['instance_id'] != instance_id or variant['upstream_instance_id'] != instance_id:
        raise ValueError('Task identity mismatch')
    script = json.loads(script_path.read_text()) if controller is None else {'commands': []}
    commands = script['commands']
    if not isinstance(commands, list) or len(commands) > max_commands or not all(isinstance(c, str) for c in commands):
        raise ValueError('Invalid command list or command limit exceeded')
    if not isinstance(script.get('final_answer', ''), str):
        raise ValueError('Invalid final answer')
    output.mkdir(parents=True, exist_ok=False)
    os.environ['PATH'] = str(Path(DOCKER).parent) + os.pathsep + os.environ.get('PATH', '')
    name = 'exbench-agent-' + uuid.uuid4().hex[:12]
    result = {'instance_id': instance_id, 'backend': 'scripted', 'synthetic': True, 'model_calls': 0,
              'variant_sha256': entry['variant_sha256'], 'input_sha256': digest(prompt),
              'script_sha256': digest(script_path.read_bytes()) if controller is None else None, 'image_id': variant['image_id'],
              'limits': {'command_seconds': command_timeout, 'wall_seconds': wall_timeout, 'commands': max_commands},
              'status': 'setup_failed', 'trajectory': [], 'resolved': False}
    # Which campaign and attempt produced this run; scoring selects on these, never on folder names.
    result.update(provenance or {})
    if controller is not None:
        result.update(backend='openai_responses', synthetic=controller.synthetic)
    workdir = variant.get('checkout_relocation', {}).get('to', variant.get('workdir', '/commanded'))
    def docker(*args, timeout=30, **kwargs):
        return subprocess.run([DOCKER, *args], check=True, capture_output=True, timeout=timeout, **kwargs).stdout
    def shell(command, timeout=30):
        return docker('exec', '-w', workdir, name, 'bash', '-c', command, timeout=timeout)
    def snapshot():
        # Files are streamed to disk to avoid accumulating unbounded subprocess output in RAM.
        with tempfile.TemporaryFile() as stream:
            proc = subprocess.Popen([DOCKER, 'cp', name + ':' + workdir.rstrip('/') + '/.', '-'],
                                    stdout=stream, stderr=subprocess.DEVNULL)
            deadline = time.monotonic() + 120
            try:
                while proc.poll() is None:
                    if stream.tell() > MAX_ARCHIVE or time.monotonic() > deadline:
                        raise ValueError('Snapshot exceeded size/time limit')
                    time.sleep(.05)
                if proc.returncode:
                    raise ValueError('Snapshot command failed')
                stream.seek(0)
                data = stream.read(MAX_ARCHIVE + 1)
                if len(data) > MAX_ARCHIVE:
                    raise ValueError('Snapshot too large')
                return unpack_snapshot(data, checkout_archive=True)
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
    try:
        env = ['-e', 'ERL_FLAGS=' + variant['erl_flags_override']] if variant.get('erl_flags_override') else []
        docker('run', '-d', '--name', name, '--platform', 'linux/amd64', '--network', 'none',
               '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--pids-limit', '512',
               '--memory', '4g', '--cpus', '2', *env, '--entrypoint', 'sleep', variant['image_id'], 'infinity')
        relocation = variant.get('checkout_relocation')
        if relocation:
            for path in relocation.values():
                if not Path(path).is_absolute() or path == '/' or '..' in Path(path).parts:
                    raise ValueError('Invalid relocation')
            docker('exec', name, 'bash', '-c', 'mkdir -p ' + shlex.quote(str(Path(workdir).parent)) +
                   ' && mv ' + shlex.quote(relocation['from']) + ' ' + shlex.quote(workdir))
        has_git = shell('if test -d .git; then echo yes; fi').strip() == b'yes'
        result['base_verification'] = 'git_commit_and_pinned_image' if has_git else 'pinned_image_only'
        if has_git and shell('git rev-parse HEAD').decode().strip() != variant['base_commit']:
            raise ValueError('Wrong base commit')
        repair = variant.get('production_patch')
        if repair:
            data = (ROOT / repair['path']).read_bytes()
            if digest(data) != repair['sha256']:
                raise ValueError('Production repair hash mismatch')
            docker('exec', '-i', '-w', workdir, name, 'git', 'apply', '-', input=data)
        # Remove historical solutions/remotes from the checkout; host extraction does not trust this index.
        shell('rm -rf .git && git init -q && git config user.name ExBench && '
              'git config user.email local@example.invalid && git add --all && git commit -qm baseline')
        before = snapshot()
        result['baseline_files'] = {p: {'sha256': digest(data), 'executable': executable}
                                    for p, (executable, data) in before.items()}
        with tempfile.TemporaryDirectory() as temp:
            prompt_file = Path(temp) / 'task.json'
            prompt_file.write_bytes(prompt)
            docker('cp', str(prompt_file), name + ':/tmp/exbench-task.json')
        result['status'] = 'completed'
        result['graded_end_state'] = False

        def finalize():
            """Grade whatever the agent left behind, whatever made it stop.

            A run that stops on the turn limit, the wall clock or a provider failure still has an
            end state, and that state is the outcome. Skipping it would hide whether the agent
            changed anything at all.
            """
            result['graded_end_state'] = True
            try:  # the agent may have left background processes holding files open
                docker('kill', name)
            except Exception:
                pass
            after = snapshot()
            changed = changed_paths(before, after)
            result['changed_paths'] = changed
            outside = [p for p in changed if not p.startswith('lib/')]
            result['created_outside_lib'] = [p for p in outside if p not in before]
            result['protected_changes'] = [p for p in outside if p in before]
            patch = make_patch(before, after)
            (output / 'candidate.patch').write_bytes(patch)
            result['candidate_sha256'] = digest(patch)
            result['final_answer'] = controller.final_answer if controller is not None else script.get('final_answer', '')
            if result['protected_changes']:
                # An existing test, config or runner file was modified or deleted: do not grade.
                if result['status'] == 'completed':
                    result['status'] = 'protected_changes'
                result['grade_status'] = 'not_graded_protected_changes'
                return
            if not grade:
                return
            subprocess.run([sys.executable, str(ROOT / 'grade_patch.py'), '--patch', str(output / 'candidate.patch'),
                            '--variant', str(variant_path), '--output', str(output / 'grade')], check=True, timeout=360)
            grading = json.loads((output / 'grade/result.json').read_text())
            result['resolved'] = grading['resolved']
            result['grade_status'] = grading['status']

        started = time.monotonic()
        if controller is not None:
            commands = controller.commands(json.loads(prompt), output)
        for index, command in enumerate(commands):
            if index >= max_commands:
                result['status'] = 'command_limit'
                break
            remaining = wall_timeout - (time.monotonic() - started)
            if remaining <= 0:
                result['status'] = 'timeout'
                break
            log_path = output / f'command-{index:03}.log'
            entry_log = {'command': command, 'log': log_path.name}
            begin = time.monotonic()
            with log_path.open('wb') as log:
                proc = subprocess.Popen([DOCKER, 'exec', '-w', workdir, name, 'bash', '-c', command], stdout=log, stderr=subprocess.STDOUT)
                try:
                    while proc.poll() is None:
                        if time.monotonic() - begin > min(command_timeout, remaining):
                            result['status'] = 'timeout'
                            break
                        if log.tell() > 1024 * 1024:
                            result['status'] = 'output_limit'
                            break
                        time.sleep(.05)
                finally:
                    if proc.poll() is None:
                        docker('kill', name)
                        proc.kill()
                    proc.wait()
                if log.tell() > 1024 * 1024:
                    result['status'] = 'output_limit'
                    log.truncate(1024 * 1024)
                entry_log.update(exit_code=proc.returncode, seconds=round(time.monotonic() - begin, 3))
            entry_log['log_sha256'] = digest(log_path.read_bytes())
            result['trajectory'].append(entry_log)
            if controller is not None:
                raw = log_path.read_bytes()
                controller.observe({'exit_code': proc.returncode, 'output': raw[:16000].decode(errors='replace'),
                                    'truncated': len(raw) > 16000})
            if result['status'] != 'completed':
                break
        finalize()
    except Exception as error:
        from openai_agent import AgentStop
        result['status'] = str(error) if isinstance(error, AgentStop) else 'error'
        result['error'] = f'{type(error).__name__}: {error}'
        if isinstance(error, subprocess.CalledProcessError):
            result['error_output'] = (error.stderr or b'').decode(errors='replace')[-4000:]
        # The agent stopped early, but its end state is still the outcome: grade it.
        if result.get('graded_end_state') is False:
            try:
                finalize()
            except Exception as second:
                result['finalize_error'] = f'{type(second).__name__}: {second}'
    finally:
        result['scoreable'], result['validity_reason'] = classify_run(result['status'], result['resolved'])
        if controller is not None:
            result['provider_requests'] = controller.calls
            result['model_calls'] = 0 if controller.synthetic else controller.calls
            result['ledger_total_upper_bound_usd'] = controller.ledger.total()
        subprocess.run([DOCKER, 'rm', '-f', name], capture_output=True, timeout=30)
        (output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, default=ROOT / 'validation_inputs/agent-pilot-v1/evaluator_plan.json')
    parser.add_argument('--task', required=True)
    parser.add_argument('--script', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--command-timeout', type=int, default=30)
    parser.add_argument('--wall-timeout', type=int, default=120)
    parser.add_argument('--max-commands', type=int, default=20)
    args = parser.parse_args()
    result = run(args.plan.resolve(), args.task, args.script.resolve(), args.output.resolve(),
                 args.command_timeout, args.wall_timeout, args.max_commands)
    print(json.dumps({k: result[k] for k in ('status', 'resolved', 'model_calls')}))
    sys.exit(0 if result['status'] == 'completed' else 1)
