"""Read-only image metadata/path inventory. Heuristic discovery, not proof of no leakage."""
import json
import os
from pathlib import Path
import subprocess
from agent_runner import DOCKER, ROOT
from prepare_agent_pilot import VARIANTS


def main():
    os.environ['PATH'] = str(Path(DOCKER).parent) + os.pathsep + os.environ.get('PATH', '')
    reports = []
    for path in VARIANTS:
        variant = json.loads((ROOT / path).read_text())
        metadata = json.loads(subprocess.check_output([DOCKER, 'image', 'inspect', variant['image_id']]))[0]
        # Inventory names only: do not dump values of image environment variables or file contents.
        command = "find / -xdev -type f \\( -name '*.patch' -o -name '*.diff' -o -name '*solution*' -o -name '.env' -o -name '*credential*' -o -name 'id_rsa' -o -name '*test*.sh' -o -name '*eval*.sh' -o -name '*setup*.sh' \\) -print 2>/dev/null"
        proc = subprocess.run([DOCKER, 'run', '--rm', '--network', 'none', '--entrypoint', 'bash',
                               variant['image_id'], '-c', command], capture_output=True, timeout=120)
        reports.append({'variant': variant['variant_id'], 'image_id': variant['image_id'],
                        'environment_keys': sorted(s.split('=', 1)[0] for s in metadata['Config'].get('Env', [])),
                        'user': metadata['Config'].get('User'), 'volumes': metadata['Config'].get('Volumes'),
                        'candidate_paths': proc.stdout.decode().splitlines(), 'inventory_exit_code': proc.returncode})
    output = ROOT / 'validation_runs/pilot-image-path-audit.json'
    output.write_text(json.dumps({'scope': 'heuristic path and environment-key inventory only', 'images': reports}, indent=2)+'\n')
    print(json.dumps(reports, indent=2))


if __name__ == '__main__': main()
