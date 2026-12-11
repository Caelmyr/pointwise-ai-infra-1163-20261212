import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from .errors import Refusal, invalid, missing
from .ledger import encode
from .routing import Lab, catalog

MAX_BODY = 128 * 1024


class RequestDesk(BaseHTTPRequestHandler):
    server_version = 'FoilPulse/1.0'

    def log_message(self, fmt, *args):
        if self.server.trace:
            super().log_message(fmt, *args)

    def answer(self, code, value):
        payload = encode(value).encode('utf-8') + b'\n'
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/healthz':
            self.answer(200, {'service': 'foilpulse', 'ready': True})
        elif path == '/routes':
            self.answer(200, {'routes': catalog()})
        else:
            error = missing('endpoint')
            self.answer(error.status, error.payload())

    def read_object(self):
        supplied = self.headers.get('Content-Length', '')
        if not supplied.isascii() or not supplied.isdecimal() or len(supplied) > 9:
            raise invalid('a decimal Content-Length is required')
        length = int(supplied)
        if length > MAX_BODY:
            raise Refusal('body-limit', 'request body is too large', 413)
        if self.headers.get_content_type() != 'application/json':
            raise Refusal('content-type', 'application/json is required', 415)
        try:
            return json.loads(self.rfile.read(length))
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise invalid('request body is not valid JSON') from exc

    def do_POST(self):
        sections = urlsplit(self.path).path.split('/')
        try:
            if len(sections) != 3 or sections[1] != 'desk' or not sections[2]:
                raise missing('endpoint')
            data = self.read_object()
            with Lab(self.server.ledger_path) as lab:
                result = lab.run(sections[2], data)
        except Refusal as exc:
            self.answer(exc.status, exc.payload())
        else:
            self.answer(200, result)


def make_server(path, host, port, trace=False):
    if path == ':memory:':
        raise invalid('the receiving desk requires a shared on-disk docket')
    with Lab(path):
        pass
    server = ThreadingHTTPServer((host, port), RequestDesk)
    server.ledger_path = path
    server.trace = trace
    return server


def serve(path, host, port, trace=False):
    with make_server(path, host, port, trace) as server:
        print(encode({'host': host, 'port': server.server_address[1], 'service': 'foilpulse'}), flush=True)
        try:
            server.serve_forever(poll_interval=.05)
        except KeyboardInterrupt:
            return 0
