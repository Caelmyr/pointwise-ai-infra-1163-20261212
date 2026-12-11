import tempfile
from pathlib import Path
from foilpulse.routing import Lab
from foilpulse.workbench import demo
import json
import threading
import urllib.request

from tests.support import LabCase
from foilpulse.gateway import make_server


class TestGateway(LabCase):
    on_disk = True

    def test_health_and_routes(self):
        server = make_server(self.path, '127.0.0.1', 0)
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .01})
        thread.start()
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/healthz') as response:
                self.assertTrue(json.load(response)['ready'])
            with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/routes') as response:
                self.assertIn('claim', [row['operation'] for row in json.load(response)['routes']])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(1)

    def test_http_register_and_status(self):
        server = make_server(self.path, '127.0.0.1', 0)
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .01})
        thread.start()
        try:
            body = json.dumps({'run': 'http', 'label': 'web'}).encode()
            request = urllib.request.Request(f'http://127.0.0.1:{server.server_port}/desk/register', data=body, headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(request) as response:
                self.assertEqual('http', json.load(response)['run'])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(1)

    def test_real_cli_saves_and_replays_the_baseline_docket(self):
        import os
        from pathlib import Path
        import subprocess
        import sys

        project = str(Path(__file__).resolve().parents[1])
        env = dict(os.environ, PYTHONPATH=str(Path(project) / 'src'), PYTHONDONTWRITEBYTECODE='1')
        cli = [sys.executable, '-m', 'foilpulse', '--ledger', self.path]
        first = subprocess.run([*cli, 'demo'], cwd=project, env=env, check=True, capture_output=True, timeout=4)
        result = json.loads(first.stdout)
        self.assertTrue(result['audit']['valid'])
        order = result['receipt']['order']
        retry = subprocess.run([*cli, 'call', 'claim', json.dumps(order)], cwd=project, env=env,
                               check=True, capture_output=True, timeout=4)
        self.assertEqual(result['receipt'], json.loads(retry.stdout)['receipt'])
        conflict = subprocess.run([*cli, 'call', 'claim', json.dumps(order | {'face': 'right'})], cwd=project,
                                  env=env, capture_output=True, timeout=4)
        self.assertEqual(2, conflict.returncode)
        self.assertEqual('request-conflict', json.loads(conflict.stderr)['error'])

    def test_http_rejects_unsupported_payload_without_registering(self):
        from urllib.error import HTTPError

        server = make_server(self.path, '127.0.0.1', 0)
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .01})
        thread.start()
        try:
            url = f'http://127.0.0.1:{server.server_port}/desk/register'
            request = urllib.request.Request(url, data=b'{"run":"bad","label":"web"}')
            with self.assertRaises(HTTPError) as rejected:
                urllib.request.urlopen(request, timeout=2)
            with rejected.exception as response:
                self.assertEqual(415, response.code)
                self.assertEqual('content-type', json.load(response)['error'])
            self.assertEqual([], self.lab.run('directory', {})['dockets'])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(1)

    def test_reopen_replays_the_persisted_shipping_order(self):
        with tempfile.TemporaryDirectory() as directory:
            db = str(Path(directory) / 'lab.sqlite')
            with Lab(db) as lab:
                expected = demo(lab, 'stable')['receipt']
                lab.run('hold', {'run': 'stable', 'backing': 'bar-38', 'cause': 'adhesion'})
            with Lab(db) as lab:
                retry = lab.run('claim', expected['order'])['receipt']
                self.assertEqual(expected, retry)
                self.assertEqual(1, len(lab.run('receipts', {'run': 'stable'})['receipts']))
                self.assertTrue(lab.run('verify', {'run': 'stable'})['valid'])
