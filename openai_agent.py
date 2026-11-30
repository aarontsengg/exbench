"""Responses API controller and persistent budget ledger; live transport is gated.

Prices are conservative accounting bounds, not invoice estimates. No SDK retries.
"""
import http.client
import json
import sqlite3
import time
import urllib.parse
import uuid
from harness_prompt import with_budget, with_turns_remaining

MODEL = 'gpt-6.1-sol'
# Nanodollars/token: includes the documented 1.25x cache-write input price.
INPUT_RATE = 2500
CACHED_INPUT_RATE = 100  # documented cached-input price
OUTPUT_RATE = 10000
MAX_INPUT = 200000  # below the 272K long-context price threshold
MAX_OUTPUT = 16384
TASKS = ('commanded__commanded-171', 'rrrene__credo-1095')
TASK_CAP_NANO = 5_000_000_000       # $5 per task
CAMPAIGN_CAP_NANO = 10_000_000_000  # $10 for the whole campaign
MAX_TURNS = 30
WALL_SECONDS = 1200
REQUEST_SECONDS = 90                 # total time allowed for any single API request
TOOL = {'type': 'function', 'name': 'shell', 'description': 'Run a shell command in the task repository.',
        'strict': True, 'parameters': {'type': 'object', 'properties': {'command': {'type': 'string'}},
                                       'required': ['command'], 'additionalProperties': False}}


class AgentStop(Exception):
    pass


def natural(value):
    if type(value) is not int or value < 0:
        raise AgentStop('invalid_usage')
    return value


def bounded_post(url, payload, headers, seconds, max_bytes=8 * 1024 * 1024):
    """POST JSON with a hard *total* deadline.

    urllib's timeout only limits each wait for network data, so a server that drips
    bytes could keep a request alive far longer. Here every blocking socket call is
    given only the time that is left, so the whole exchange (after DNS lookup) ends by
    the deadline. Redirects are never followed and https is required (plain http only
    to localhost, for tests).
    """
    parts = urllib.parse.urlsplit(url)
    local = parts.hostname in ('127.0.0.1', 'localhost')
    if parts.scheme != 'https' and not (parts.scheme == 'http' and local):
        raise ValueError('Only https (or http to localhost) is allowed')
    deadline = time.monotonic() + seconds

    def left():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AgentStop('request_deadline')
        return remaining
    factory = http.client.HTTPSConnection if parts.scheme == 'https' else http.client.HTTPConnection
    conn = factory(parts.hostname, parts.port, timeout=left())
    try:
        target = parts.path + ('?' + parts.query if parts.query else '')
        conn.request('POST', target, body=json.dumps(payload).encode(), headers=headers)
        sock = conn.sock  # keep a handle: the connection object drops it on 'Connection: close'
        sock.settimeout(left())
        response = conn.getresponse()
        if response.status != 200:
            raise AgentStop(f'provider_http_{response.status}')
        data = bytearray()
        while True:
            sock.settimeout(left())
            chunk = response.read1(65536)
            if not chunk:
                break
            data += chunk
            if len(data) > max_bytes:
                raise AgentStop('provider_output_limit')
        try:
            return json.loads(bytes(data))
        except ValueError:
            raise AgentStop('provider_invalid_json') from None
    except TimeoutError:
        raise AgentStop('request_deadline') from None
    finally:
        conn.close()


class Ledger:
    """Transactions serialize reservations across processes using the same ledger."""
    def __init__(self, path, campaign_sha256=None, *, tasks=None, input_rate=None, output_rate=None,
                 cached_input_rate=None, max_input=None, max_output=None, task_cap=None, campaign_cap=None):
        self.path = path
        # Defaults are this module's OpenAI constants; other providers pass their own limits.
        self.tasks = TASKS if tasks is None else tuple(tasks)
        self.input_rate = INPUT_RATE if input_rate is None else input_rate
        self.output_rate = OUTPUT_RATE if output_rate is None else output_rate
        # Cached input defaults to the uncached rate: without a reported split nothing is assumed cheap.
        self.cached_input_rate = self.input_rate if cached_input_rate is None else cached_input_rate
        self.max_input = MAX_INPUT if max_input is None else max_input
        self.max_output = MAX_OUTPUT if max_output is None else max_output
        self.task_cap = TASK_CAP_NANO if task_cap is None else task_cap
        self.campaign_cap = CAMPAIGN_CAP_NANO if campaign_cap is None else campaign_cap
        with sqlite3.connect(path) as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
                CREATE TABLE IF NOT EXISTS attempts(task TEXT, attempt INTEGER, PRIMARY KEY(task, attempt));
                CREATE TABLE IF NOT EXISTS charges(id TEXT PRIMARY KEY, task TEXT,
                  amount INTEGER, input_bound INTEGER, output_bound INTEGER, state TEXT);
            ''')
        columns = {row[1] for row in sqlite3.connect(path).execute('PRAGMA table_info(attempts)')}
        if 'attempt' not in columns:
            # A ledger from before repeat attempts existed; start a new one rather than guess.
            raise AgentStop('ledger_schema_outdated')
        if campaign_sha256 is not None:
            # A ledger belongs to exactly one reviewed campaign; reusing it for another is refused.
            with sqlite3.connect(path) as db:
                db.execute('BEGIN IMMEDIATE')
                row = db.execute("SELECT value FROM meta WHERE key='campaign_sha256'").fetchone()
                if row is None:
                    db.execute("INSERT INTO meta VALUES ('campaign_sha256', ?)", (campaign_sha256,))
                elif row[0] != campaign_sha256:
                    raise AgentStop('ledger_campaign_mismatch')

    def begin(self, task, attempt=1):
        """Claim one attempt at one task. The same attempt number can never be started twice,
        so a crashed or interrupted run is never silently repeated under the same name."""
        if task not in self.tasks:
            raise AgentStop('task_not_authorized')
        if type(attempt) is not int or not 1 <= attempt <= 20:
            raise AgentStop('invalid_attempt')
        try:
            with sqlite3.connect(self.path) as db:
                db.execute('INSERT INTO attempts VALUES (?,?)', (task, attempt))
        except sqlite3.IntegrityError:
            raise AgentStop('attempt_already_started') from None

    def reserve(self, task, inputs, outputs):
        inputs, outputs = natural(inputs), natural(outputs)
        if inputs > self.max_input or outputs > self.max_output:
            raise AgentStop('token_limit')
        amount = inputs * self.input_rate + outputs * self.output_rate
        with sqlite3.connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM attempts WHERE task=?', (task,)).fetchone():
                raise AgentStop('attempt_not_started')
            total = db.execute('SELECT COALESCE(SUM(amount),0) FROM charges').fetchone()[0]
            own = db.execute('SELECT COALESCE(SUM(amount),0) FROM charges WHERE task=?', (task,)).fetchone()[0]
            if total + amount > self.campaign_cap or own + amount > self.task_cap:
                raise AgentStop('budget_limit')
            identifier = uuid.uuid4().hex
            db.execute('INSERT INTO charges VALUES (?,?,?,?,?,?)', (identifier, task, amount, inputs, outputs, 'reserved'))
        return identifier

    def settle(self, identifier, usage):
        """Record what the provider reported. Reservations stay worst case; this is the actual bill.

        A cache split is used only when the provider reports one that adds up; otherwise every
        input token is charged at the uncached rate, which can only overstate the bill.
        """
        inputs, outputs = natural(usage['input_tokens']), natural(usage['output_tokens'])
        # output_tokens already includes reasoning: do not add reasoning_tokens again.
        hit, miss = usage.get('cache_hit_tokens'), usage.get('cache_miss_tokens')
        if not (type(hit) is int and type(miss) is int and hit >= 0 and miss >= 0 and hit + miss == inputs):
            hit, miss = 0, inputs
        overrun = False
        with sqlite3.connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT input_bound,output_bound,state,amount FROM charges WHERE id=?', (identifier,)).fetchone()
            if row is None or row[2] != 'reserved':
                raise AgentStop('usage_exceeds_reservation_or_invalid_state')
            actual = hit * self.cached_input_rate + miss * self.input_rate + outputs * self.output_rate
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
    # Release gate: flipping this is a reviewed code change, never a runtime option.
    LIVE_ENABLED = False
    BASE_URL = 'https://api.openai.com/v1/'

    def __init__(self, api_key):
        if not self.LIVE_ENABLED:
            raise AgentStop('live_calls_disabled_pending_workspace_review')
        if not isinstance(api_key, str) or not api_key:
            raise AgentStop('missing_api_key')
        self.api_key = api_key

    def post(self, route, payload, timeout):
        """`timeout` is the total number of seconds this one request may take."""
        if route not in ('responses', 'responses/input_tokens'):
            raise ValueError('Unsupported API route')
        headers = {'Authorization': 'Bearer ' + self.api_key, 'Content-Type': 'application/json'}
        return bounded_post(self.BASE_URL + route, payload, headers, timeout)


class OpenAIController:
    """One shell call per response; full conversation remains host-side."""
    def __init__(self, transport, ledger, task, max_turns=MAX_TURNS, wall_seconds=WALL_SECONDS,
                 command_seconds=None, attempt=1):
        if not 1 <= max_turns <= MAX_TURNS or not 0 < wall_seconds <= WALL_SECONDS:
            raise ValueError('Invalid controller limits')
        if command_seconds is not None and not 0 < command_seconds <= wall_seconds:
            raise ValueError('Invalid command timeout')
        self.transport, self.ledger, self.task = transport, ledger, task
        self.max_turns, self.wall_seconds, self.command_seconds = max_turns, wall_seconds, command_seconds
        self.attempt = attempt
        self.synthetic = transport.synthetic
        self.final_answer = ''
        self.calls = 0
        self.observation = None

    def observe(self, observation):
        self.observation = observation

    def commands(self, prompt, output):
        if prompt['instance_id'] != self.task:
            raise AgentStop('task_mismatch')
        self.ledger.begin(self.task, self.attempt)
        started = time.monotonic()
        prompt = with_budget(prompt, self.max_turns, self.command_seconds)
        history = [{'role': 'user', 'content': json.dumps(prompt)}]
        for turn in range(self.max_turns):
            def remaining():
                left = self.wall_seconds - (time.monotonic() - started)
                if left <= 0:
                    raise AgentStop('wall_limit')
                return min(REQUEST_SECONDS, left)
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
            raw = response['usage']
            cached = raw.get('input_tokens_details')
            cached = cached.get('cached_tokens') if isinstance(cached, dict) else None
            usage = {'input_tokens': raw['input_tokens'], 'output_tokens': raw['output_tokens']}
            if type(cached) is int and 0 <= cached <= usage['input_tokens']:
                usage['cache_hit_tokens'] = cached
                usage['cache_miss_tokens'] = usage['input_tokens'] - cached
            self.ledger.settle(reservation, usage)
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
                            'output': json.dumps(with_turns_remaining(self.observation, self.max_turns - turn - 1))})
        raise AgentStop('turn_limit')
