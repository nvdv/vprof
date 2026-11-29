"""Unit tests for vprof CLI (__main__.py)."""
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from vprof import __main__ as cli


class CliUnittest(unittest.TestCase):

    def testVersionFlag(self):
        stdout = io.StringIO()
        with (
            mock.patch('sys.argv', ['vprof', '--version']),
            mock.patch('sys.stdout', stdout),
            self.assertRaises(SystemExit) as cm,
        ):
            cli.main()
        self.assertEqual(cm.exception.code, 0)
        self.assertEqual(stdout.getvalue().strip(), f'vprof {cli.__version__}')

    @mock.patch('vprof.__main__.stats_server.start')
    def testInputFileValidVersion(self, start_mock):
        payload = {'version': cli.__version__, 'p': {'totalTime': 0.1}}
        with tempfile.NamedTemporaryFile(
            'w', suffix='.json', encoding='utf-8', delete=False
        ) as f:
            json.dump(payload, f)
            tmp_path = f.name
        try:
            argv = [
                'vprof', '-i', tmp_path, '-H', '127.0.0.1', '-p', '9001',
                '-n', '--debug',
            ]
            with mock.patch('sys.argv', argv):
                cli.main()
        finally:
            os.remove(tmp_path)
        start_mock.assert_called_once_with(
            '127.0.0.1', 9001, payload, True, True
        )

    @mock.patch('vprof.__main__.stats_server.start')
    def testInputFileVersionMismatchExits3(self, start_mock):
        payload = {'version': '0.0.0-old', 'p': {}}
        with tempfile.NamedTemporaryFile(
            'w', suffix='.json', encoding='utf-8', delete=False
        ) as f:
            json.dump(payload, f)
            tmp_path = f.name
        stdout = io.StringIO()
        try:
            with (
                mock.patch('sys.argv', ['vprof', '--input-file', tmp_path]),
                mock.patch('sys.stdout', stdout),
                self.assertRaises(SystemExit) as cm,
            ):
                cli.main()
        finally:
            os.remove(tmp_path)
        self.assertEqual(cm.exception.code, 3)
        self.assertIn('0.0.0-old', stdout.getvalue())
        start_mock.assert_not_called()

    @mock.patch('vprof.__main__.stats_server.start')
    def testRemoteModeStartsServerWithEmptyStats(self, start_mock):
        argv = ['vprof', '-r', '-p', '8123', '-n']
        with mock.patch('sys.argv', argv):
            cli.main()
        start_mock.assert_called_once_with('localhost', 8123, {}, True, False)

    @mock.patch('vprof.__main__.stats_server.start')
    def testAmbiguousConfigExits1(self, start_mock):
        stdout = io.StringIO()
        with (
            mock.patch('sys.argv', ['vprof', '-c', 'mm', 'script.py']),
            mock.patch('sys.stdout', stdout),
            self.assertRaises(SystemExit) as cm,
        ):
            cli.main()
        self.assertEqual(cm.exception.code, 1)
        self.assertIn('ambiguous', stdout.getvalue())
        start_mock.assert_not_called()

    @mock.patch('vprof.__main__.stats_server.start')
    def testBadOptionConfigExits2(self, start_mock):
        stdout = io.StringIO()
        with (
            mock.patch('sys.argv', ['vprof', '-c', 'z', 'script.py']),
            mock.patch('sys.stdout', stdout),
            self.assertRaises(SystemExit) as cm,
        ):
            cli.main()
        self.assertEqual(cm.exception.code, 2)
        self.assertIn('Unknown option', stdout.getvalue())
        start_mock.assert_not_called()

    @mock.patch('vprof.__main__.stats_server.start')
    @mock.patch('vprof.__main__.runner.run_profilers')
    def testOutputFileWritesVersionedJson(self, run_mock, start_mock):
        run_mock.return_value = {'m': {'totalEvents': 5}}
        with tempfile.NamedTemporaryFile(
            'w', suffix='.json', encoding='utf-8', delete=False
        ) as f:
            tmp_path = f.name
        try:
            argv = ['vprof', '-c', 'm', 'script.py arg1 arg2', '-o', tmp_path]
            with mock.patch('sys.argv', argv):
                cli.main()
            with open(tmp_path, encoding='utf-8') as f:
                saved = json.load(f)
        finally:
            os.remove(tmp_path)
        run_mock.assert_called_once_with(
            'script.py arg1 arg2', 'm', verbose=True
        )
        self.assertEqual(
            saved, {'m': {'totalEvents': 5}, 'version': cli.__version__}
        )
        start_mock.assert_not_called()

    @mock.patch('vprof.__main__.stats_server.start')
    @mock.patch('vprof.__main__.runner.run_profilers')
    def testConfigWithoutOutputStartsServer(self, run_mock, start_mock):
        run_mock.return_value = {'p': {'totalTime': 0.2}}
        with mock.patch('sys.argv', ['vprof', '-c', 'p', 'script.py', '-n']):
            cli.main()
        run_mock.assert_called_once_with('script.py', 'p', verbose=True)
        start_mock.assert_called_once_with(
            'localhost', 8000, {'p': {'totalTime': 0.2}}, True, False
        )
