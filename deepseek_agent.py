"""DeepSeek chat-completions controller; live transport is gated.

Same safeguards as openai_agent.py (total request deadline, durable budget ledger, no retries,
host-side history) with DeepSeek's wire format. Facts checked on api-docs.deepseek.com on
6 November 2026: POST https://api.deepseek.com/chat/completions, model `deepseek-v4-pro`,
usage.prompt_tokens / completion_tokens (completion includes reasoning), thinking mode on by
default, `reasoning_content` must be sent back on every later request that carries tools.
Not yet verified against a live response: the exact `model` string returned.
"""
import json
import time
from openai_agent import AgentStop, Ledger, bounded_post

MODEL = 'deepseek-v4-pro'
# Nanodollars/token at the PEAK cache-miss and peak output prices ($1.32 / $3.96 per million).
# Off-peak is half and cache hits are far cheaper, so these are upper bounds.
INPUT_RATE = 1320
OUTPUT_RATE = 3960
MAX_OUTPUT = 16384                   # max_tokens; includes reasoning tokens
MAX_BODY_BYTES = 600_000             # a token is at least one byte, so bytes bound tokens (about 150-200K tokens)
HEADROOM_TOKENS = 2048               # chat-template and metadata allowance on top of the byte bound
LEDGER_MAX_INPUT = MAX_BODY_BYTES + HEADROOM_TOKENS
TASKS = ('commanded__commanded-171', 'rrrene__credo-1095')
TASK_CAP_NANO = 4_000_000_000        # $4 per task
CAMPAIGN_CAP_NANO = 8_000_000_000    # $8 for the whole campaign
MAX_TURNS = 30
WALL_SECONDS = 1800
REQUEST_SECONDS = 300                # thinking-mode responses can be slow
MAX_CALLS_PER_RESPONSE = 8
REASONING_EFFORT = 'high'
TOOL = {'type': 'function', 'function': {
    'name': 'shell', 'description': 'Run a shell command in the task repository.',
    'parameters': {'type': 'object', 'properties': {'command': {'type': 'string'}},
                   'required': ['command'], 'additionalProperties': False}}}


def make_ledger(path, campaign_sha256=None):
    return Ledger(path, campaign_sha256, tasks=TASKS, input_rate=INPUT_RATE, output_rate=OUTPUT_RATE,
                  max_input=LEDGER_MAX_INPUT, max_output=MAX_OUTPUT,
                  task_cap=TASK_CAP_NANO, campaign_cap=CAMPAIGN_CAP_NANO)


class DeepSeekTransport:
    synthetic = False
    # Release gate: flipping this is a reviewed code change, never a runtime option.
    LIVE_ENABLED = False
    BASE_URL = 'https://api.deepseek.com/'

    def __init__(self, api_key):
        if not self.LIVE_ENABLED:
            raise AgentStop('live_calls_disabled_pending_workspace_review')
        if not isinstance(api_key, str) or not api_key:
            raise AgentStop('missing_api_key')
        self.api_key = api_key

    def post(self, route, payload, timeout):
        """`timeout` is the total number of seconds this one request may take."""
        if route != 'chat/completions':
            raise ValueError('Unsupported API route')
        headers = {'Authorization': 'Bearer ' + self.api_key, 'Content-Type': 'application/json'}
        return bounded_post(self.BASE_URL + route, payload, headers, timeout)


def parse_call(call):
    if (not isinstance(call, dict) or call.get('type') != 'function' or not isinstance(call.get('id'), str)
            or not isinstance(call.get('function'), dict) or call['function'].get('name') != 'shell'):
        raise AgentStop('invalid_tool_call')
    try:
        arguments = json.loads(call['function'].get('arguments'))
    except (TypeError, ValueError):
        raise AgentStop('invalid_tool_arguments') from None
    if (not isinstance(arguments, dict) or set(arguments) != {'command'}
            or not isinstance(arguments['command'], str) or len(arguments['command']) > 65536):
        raise AgentStop('invalid_tool_arguments')
    return call['id'], arguments['command']


class DeepSeekController:
    """One request per turn; the full conversation (including reasoning_content) stays host-side."""
    def __init__(self, transport, ledger, task, max_turns=MAX_TURNS, wall_seconds=WALL_SECONDS):
        if not 1 <= max_turns <= MAX_TURNS or not 0 < wall_seconds <= WALL_SECONDS:
            raise ValueError('Invalid controller limits')
        self.transport, self.ledger, self.task = transport, ledger, task
        self.max_turns, self.wall_seconds = max_turns, wall_seconds
        self.synthetic = transport.synthetic
        self.final_answer = ''
        self.calls = 0
        self.observation = None

    def observe(self, observation):
        self.observation = observation

    def commands(self, prompt, output):
        if prompt['instance_id'] != self.task:
            raise AgentStop('task_mismatch')
        self.ledger.begin(self.task)
        started = time.monotonic()
        history = [{'role': 'user', 'content': json.dumps(prompt)}]
        for turn in range(self.max_turns):
            def remaining():
                left = self.wall_seconds - (time.monotonic() - started)
                if left <= 0:
                    raise AgentStop('wall_limit')
                return min(REQUEST_SECONDS, left)
            body = {'model': MODEL, 'messages': history, 'tools': [TOOL], 'tool_choice': 'auto',
                    'thinking': {'type': 'enabled'}, 'reasoning_effort': REASONING_EFFORT,
                    'max_tokens': MAX_OUTPUT, 'stream': False}
            size = len(json.dumps(body).encode())
            if size > MAX_BODY_BYTES:
                raise AgentStop('context_limit')
            reservation = self.ledger.reserve(self.task, size + HEADROOM_TOKENS, MAX_OUTPUT)
            (output / f'request-{turn:03}.json').write_text(json.dumps(body, indent=2) + '\n')
            self.calls += 1
            # On any transport/malformed-usage failure the durable reservation stays charged.
            response = self.transport.post('chat/completions', body, remaining())
            (output / f'response-{turn:03}.json').write_text(json.dumps(response, indent=2) + '\n')
            # Account for the reported usage first: spend is real even if the response is rejected below.
            try:
                usage = {'input_tokens': response['usage']['prompt_tokens'],
                         'output_tokens': response['usage']['completion_tokens']}
            except (KeyError, TypeError):
                raise AgentStop('invalid_usage') from None
            self.ledger.settle(reservation, usage)
            model = response.get('model')
            if not isinstance(model, str) or 'v4-pro' not in model.lower():
                raise AgentStop('unexpected_model')
            choices = response.get('choices')
            if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
                raise AgentStop('invalid_response')
            choice = choices[0]
            message = choice.get('message')
            if not isinstance(message, dict) or choice.get('finish_reason') not in ('stop', 'tool_calls'):
                raise AgentStop('incomplete_response')
            calls = message.get('tool_calls') or []
            if not isinstance(calls, list) or len(calls) > MAX_CALLS_PER_RESPONSE:
                raise AgentStop('invalid_tool_call')
            parsed = [parse_call(call) for call in calls]  # validate everything before running anything
            assistant = {'role': 'assistant', 'content': message.get('content') or '',
                         'reasoning_content': message.get('reasoning_content') or ''}
            if calls:
                assistant['tool_calls'] = calls
            history.append(assistant)
            if not calls:
                self.final_answer = assistant['content']
                if not self.final_answer:
                    raise AgentStop('empty_final_response')
                return
            for identifier, command in parsed:
                self.observation = None
                yield command
                if self.observation is None:
                    raise AgentStop('missing_tool_observation')
                history.append({'role': 'tool', 'tool_call_id': identifier, 'content': json.dumps(self.observation)})
        raise AgentStop('turn_limit')
