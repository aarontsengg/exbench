"""Host-only launcher for the two-task DeepSeek pilot. Live calls remain disabled in code.

`show` prints the exact campaign (model, tasks, limits, maximum spend, ledger location) and a
campaign hash covering the safety-relevant source files and the evaluator plan. `run` refuses
to start unless you pass that same hash back. The API key is read from the host environment
only, removed from it before any container or grader subprocess starts, and never written to a
log, a prompt or a container. Exit codes: 2 hash mismatch, 3 live disabled, 4 no key,
5 output exists, 6 controlled stop.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import deepseek_agent as ds
from launch_pilot import PLAN, sha
from openai_agent import AgentStop

ROOT = Path(__file__).resolve().parent
LEDGER = Path('campaigns/deepseek-pilot-v1/ledger.sqlite')
COMMAND_SECONDS = 120
BOUND_FILES = ['deepseek_agent.py', 'openai_agent.py', 'agent_runner.py', 'grade_patch.py', 'harness_prompt.py',
               'prepare_agent_pilot.py', 'launch_pilot.py', 'launch_deepseek.py']
KEY_VARIABLE = 'DEEPSEEK_API_KEY'


def build_campaign(root=ROOT):
    plan_path = root / PLAN
    plan = json.loads(plan_path.read_text())
    if sorted(t['instance_id'] for t in plan['tasks']) != sorted(ds.TASKS):
        raise SystemExit('Evaluator plan tasks do not match the authorized task list')
    campaign = {
        'name': 'deepseek-pilot-v1', 'model': ds.MODEL, 'route': 'chat/completions', 'base_url': ds.DeepSeekTransport.BASE_URL,
        'thinking': 'enabled', 'reasoning_effort': ds.REASONING_EFFORT, 'retries': 0, 'tasks': list(ds.TASKS),
        'task_inputs': [{k: t[k] for k in ('instance_id', 'variant_sha256', 'agent_input_sha256')}
                        for t in sorted(plan['tasks'], key=lambda t: t['instance_id'])],
        'limits': {'task_usd': ds.TASK_CAP_NANO / 1e9, 'campaign_usd': ds.CAMPAIGN_CAP_NANO / 1e9,
                   'max_turns': ds.MAX_TURNS, 'wall_seconds': ds.WALL_SECONDS, 'request_seconds': ds.REQUEST_SECONDS,
                   'command_seconds': COMMAND_SECONDS, 'max_request_bytes': ds.MAX_BODY_BYTES,
                   'max_output_tokens': ds.MAX_OUTPUT},
        'accounting_rates_usd_per_million_tokens': {'input': ds.INPUT_RATE / 1000, 'output': ds.OUTPUT_RATE / 1000},
        'ledger_path': str(LEDGER), 'api_key_variable': KEY_VARIABLE,
        'plan_sha256': sha(plan_path.read_bytes()),
        'source_sha256': {name: sha((root / name).read_bytes()) for name in BOUND_FILES},
    }
    return campaign, sha(json.dumps(campaign, sort_keys=True, separators=(',', ':')).encode())


def describe(campaign, digest, root=ROOT):
    limits = campaign['limits']
    rates = campaign['accounting_rates_usd_per_million_tokens']
    per_turn = (limits['max_request_bytes'] * ds.INPUT_RATE + limits['max_output_tokens'] * ds.OUTPUT_RATE) / 1e9
    lines = [f"Campaign {campaign['name']}  (hash {digest})",
             f"  model: {campaign['model']} at {campaign['base_url']}, thinking {campaign['thinking']}, "
             f"effort {campaign['reasoning_effort']}, no retries",
             f"  tasks (each attempted once): {', '.join(campaign['tasks'])}",
             f"  hard caps enforced by the ledger: ${limits['task_usd']:.2f} per task, ${limits['campaign_usd']:.2f} total",
             f"  accounting rates (peak, cache-miss upper bound): ${rates['input']:.2f} input / ${rates['output']:.2f} output per million tokens;"
             f" real bills should be lower (off-peak is half, cache hits are far cheaper)",
             f"  per request: up to {limits['max_request_bytes']:,} request bytes / {limits['max_output_tokens']:,} output tokens "
             f"(output includes reasoning), {limits['request_seconds']}s total deadline; reserved worst case ${per_turn:.2f} per turn",
             f"  per task: {limits['max_turns']} turns, {limits['wall_seconds']}s wall clock, {limits['command_seconds']}s per shell command",
             f"  the agent is told its turn budget and the turns left after every command",
             f"  the end state is graded whatever stopped the run (turn limit, wall clock, provider failure)",
             f"  ledger: {root / campaign['ledger_path']}",
             f"  API key: read from host variable {campaign['api_key_variable']} only"]
    ledger = root / campaign['ledger_path']
    if ledger.exists():
        lines.append(f"  ledger exists; recorded upper-bound spend so far: ${ds.make_ledger(ledger).total():.4f}")
    else:
        lines.append('  ledger does not exist yet (no spend recorded)')
    lines.append(f"  live calls enabled in code: {ds.DeepSeekTransport.LIVE_ENABLED}")
    return '\n'.join(lines)


def report_usage(controller, output):
    """Write usage-summary.json beside the run (also after a stop) and return it."""
    summary = controller.usage_summary()
    try:
        (output / 'usage-summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    except OSError:
        pass
    print('Usage estimate:', json.dumps(summary), file=sys.stderr)
    return summary


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('show')
    run = sub.add_parser('run')
    run.add_argument('--task', required=True, choices=ds.TASKS)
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
        print('Refusing: the confirmed hash does not match the current campaign. Run `show` and review it again.', file=sys.stderr)
        return 2
    if not ds.DeepSeekTransport.LIVE_ENABLED:
        print('Refusing: live calls are disabled in deepseek_agent.py (DeepSeekTransport.LIVE_ENABLED is False).', file=sys.stderr)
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
    controller = ds.DeepSeekController(ds.DeepSeekTransport(key), ds.make_ledger(ledger_path, digest), args.task,
                                       command_seconds=COMMAND_SECONDS, attempt=args.attempt)
    try:
        result = run_agent(root / PLAN, args.task, None, args.output, command_timeout=COMMAND_SECONDS,
                           wall_timeout=ds.WALL_SECONDS, max_commands=ds.MAX_TURNS, controller=controller,
                           provenance={'campaign': campaign['name'], 'campaign_sha256': digest,
                                       'attempt': args.attempt})
    except AgentStop as stop:
        print(f'Stopped: {stop}', file=sys.stderr)
        report_usage(controller, args.output)
        return 6
    except BaseException:
        report_usage(controller, args.output)
        raise
    summary = report_usage(controller, args.output)
    print(json.dumps({**{k: result.get(k) for k in ('status', 'resolved', 'grade_status', 'provider_requests',
                                                    'ledger_total_upper_bound_usd')},
                      'estimated_cost_usd_peak': summary['estimated_cost_usd_peak'],
                      'estimated_cost_usd_offpeak': summary['estimated_cost_usd_offpeak'],
                      'cache_hit_rate': summary['cache_hit_rate']}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
