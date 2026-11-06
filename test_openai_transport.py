import http.server
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from openai_agent import AgentStop, Ledger, OpenAITransport, TASKS, bounded_post


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length', 0)))
        mode = self.path.strip('/')
        if mode == 'ok':
            body = json.dumps({'input_tokens': 7}).encode()
            self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers()
            self.wfile.write(body)
        elif mode == 'silent':          # accepts the request, never answers
            time.sleep(6)
        elif mode == 'drip':            # answers, then sends one byte at a time for a long time
            self.send_response(200); self.send_header('Content-Length', '1000'); self.end_headers()
            for _ in range(60):
                try:
                    self.wfile.write(b' '); self.wfile.flush()
                except OSError:
                    return
                time.sleep(.2)
        elif mode == 'huge':
            self.send_response(200); self.send_header('Content-Length', str(3000)); self.end_headers()
            self.wfile.write(b'x' * 3000)
        elif mode == 'error':
            self.send_response(500); self.send_header('Content-Length', '0'); self.end_headers()
        elif mode == 'redirect':
            self.send_response(302); self.send_header('Location', 'http://127.0.0.1:1/'); self.send_header('Content-Length', '0'); self.end_headers()
        elif mode == 'notjson':
            self.send_response(200); self.send_header('Content-Length', '3'); self.end_headers()
            self.wfile.write(b'abc')


class BoundedPostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.server.daemon_threads = True
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f'http://127.0.0.1:{cls.server.server_port}/'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def post(self, mode, seconds=2, **kwargs):
        return bounded_post(self.base + mode, {'a': 1}, {'Content-Type': 'application/json'}, seconds, **kwargs)

    def test_normal_response(self):
        self.assertEqual(self.post('ok'), {'input_tokens': 7})

    def test_silent_server_hits_total_deadline(self):
        start = time.monotonic()
        with self.assertRaisesRegex(AgentStop, 'request_deadline'): self.post('silent', seconds=1)
        self.assertLess(time.monotonic() - start, 2.5)

    def test_slow_drip_cannot_extend_the_deadline(self):
        # Each byte arrives well inside any per-read timeout; only a total deadline stops this.
        start = time.monotonic()
        with self.assertRaisesRegex(AgentStop, 'request_deadline'): self.post('drip', seconds=1)
        self.assertLess(time.monotonic() - start, 2.5)

    def test_oversized_response_rejected(self):
        with self.assertRaisesRegex(AgentStop, 'provider_output_limit'): self.post('huge', max_bytes=1000)

    def test_http_error_and_redirect_are_stops_not_followed(self):
        with self.assertRaisesRegex(AgentStop, 'provider_http_500'): self.post('error')
        with self.assertRaisesRegex(AgentStop, 'provider_http_302'): self.post('redirect')

    def test_invalid_json_is_a_stop(self):
        with self.assertRaisesRegex(AgentStop, 'provider_invalid_json'): self.post('notjson')

    def test_plain_http_to_remote_host_refused(self):
        with self.assertRaises(ValueError):
            bounded_post('http://example.com/x', {}, {}, 1)
        with self.assertRaises(ValueError):
            bounded_post('ftp://127.0.0.1/x', {}, {}, 1)


class GateAndBindingTests(unittest.TestCase):
    def test_gate_is_a_code_constant_not_a_runtime_option(self):
        self.assertIs(OpenAITransport.LIVE_ENABLED, False)
        with self.assertRaisesRegex(AgentStop, 'live_calls_disabled'): OpenAITransport('sk-not-real')

    def test_ledger_bound_to_one_campaign(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'l.sqlite'
            Ledger(path, 'aaa').begin(TASKS[0])
            Ledger(path, 'aaa')          # same campaign may reopen
            Ledger(path)                 # unbound access is still possible for read-only tools
            with self.assertRaisesRegex(AgentStop, 'ledger_campaign_mismatch'): Ledger(path, 'bbb')


if __name__ == '__main__':
    unittest.main()
