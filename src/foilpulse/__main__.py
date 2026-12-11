import argparse
import json
from pathlib import Path
import sys

from .errors import Refusal, invalid
from .gateway import serve
from .ledger import encode
from .routing import Lab, catalog
from .workbench import benchmark, demo, fault_replay


def parser():
    root = argparse.ArgumentParser(prog='foilpulse', description='Witness film receiving desk')
    root.add_argument('--ledger', default='witness.sqlite', help='SQLite docket path')
    sub = root.add_subparsers(dest='command', required=True)
    action = sub.add_parser('call', help='invoke an operation with one JSON request')
    action.add_argument('operation')
    action.add_argument('request', help='JSON text, @filename, or - for stdin')
    sub.add_parser('routes', help='show operations')
    desk = sub.add_parser('serve', help='start the HTTP receiving desk')
    desk.add_argument('--host', default='127.0.0.1')
    desk.add_argument('--port', type=int, default=23641)
    desk.add_argument('--trace', action='store_true')
    sub.add_parser('demo', help='run a complete commissioning docket').add_argument('--run', default='commissioning')
    sub.add_parser('fault-replay', help='replay observation retries and conflicts').add_argument('--run', default='retries')
    sub.add_parser('bench', help='measure evidence intake').add_argument('--count', type=int, default=20)
    return root


def read_argument(value):
    try:
        if value == '-':
            raw = sys.stdin.read()
        elif value.startswith('@'):
            raw = Path(value[1:]).read_text(encoding='utf-8')
        else:
            raw = value
        return json.loads(raw)
    except (OSError, ValueError, RecursionError) as exc:
        raise invalid('could not read request JSON') from exc


def dispatch(args):
    if args.command == 'routes':
        return {'routes': catalog()}
    if args.command == 'bench':
        if not 1 <= args.count <= 200:
            raise invalid('count must be in [1, 200]')
        return benchmark(args.count)
    with Lab(args.ledger) as lab:
        if args.command == 'call':
            return lab.run(args.operation, read_argument(args.request))
        if args.command == 'demo':
            return demo(lab, args.run)
        return fault_replay(lab, args.run)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == 'serve':
            if not 0 <= args.port <= 65535:
                raise invalid('port must be in [0, 65535]')
            return serve(args.ledger, args.host, args.port, args.trace)
        print(encode(dispatch(args)))
    except Refusal as exc:
        print(encode(exc.payload()), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
