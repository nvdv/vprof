"""Unit tests for flame graph module."""
import os
import unittest
from unittest import mock

from vprof import base_profiler
from vprof import flame_graph
from vprof import stats_types


class StatProfilerUnittest(unittest.TestCase):

    def setUp(self):
        self._profiler = object.__new__(flame_graph._StatProfiler)

    def testCallTreeProperty(self):
        self.maxDiff = None
        self._profiler._call_tree = {}
        self._profiler._stats = {
            (('baz', 'f', 3), ('bar', 'f', 2), ('foo', 'f', 1)): 10,
            (('bar', 'f', 2), ('foo', 'f', 1)): 20,
            (('foo', 'f', 1),): 30,
            (('0', 'e', 4), ('baz', 'f', 3),
             ('bar', 'f', 2), ('foo', 'f', 1)): 40,
        }
        expected_result = {
            'stack': ('foo', 'f', 1),
            'sampleCount': 100,
            'colorHash': base_profiler.hash_name('foo @ f'),
            'category': stats_types.CodeOrigin.USER,
            'samplePercentage': 100.0,
            'children': [{
                'stack': ('bar', 'f', 2),
                'sampleCount': 70,
                'colorHash': base_profiler.hash_name('bar @ f'),
                'category': stats_types.CodeOrigin.USER,
                'samplePercentage': 70.0,
                'children': [{
                    'stack': ('baz', 'f', 3),
                    'sampleCount': 50,
                    'colorHash': base_profiler.hash_name('baz @ f'),
                    'category': stats_types.CodeOrigin.USER,
                    'samplePercentage': 50.0,
                    'children': [{
                        'stack': ('0', 'e', 4),
                        'colorHash': base_profiler.hash_name('0 @ e'),
                        'category': stats_types.CodeOrigin.USER,
                        'sampleCount': 40,
                        'samplePercentage': 40.0,
                        'children': []
                    }]
                }]
            }]
        }
        self.assertDictEqual(self._profiler.call_tree, expected_result)

    def testCallTreeEmptyStats(self):
        self._profiler._stats = {}
        self.assertDictEqual(self._profiler.call_tree, {})

    def testCallTreeSelectsDominantRoot(self):
        self._profiler._stats = {
            (('startup', 'imp.py', 1),): 1,
            (('work', 'app.py', 10), ('<module>', 'app.py', 1)): 25,
        }
        tree = self._profiler.call_tree
        self.assertEqual(tree['stack'], ('<module>', 'app.py', 1))
        self.assertEqual(tree['sampleCount'], 25)

    @mock.patch('vprof.flame_graph.signal.setitimer')
    def testSampleIgnoresEmptyStack(self, unused_setitimer_mock):
        prof = flame_graph._StatProfiler()
        frame = flame_graph.inspect.currentframe()
        prof.base_frame = frame
        prof.sample(0, frame)
        self.assertEqual(len(prof._stats), 0)

    def testCategoryPercentages(self):
        self._profiler._stats = {}
        self.assertDictEqual(self._profiler.category_percentages, {})

        stdlib_file = os.path.join(base_profiler._STDLIB_PATHS[0], 'mod.py')
        self._profiler._stats = {
            (('work', 'app.py', 10), ('<module>', 'app.py', 1)): 3,
            (('fit', '/env/site-packages/pkg.py', 20),
             ('work', 'app.py', 10)): 4,
            (('loads', stdlib_file, 30),
             ('fit', '/env/site-packages/pkg.py', 20)): 2,
            (('len', '~', 0), ('work', 'app.py', 10)): 1,
        }
        self.assertDictEqual(
            self._profiler.category_percentages,
            {
                'user': 30.0, 'third_party': 40.0,
                'stdlib': 20.0, 'builtin': 10.0,
            },
        )
