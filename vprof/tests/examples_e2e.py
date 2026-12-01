"""End-to-end tests for examples."""
import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest

from vprof import __main__

_LOG_PIPELINE_PATH = 'examples/log_pipeline.py'
_CONFIG = 'cmhp' if hasattr(signal, 'SIGPROF') else 'mhp'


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
