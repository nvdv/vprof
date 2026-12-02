"""End-to-end tests for examples."""
import functools
import gzip
import importlib.util
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from unittest import mock

from vprof import __main__
from vprof import stats_server

_LOG_PIPELINE_PATH = 'examples/log_pipeline.py'
_GUESTBOOK_PATH = 'examples/guestbook.py'
_CONFIG = 'cmhp' if hasattr(signal, 'SIGPROF') else 'mhp'
_HAS_FLASK = importlib.util.find_spec('flask') is not None


class LogPipelineExampleEndToEndTest(unittest.TestCase):

    def testLogPipelineCli(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_file = os.path.join(tmpdir, 'profile.json')
            cmd = [
                sys.executable, '-m', 'vprof',
                '-c', _CONFIG, _LOG_PIPELINE_PATH,
                '--output-file', output_file,
            ]
            proc = subprocess.run(
                cmd, capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)

            with open(output_file, encoding='utf-8') as infile:
                stats = json.load(infile)

        self.assertEqual(stats['version'], __main__.__version__)
        for mode in _CONFIG:
            self.assertIn(mode, stats)

        self.assertIn(_LOG_PIPELINE_PATH, stats['m']['objectName'])
        self.assertGreater(stats['m']['totalEvents'], 0)
        self.assertGreater(len(stats['m']['codeEvents']), 0)

        self.assertEqual(
            stats['h']['objectName'], f'{_LOG_PIPELINE_PATH} (module)')
        self.assertGreater(stats['h']['runTime'], 0)
        self.assertEqual(len(stats['h']['heatmaps']), 1)
        heatmap = stats['h']['heatmaps'][0]
        self.assertIn(os.path.abspath(_LOG_PIPELINE_PATH), heatmap['name'])
        self.assertGreater(len(heatmap['executionCount']), 0)

        self.assertIn(_LOG_PIPELINE_PATH, stats['p']['objectName'])
        self.assertGreater(stats['p']['totalCalls'], 0)
        func_names = {record[2] for record in stats['p']['callStats']}
        self.assertIn('run_log_pipeline', func_names)
        self.assertIn('ingest_logs', func_names)
        self.assertIn('analyze_timeseries', func_names)

        if 'c' in _CONFIG:
            self.assertIn(_LOG_PIPELINE_PATH, stats['c']['objectName'])
            self.assertGreater(stats['c']['runTime'], 0)
            self.assertGreater(stats['c']['totalSamples'], 0)


@unittest.skipUnless(
    _HAS_FLASK and hasattr(signal, 'SIGPROF'),
    'flask and SIGPROF are required for guestbook example',
)
class GuestbookExampleEndToEndTest(unittest.TestCase):

    def setUp(self):
        self.profile_stats = {}
        handler = functools.partial(
            stats_server.StatsHandler, self.profile_stats, debug_mode=False
        )
        self.server = stats_server.StatsServer(('localhost', 0), handler)
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={'poll_interval': 0.01},
        )
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def _fetch_profile(self):
        url = f'http://localhost:{self.server.server_port}/profile'
        with urllib.request.urlopen(url, timeout=2.0) as resp:
            return json.loads(gzip.decompress(resp.read()).decode('utf-8'))

    def testGuestbookRemoteProfileHandlers(self):
        spec = importlib.util.spec_from_file_location(
            'guestbook_example', _GUESTBOOK_PATH
        )
        guestbook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guestbook)

        with tempfile.TemporaryDirectory() as tmpdir:
            guestbook.DB = os.path.join(tmpdir, 'guestbook.db')
            guestbook.init_db(seed_count=100)
            client = guestbook.app.test_client()

            env = {
                'VPROF_HOST': 'localhost',
                'VPROF_PORT': str(self.server.server_port),
            }
            with mock.patch.dict(os.environ, env):
                resp = client.get('/profile/main')
                self.assertEqual(resp.status_code, 302)
                main_stats = self._fetch_profile()
                for mode in 'cmhp':
                    self.assertIn(mode, main_stats)
                self.assertIn('show_guestbook', main_stats['p']['objectName'])
                self.assertGreater(main_stats['m']['totalEvents'], 0)
                self.assertGreater(main_stats['p']['totalCalls'], 0)

                resp = client.post(
                    '/profile/add',
                    data={
                        'name': 'Alice',
                        'email': 'alice@example.com',
                        'message': 'Hello **world** #test',
                    },
                )
                self.assertEqual(resp.status_code, 302)
                add_stats = self._fetch_profile()
                self.assertIn('add_entry', add_stats['p']['objectName'])
                self.assertGreater(add_stats['p']['totalCalls'], 0)
