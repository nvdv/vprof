"""End-to-end tests for vprof CLI (__main__.py)."""
import gzip
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

if sys.platform != 'win32':
    import pty

from vprof import __main__ as cli
from vprof import runner


def _find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('localhost', 0))
        return sock.getsockname()[1]


def _wait_for_server(port, timeout=5.0):
    deadline = time.monotonic() + timeout
    url = f'http://localhost:{port}/profile'
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=0.5):
                return
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            time.sleep(0.05)
    raise TimeoutError(f'Server on port {port} did not start within {timeout}s')


class CliEndToEndTest(unittest.TestCase):

    def testVersionSubprocess(self):
        proc = subprocess.run(
            [sys.executable, '-m', 'vprof', '--version'],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.strip(), f'vprof {cli.__version__}')

    def testScriptArgumentsAndOutputFile(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            script_path = os.path.join(tmpdir, 'args_check.py')
            out_path = os.path.join(tmpdir, 'profile.json')
            with open(script_path, 'w', encoding='utf-8') as f:
                f.write(
                    'import sys\n'
                    "assert sys.argv[1:] == ['arg1', 'arg2'], sys.argv\n"
                    'x = [i * i for i in range(100)]\n'
                )
            proc = subprocess.run(
                [
                    sys.executable, '-m', 'vprof', '-c', 'm',
                    f'{script_path} arg1 arg2', '-o', out_path,
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            with open(out_path, encoding='utf-8') as f:
                data = json.load(f)
            self.assertEqual(data['version'], cli.__version__)
            self.assertIn('m', data)
            self.assertGreater(data['m']['totalEvents'], 0)

    def testUnittestAutodiscoveryInProfiledModule(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            script_path = os.path.join(tmpdir, 'sample_test.py')
            out_path = os.path.join(tmpdir, 'profile.json')
            with open(script_path, 'w', encoding='utf-8') as f:
                f.write(
                    'import unittest\n'
                    'class SampleTest(unittest.TestCase):\n'
                    '    def test_ok(self):\n'
                    '        self.assertEqual(1 + 1, 2)\n'
                    'unittest.main()\n'
                )
            proc = subprocess.run(
                [
                    sys.executable, '-m', 'vprof', '-c', 'p',
                    script_path, '-o', out_path,
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertIn('Ran 1 test', proc.stderr)

    @unittest.skipIf(sys.platform == 'win32', 'POSIX TTY test')
    def testInteractiveTtyScriptProfiled(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            script_path = os.path.join(tmpdir, 'tty_check.py')
            out_path = os.path.join(tmpdir, 'profile.json')
            with open(script_path, 'w', encoding='utf-8') as f:
                f.write(
                    'import sys, termios\n'
                    'assert sys.stdin.isatty()\n'
                    'termios.tcgetattr(sys.stdin.fileno())\n'
                )

            master, slave = pty.openpty()
            try:
                proc = subprocess.run(
                    [
                        sys.executable, '-m', 'vprof', '-c', 'p',
                        script_path, '-o', out_path,
                    ],
                    stdin=slave, capture_output=True, text=True, check=False,
                )
            finally:
                os.close(slave)
                os.close(master)

            self.assertEqual(proc.returncode, 0, msg=proc.stderr)

    def testInputFileVersionMismatchExitCode(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_path = os.path.join(tmpdir, 'bad.json')
            with open(bad_path, 'w', encoding='utf-8') as f:
                json.dump({'version': '0.0.1-mismatch'}, f)
            proc = subprocess.run(
                [sys.executable, '-m', 'vprof', '-i', bad_path, '-n'],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 3)

    def testRemoteModeReceivesRunnerPost(self):
        port = _find_free_port()
        with subprocess.Popen(
            [
                sys.executable, '-m', 'vprof', '-r',
                '-p', str(port), '-n',
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ) as proc:
            try:
                _wait_for_server(port)

                def _sample(a, b):
                    return sum(range(a, b))

                res = runner.run(
                    _sample, 'p', args=(1, 1000), host='localhost', port=port
                )
                self.assertEqual(res, sum(range(1, 1000)))

                with urllib.request.urlopen(
                    f'http://localhost:{port}/profile', timeout=2.0
                ) as resp:
                    stats = json.loads(
                        gzip.decompress(resp.read()).decode('utf-8')
                    )
                self.assertIn('p', stats)
                self.assertGreater(stats['p']['totalCalls'], 0)
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
