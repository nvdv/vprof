"""Unit tests for Python profiler wrapper."""
import unittest
from unittest import mock

from vprof import base_profiler
from vprof import profiler
from vprof import stats_types


class ProfilerUnittest(unittest.TestCase):

    def setUp(self):
        self._profiler = object.__new__(profiler.Profiler)

    def testTransformStats(self):
        prof = mock.MagicMock()
        prof.total_tt = 0.075
        prof.stats = {
            ('fname1', 1, 'func1'): (5, 10, 0.001, 0.01, ()),
            ('fname1', 5, 'func2'): (10, 15, 0.002, 0.02, ()),
            ('fname2', 11, '<func3>'): (15, 20, 0.003, 0.045, ())
        }
        expected_results = [
            ('fname2', 11, '<func3>', 0.045, 60.0, 20, 15, 0.003, 'fname2',
             base_profiler.hash_name('<func3> @ fname2'), False,
             stats_types.CodeOrigin.USER),
            ('fname1', 5, 'func2', 0.02, 26.6667, 15, 10, 0.002, 'fname1',
             base_profiler.hash_name('func2 @ fname1'), False,
             stats_types.CodeOrigin.USER),
            ('fname1', 1, 'func1', 0.01, 13.3333, 10, 5, 0.001, 'fname1',
             base_profiler.hash_name('func1 @ fname1'), False,
             stats_types.CodeOrigin.USER),
        ]

        self.assertListEqual(
            self._profiler._transform_stats(prof), expected_results)

    def testTransformStatsFiltersCProfileInternals(self):
        prof = mock.MagicMock()
        prof.total_tt = 0.1
        prof.stats = {
            ('~', 0, '<built-in method builtins.exec>'): (1, 1, 0.0, 0.1, {}),
            ('~', 0, "<method 'disable' of '_lsprof.Profiler' objects>"): (
                1, 1, 0.001, 0.001, {}
            ),
            ('app.py', 1, '<module>'): (1, 1, 0.099, 0.099, {}),
        }
        records = self._profiler._transform_stats(prof)
        self.assertEqual([r[2] for r in records], ['<module>'])

    def testTransformStatsKeepsUserExecCalls(self):
        prof = mock.MagicMock()
        prof.total_tt = 0.1
        prof.stats = {
            ('~', 0, '<built-in method builtins.exec>'): (
                1, 1, 0.02, 0.02, {('app.py', 10, 'run_dynamic'): (1, 1, 0, 0)}
            ),
            ('app.py', 10, 'run_dynamic'): (1, 1, 0.08, 0.1, {}),
        }
        records = self._profiler._transform_stats(prof)
        self.assertEqual(
            [r[2] for r in records],
            ['run_dynamic', '<built-in method builtins.exec>'],
        )

    def testTransformStatsSubtractsRootExecWhenInnerExecExists(self):
        prof = mock.MagicMock()
        prof.total_tt = 0.4
        prof.stats = {
            ('~', 0, '<built-in method builtins.exec>'): (
                1, 3, 0.001, 0.4,
                {('dataclasses.py', 1, 'add_fns'): (2, 2, 0.0005, 0.002)},
            ),
            ('app.py', 1, '<module>'): (1, 1, 0.398, 0.398, {}),
        }
        records = self._profiler._transform_stats(prof)
        self.assertEqual(
            [r[2] for r in records],
            ['<module>', '<built-in method builtins.exec>'],
        )
        exec_rec = records[1]
        self.assertEqual(exec_rec[3], 0.002)
        self.assertEqual(exec_rec[4], 0.5)
        self.assertEqual(exec_rec[5], 2)
        self.assertEqual(exec_rec[6], 2)

    def testComputeCategoryPercentages(self):
        self.assertDictEqual(
            self._profiler._compute_category_percentages([]), {})
        records = [
            ('app.py', 1, 'main', 0.5, 50.0, 1, 1, 0.3, 'app.py', 1, False,
             stats_types.CodeOrigin.USER),
            ('pkg.py', 2, 'fit', 0.4, 40.0, 1, 1, 0.4, 'pkg.py', 2, False,
             stats_types.CodeOrigin.THIRD_PARTY),
            ('json.py', 3, 'loads', 0.2, 20.0, 1, 1, 0.2, 'json.py', 3, True,
             stats_types.CodeOrigin.STDLIB),
            ('~', 0, 'len', 0.1, 10.0, 1, 1, 0.1, '~', 4, True,
             stats_types.CodeOrigin.BUILTIN),
        ]
        self.assertDictEqual(
            self._profiler._compute_category_percentages(records),
            {
                'user': 30.0, 'third_party': 40.0,
                'stdlib': 20.0, 'builtin': 10.0,
            },
        )
