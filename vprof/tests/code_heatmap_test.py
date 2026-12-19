"""Unit tests for code heatmap module."""
import os
import time
import types
import unittest
from unittest import mock

from vprof import base_profiler
from vprof import code_heatmap


class CheckStandardDirUnittest(unittest.TestCase):

    def setUp(self):
        self.original_paths = base_profiler._STDLIB_PATHS
        base_profiler._STDLIB_PATHS = (
            os.path.normcase('/usr/local/python/lib') + os.sep,
        )
        base_profiler.classify_code_origin.cache_clear()

    def tearDown(self):
        base_profiler._STDLIB_PATHS = self.original_paths
        base_profiler.classify_code_origin.cache_clear()

    def testCheckStandardDir(self):
        self.assertTrue(
            code_heatmap.check_standard_dir(
                '/usr/local/python/lib/foo'))
        self.assertTrue(
            code_heatmap.check_standard_dir(
                '/usr/local/python/lib/foo/bar'))

        self.assertTrue(
            code_heatmap.check_standard_dir(
                '/Users/foobar/test/lib/python3.6/site-packages'))

        self.assertFalse(
            code_heatmap.check_standard_dir('/usr/local/python/lib_extra/foo'))
        self.assertFalse(
            code_heatmap.check_standard_dir('/usr/local/bin'))
        self.assertFalse(
            code_heatmap.check_standard_dir('/usr/local'))

    def testCheckStandardDirIncludesRealStdlib(self):
        base_profiler._STDLIB_PATHS = self.original_paths
        base_profiler.classify_code_origin.cache_clear()
        self.assertTrue(code_heatmap.check_standard_dir(os.__file__))
        self.assertFalse(
            code_heatmap.check_standard_dir(os.path.abspath(__file__))
        )


class CodeHeatmapCalculatorUnittest(unittest.TestCase):
    def setUp(self):
        self._calc = code_heatmap._CodeHeatmapCalculator()
        self._calc._disable = object()

    def testMonitorLineFoldsStdlibAndAggregates(self):
        foo_code = types.SimpleNamespace(co_filename='foo.py')
        bar_code = types.SimpleNamespace(co_filename='site-packages/bar.py')
        baz_code = types.SimpleNamespace(co_filename='site-packages/baz.py')
        timestamps = [0.0, 0.5, 1.5, 2.29, 3.06, 3.26]

        with mock.patch('vprof.code_heatmap.time.perf_counter',
                        side_effect=timestamps):
            self.assertIsNone(self._calc._monitor_line(foo_code, 1))
            self.assertIsNone(self._calc._monitor_line(foo_code, 2))
            self.assertIs(
                self._calc._monitor_line(bar_code, 1), self._calc._disable)
            self.assertIsNone(self._calc._monitor_line(foo_code, 3))
            self.assertIs(
                self._calc._monitor_line(baz_code, 1), self._calc._disable)
            self.assertIs(
                self._calc._monitor_line(baz_code, 2), self._calc._disable)
            self.assertIs(
                self._calc._monitor_line(baz_code, 3), self._calc._disable)
            self.assertIsNone(self._calc._monitor_line(foo_code, 4))
            self.assertIsNone(self._calc._monitor_line(foo_code, 2))
            self._calc.__exit__(None, None, None)

        foo_abs = os.path.abspath('foo.py')
        self.assertEqual(set(self._calc.heatmap), {foo_abs})
        self.assertDictEqual(
            self._calc.execution_count[foo_abs],
            {1: 1, 2: 2, 3: 1, 4: 1},
        )
        expected_times = {1: 0.5, 2: 1.2, 3: 0.79, 4: 0.77}
        for lineno, expected in expected_times.items():
            self.assertAlmostEqual(
                self._calc.heatmap[foo_abs][lineno], expected)

    def testRecordLineFoldsStdlibAndAggregates(self):
        def foo_frame(lineno):
            return types.SimpleNamespace(
                f_lineno=lineno,
                f_code=types.SimpleNamespace(co_filename='foo.py'),
            )
        bar_frame = types.SimpleNamespace(
            f_lineno=1,
            f_code=types.SimpleNamespace(co_filename='site-packages/bar.py'),
        )
        baz_frame = types.SimpleNamespace(
            f_lineno=1,
            f_code=types.SimpleNamespace(co_filename='site-packages/baz.py'),
        )
        timestamps = [0.0, 0.0, 0.5, 1.5, 2.29, 3.06, 3.26]

        with mock.patch('vprof.code_heatmap.time.perf_counter',
                        side_effect=timestamps):
            self.assertEqual(
                self._calc.record_line(foo_frame(1), 'call', None),
                self._calc.record_line,
            )
            self.assertEqual(
                self._calc.record_line(foo_frame(1), 'line', None),
                self._calc.record_line,
            )
            self.assertEqual(
                self._calc.record_line(foo_frame(2), 'line', None),
                self._calc.record_line,
            )
            self.assertIsNone(
                self._calc.record_line(bar_frame, 'call', None))
            self.assertEqual(
                self._calc.record_line(foo_frame(3), 'line', None),
                self._calc.record_line,
            )
            self.assertIsNone(
                self._calc.record_line(baz_frame, 'line', None))
            self.assertEqual(
                self._calc.record_line(foo_frame(4), 'line', None),
                self._calc.record_line,
            )
            self.assertEqual(
                self._calc.record_line(foo_frame(2), 'line', None),
                self._calc.record_line,
            )
            self._calc.__exit__(None, None, None)

        foo_abs = os.path.abspath('foo.py')
        self.assertEqual(set(self._calc.heatmap), {foo_abs})
        self.assertDictEqual(
            self._calc.execution_count[foo_abs],
            {1: 1, 2: 2, 3: 1, 4: 1},
        )
        expected_times = {1: 0.5, 2: 1.2, 3: 0.79, 4: 0.77}
        for lineno, expected in expected_times.items():
            self.assertAlmostEqual(
                self._calc.heatmap[foo_abs][lineno], expected)

    def testRecordLineCreditsPostReturnTimeToCaller(self):
        def foo_frame(lineno):
            return types.SimpleNamespace(
                f_lineno=lineno,
                f_code=types.SimpleNamespace(co_filename='foo.py'),
            )

        timestamps = [0.0, 0.0, 0.01, 0.02, 0.03, 1.03]
        with mock.patch('vprof.code_heatmap.time.perf_counter',
                        side_effect=timestamps):
            self._calc.record_line(foo_frame(10), 'call', None)
            self._calc.record_line(foo_frame(10), 'line', None)
            self._calc.record_line(foo_frame(4), 'call', None)
            self._calc.record_line(foo_frame(4), 'line', None)
            self._calc.record_line(foo_frame(4), 'return', None)
            self._calc.__exit__(None, None, None)

        foo_abs = os.path.abspath('foo.py')
        self.assertDictEqual(
            self._calc.execution_count[foo_abs], {4: 1, 10: 1})
        self.assertAlmostEqual(self._calc.heatmap[foo_abs][4], 0.01)
        self.assertAlmostEqual(self._calc.heatmap[foo_abs][10], 1.01)

    def testPostReturnTimeCreditedToCallerLine(self):
        def fast():
            return 0.05

        def slow():
            return time.sleep(fast())

        with code_heatmap._CodeHeatmapCalculator() as calc:
            slow()

        this_file = os.path.abspath(__file__)
        fast_line = fast.__code__.co_firstlineno + 1
        slow_line = slow.__code__.co_firstlineno + 1
        self.assertEqual(calc.execution_count[this_file][fast_line], 1)
        self.assertEqual(calc.execution_count[this_file][slow_line], 1)
        self.assertLess(calc.heatmap[this_file][fast_line], 0.02)
        self.assertGreater(calc.heatmap[this_file][slow_line], 0.03)

    def testMonitorUnwindNeverReturnsDisable(self):
        bar_code = types.SimpleNamespace(co_filename='site-packages/bar.py')
        self.assertIsNone(
            self._calc._monitor_unwind(bar_code, 0, KeyError()))


class CodeHeatmapProfileUnitTest(unittest.TestCase):
    def setUp(self):
        self._profile = object.__new__(code_heatmap.CodeHeatmapProfiler)

    def testCalcSkips(self):
        heatmap = {1: 1, 2: 1, 3: 1}
        self.assertListEqual(self._profile._calc_skips(heatmap, 3), [])

        heatmap = {1: 1, 2: 1, 99: 1, 102: 1, 115: 10}
        self.assertListEqual(
            self._profile._calc_skips(heatmap, 115), [(2, 96), (102, 12)])

        heatmap = {1: 1, 102: 1, 103: 1, 104: 1, 105: 1}
        self.assertListEqual(
            self._profile._calc_skips(heatmap, 115), [(1, 100)])

    def testSkipLines(self):
        self._profile._MIN_SKIP_SIZE = 0

        src_lines, skip_map = ['foo', 'bar', 'baz'], []
        expected_result = [
            ['line', 1, 'foo'], ['line', 2, 'bar'], ['line', 3, 'baz']]
        self.assertListEqual(
            self._profile._skip_lines(src_lines, skip_map), expected_result)

        src_lines, skip_map = ['foo', 'bar', 'baz', 'hahaha'], [(1, 2)]
        self._profile._SKIP_LINES = 1
        expected_result = [
            ['line', 1, 'foo'], ['skip', 2], ['line', 4, 'hahaha']]
        self.assertListEqual(
            self._profile._skip_lines(src_lines, skip_map), expected_result)

        src_lines = ['foo', 'bar', 'baz', 'ha', 'haha']
        skip_map = [(2, 2)]
        expected_result = [
            ['line', 1, 'foo'], ['line', 2, 'bar'],
            ['skip', 2], ['line', 5, 'haha']]
        self.assertListEqual(
            self._profile._skip_lines(src_lines, skip_map), expected_result)

        src_lines = ['foo', 'bar', 'baz', 'ha', 'haha']
        skip_map = [(2, 1), (3, 1)]
        expected_result = [
            ['line', 1, 'foo'], ['line', 2, 'bar'],
            ['skip', 2], ['line', 5, 'haha']]
        self.assertListEqual(
            self._profile._skip_lines(src_lines, skip_map), expected_result)
