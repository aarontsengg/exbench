"""Host-only launcher for the two-task OpenAI pilot. Live calls remain disabled in code.

`show` prints the exact campaign (model, tasks, limits, maximum spend, ledger location)
and a campaign hash that covers the safety-relevant source files and the evaluator plan.
`run` refuses to start unless you pass that same hash back, which proves you reviewed
this exact campaign and that nothing changed since. The API key is read from the host
environment only, is removed from the environment before any container or grader
subprocess starts, and is never written to a log, a prompt or a container.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from openai_agent import (CACHED_INPUT_RATE, CAMPAIGN_CAP_NANO, INPUT_RATE, MAX_INPUT, MAX_OUTPUT, MAX_TURNS, MODEL, OUTPUT_RATE,
                          REQUEST_SECONDS, TASK_CAP_NANO, TASKS, WALL_SECONDS, AgentStop, Ledger,
                          OpenAIController, OpenAITransport)

ROOT = Path(__file__).resolve().parent
PLAN = Path('validation_inputs/agent-pilot-v1/evaluator_plan.json')
LEDGER = Path('campaigns/openai-pilot-v1/ledger.sqlite')
COMMAND_SECONDS = 120  # per agent shell command; 30 was too short for a full Credo suite under emulation (unmeasured)
BOUND_FILES = ['openai_agent.py', 'agent_runner.py', 'grade_patch.py', 'harness_prompt.py', 'prepare_agent_pilot.py', 'launch_pilot.py']
KEY_VARIABLE = 'OPENAI_API_KEY'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build_campaign(root=ROOT):
    plan_path = root / PLAN
    plan = json.loads(plan_path.read_text())
    if sorted(t['instance_id'] for t in plan['tasks']) != sorted(TASKS):
        raise SystemExit('Evaluator plan tasks do not match the authorized task list')
    campaign = {
        'name': 'openai-pilot-v1', 'model': MODEL, 'routes': ['responses/input_tokens', 'responses'],
        'service_tier': 'default', 'reasoning_effort': 'medium', 'retries': 0,
        'tasks': list(TASKS),
        'task_inputs': [{k: t[k] for k in ('instance_id', 'variant_sha256', 'agent_input_sha256')}
                        for t in sorted(plan['tasks'], key=lambda t: t['instance_id'])],
        'limits': {'task_usd': TASK_CAP_NANO / 1e9, 'campaign_usd': CAMPAIGN_CAP_NANO / 1e9, 'max_turns': MAX_TURNS,
                   'wall_seconds': WALL_SECONDS, 'request_seconds': REQUEST_SECONDS, 'command_seconds': COMMAND_SECONDS,
                   'max_input_tokens': MAX_INPUT, 'max_output_tokens': MAX_OUTPUT},
        'accounting_rates_usd_per_million_tokens': {'input': INPUT_RATE / 1000, 'output': OUTPUT_RATE / 1000},
        'ledger_path': str(LEDGER), 'api_key_variable': KEY_VARIABLE,
        'plan_sha256': sha(plan_path.read_bytes()),
        'source_sha256': {name: sha((root / name).read_bytes()) for name in BOUND_FILES},
    }
    digest = sha(json.dumps(campaign, sort_keys=True, separators=(',', ':')).encode())
    return campaign, digest


def describe(campaign, digest, root=ROOT):
    limits = campaign['limits']
    per_turn = (limits['max_input_tokens'] * INPUT_RATE + limits['max_output_tokens'] * OUTPUT_RATE) / 1e9
    lines = [f"Campaign {campaign['name']}  (hash {digest})",
             f"  model: {campaign['model']}, service tier {campaign['service_tier']}, reasoning {campaign['reasoning_effort']}, no retries",
             f"  tasks (each attempted once): {', '.join(campaign['tasks'])}",
             f"  hard caps enforced by the ledger: ${limits['task_usd']:.2f} per task, ${limits['campaign_usd']:.2f} total",
             f"  per request: up to {limits['max_input_tokens']:,} input / {limits['max_output_tokens']:,} output tokens, "
             f"{limits['request_seconds']}s total deadline; reserved worst case ${per_turn:.2f} per turn",
             f"  per task: {limits['max_turns']} turns, {limits['wall_seconds']}s wall clock, {limits['command_seconds']}s per shell command",
             f"  ledger: {root / campaign['ledger_path']}",
             f"  API key: read from host variable {campaign['api_key_variable']} only"]
    ledger = root / campaign['ledger_path']
    if ledger.exists():
        lines.append(f"  ledger exists; recorded upper-bound spend so far: ${Ledger(ledger).total():.4f}")
    else:
        lines.append('  ledger does not exist yet (no spend recorded)')
    lines.append(f"  live calls enabled in code: {OpenAITransport.LIVE_ENABLED}")
    return '\n'.join(lines)


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('show')
    run = sub.add_parser('run')
    run.add_argument('--task', required=True, choices=TASKS)
    run.add_argument('--confirm-campaign-sha256', required=True)
    run.add_argument('--output', type=Path, required=True)
    run.add_argument('--attempt', type=int, required=True,
                     help='which attempt at this task; the same number can never be run twice')
    args = parser.parse_args(argv)
    campaign, digest = build_campaign(root)
    if args.command == 'show':
        print(describe(campaign, digest, root))
        return 0
    if args.confirm_campaign_sha256 != digest:
        print('Refusing: the confirmed hash does not match the current campaign. Run `show` and review it again.',
              file=sys.stderr)
        return 2
    if not OpenAITransport.LIVE_ENABLED:
        print('Refusing: live calls are disabled in openai_agent.py (OpenAITransport.LIVE_ENABLED is False).', file=sys.stderr)
        return 3
    key = os.environ.pop(KEY_VARIABLE, '')  # removed so no subprocess inherits it
    if not key:
        print(f'Refusing: {KEY_VARIABLE} is not set in the host environment.', file=sys.stderr)
        return 4
    if args.output.exists():
        print(f'Refusing to overwrite {args.output}', file=sys.stderr)
        return 5
    from agent_runner import run as run_agent
    ledger_path = root / campaign['ledger_path']
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    ledger = Ledger(ledger_path, digest, cached_input_rate=CACHED_INPUT_RATE)
    controller = OpenAIController(OpenAITransport(key), ledger, args.task, command_seconds=COMMAND_SECONDS, attempt=args.attempt)
    try:
        result = run_agent(root / PLAN, args.task, None, args.output, command_timeout=COMMAND_SECONDS,
                           wall_timeout=WALL_SECONDS, max_commands=MAX_TURNS, controller=controller,
                           provenance={'campaign': campaign['name'], 'campaign_sha256': digest,
                                       'attempt': args.attempt})
    except AgentStop as stop:
        print(f'Stopped: {stop}', file=sys.stderr)
        return 6
    print(json.dumps({k: result.get(k) for k in ('status', 'resolved', 'grade_status', 'provider_requests',
                                                  'ledger_total_upper_bound_usd')}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
