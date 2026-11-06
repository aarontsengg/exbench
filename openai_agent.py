"""Responses API controller and persistent budget ledger; live transport is gated.

Prices are conservative accounting bounds, not invoice estimates. No SDK retries.
"""
import json
import sqlite3
import time
import urllib.request
import uuid

MODEL = 'gpt-6.1-sol'
# Nanodollars/token: includes the documented 1.25x cache-write input price.
INPUT_RATE = 2500
OUTPUT_RATE = 10000
MAX_INPUT = 200000  # below the 272K long-context price threshold
MAX_OUTPUT = 4096
TASKS = ('commanded__commanded-171', 'rrrene__credo-1095')
TOOL = {'type': 'function', 'name': 'shell', 'description': 'Run a shell command in the task repository.',
        'strict': True, 'parameters': {'type': 'object', 'properties': {'command': {'type': 'string'}},
                                       'required': ['command'], 'additionalProperties': False}}


class AgentStop(Exception):
    pass


def natural(value):
    if type(value) is not int or value < 0:
        raise AgentStop('invalid_usage')
    return value


class Ledger:
    """Transactions serialize reservations across processes using the same ledger."""
    def __init__(self, path):
        self.path = path
        with sqlite3.connect(path) as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS attempts(task TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS charges(id TEXT PRIMARY KEY, task TEXT,
                  amount INTEGER, input_bound INTEGER, output_bound INTEGER, state TEXT);
            ''')

    def begin(self, task):
        if task not in TASKS:
            raise AgentStop('task_not_authorized')
        try:
            with sqlite3.connect(self.path) as db:
                db.execute('INSERT INTO attempts VALUES (?)', (task,))
        except sqlite3.IntegrityError:
            raise AgentStop('attempt_already_started') from None

    def reserve(self, task, inputs, outputs):
        inputs, outputs = natural(inputs), natural(outputs)
        if inputs > MAX_INPUT or outputs > MAX_OUTPUT:
            raise AgentStop('token_limit')
        amount = inputs * INPUT_RATE + outputs * OUTPUT_RATE
        with sqlite3.connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM attempts WHERE task=?', (task,)).fetchone():
                raise AgentStop('attempt_not_started')
            total = db.execute('SELECT COALESCE(SUM(amount),0) FROM charges').fetchone()[0]
            own = db.execute('SELECT COALESCE(SUM(amount),0) FROM charges WHERE task=?', (task,)).fetchone()[0]
            if total + amount > 10_000_000_000 or own + amount > 5_000_000_000:
                raise AgentStop('budget_limit')
            identifier = uuid.uuid4().hex
            db.execute('INSERT INTO charges VALUES (?,?,?,?,?,?)', (identifier, task, amount, inputs, outputs, 'reserved'))
        return identifier

    def settle(self, identifier, usage):
        inputs, outputs = natural(usage['input_tokens']), natural(usage['output_tokens'])
        # output_tokens already includes reasoning: do not add reasoning_tokens again.
        overrun = False
        with sqlite3.connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT input_bound,output_bound,state,amount FROM charges WHERE id=?', (identifier,)).fetchone()
            if row is None or row[2] != 'reserved':
                raise AgentStop('usage_exceeds_reservation_or_invalid_state')
            actual = inputs * INPUT_RATE + outputs * OUTPUT_RATE
            if inputs > row[0] or outputs > row[1]:
                # The provider reported more usage than was reserved, so real spend happened.
                # Record at least the reservation and at least the reported usage, then stop.
                db.execute('UPDATE charges SET amount=?,state=? WHERE id=?', (max(actual, row[3]), 'overrun', identifier))
                overrun = True
            else:
                db.execute('UPDATE charges SET amount=?,state=? WHERE id=?', (actual, 'settled_upper_bound', identifier))
        if overrun:
            raise AgentStop('usage_exceeds_reservation_or_invalid_state')

    def total(self):
        with sqlite3.connect(self.path) as db:
            return db.execute('SELECT COALESCE(SUM(amount),0) FROM charges').fetchone()[0] / 1e9


class OpenAITransport:
    synthetic = False

    def __init__(self, api_key):
        # Deliberate release gate: no live CLI until workspace audit + exact pilot approval.
        raise AgentStop('live_calls_disabled_pending_workspace_review')

    def post(self, route, payload, timeout):
        if route not in ('responses', 'responses/input_tokens'):
            raise ValueError('Unsupported API route')
        request = urllib.request.Request('https://api.openai.com/v1/' + route,
            data=json.dumps(payload).encode(), headers={'Authorization': 'Bearer ' + self.api_key,
                                                       'Content-Type': 'application/json'})
        # No redirects to arbitrary endpoints and no automatic retries.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None
        opener = urllib.request.build_opener(NoRedirect)
        with opener.open(request, timeout=timeout) as response:
            data = response.read(8 * 1024 * 1024 + 1)
            if len(data) > 8 * 1024 * 1024:
                raise AgentStop('provider_output_limit')
            return json.loads(data)


class OpenAIController:
    """One shell call per response; full conversation remains host-side."""
    def __init__(self, transport, ledger, task, max_turns=30, wall_seconds=1200):
        if not 1 <= max_turns <= 30 or not 0 < wall_seconds <= 1200:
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
                return min(90, left)
            count_request = {'model': MODEL, 'input': history, 'tools': [TOOL]}
            count = self.transport.post('responses/input_tokens', count_request, remaining())['input_tokens']
            count = natural(count)
            # Small accounting headroom for request metadata; never enter long-context pricing.
            bound = count + 1024
            reservation = self.ledger.reserve(self.task, bound, MAX_OUTPUT)
            body = {**count_request, 'store': False, 'include': ['reasoning.encrypted_content'],
                    'parallel_tool_calls': False, 'reasoning': {'effort': 'medium'},
                    'service_tier': 'default', 'max_output_tokens': MAX_OUTPUT}
            (output / f'request-{turn:03}.json').write_text(json.dumps(body, indent=2) + '\n')
            self.calls += 1
            # On any transport/malformed-usage failure the durable reservation stays charged.
            response = self.transport.post('responses', body, remaining())
            (output / f'response-{turn:03}.json').write_text(json.dumps(response, indent=2) + '\n')
            # Account for the reported usage first: spend is real even if the response is rejected below.
            self.ledger.settle(reservation, response['usage'])
            model = response.get('model')
            if not isinstance(model, str) or not (model == MODEL or model.startswith(MODEL + '-')):
                raise AgentStop('unexpected_model')
            if response.get('service_tier', 'default') != 'default':
                raise AgentStop('unexpected_service_tier')
            if response.get('status') != 'completed':
                raise AgentStop('incomplete_response')
            items = response['output']
            history.extend(items)  # includes encrypted reasoning items for stateless continuity
            calls = [item for item in items if item['type'] == 'function_call']
            if not calls:
                self.final_answer = '\n'.join(part['text'] for item in items if item['type'] == 'message'
                                              for part in item.get('content', []) if part['type'] == 'output_text')
                if not self.final_answer:
                    raise AgentStop('empty_final_response')
                return
            if len(calls) != 1 or calls[0]['name'] != 'shell':
                raise AgentStop('invalid_tool_call')
            call = calls[0]
            try:
                arguments = json.loads(call['arguments'])
            except (TypeError, ValueError):
                raise AgentStop('invalid_tool_arguments') from None
            if not isinstance(arguments, dict) or set(arguments) != {'command'} or not isinstance(arguments['command'], str) or len(arguments['command']) > 65536:
                raise AgentStop('invalid_tool_arguments')
            self.observation = None
            yield arguments['command']
            if self.observation is None:
                raise AgentStop('missing_tool_observation')
            history.append({'type': 'function_call_output', 'call_id': call['call_id'],
                            'output': json.dumps(self.observation)})
        raise AgentStop('turn_limit')
