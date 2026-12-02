"""Unit tests for runner module."""
import asyncio
import unittest
import urllib.error
from unittest import mock

from vprof import rprofile
from vprof import runner


class RunnerUnittest(unittest.TestCase):

    @mock.patch('vprof.runner.run_profilers')
    @mock.patch('gzip.compress')
    @mock.patch('urllib.request.urlopen')
    def testRun_CheckResult(self, unused_urlopen_mock,
                            unused_compress_mock, run_mock):
        run_mock.return_value = {
            'h': {'result': 'foobar', 'total': 200},
            'p': {'result': 'foobar', 'total': 500}
        }
        def func(x, y):
            return x + y
        result = runner.run(func, 'hp', args=('foo', 'bar'))
        self.assertEqual(result, 'foobar')

    @mock.patch('vprof.runner.run_profilers')
    @mock.patch('gzip.compress')
    @mock.patch('urllib.request.urlopen')
    @mock.patch('json.dumps')
    def testRun_CheckStats(self, json_mock, unused_urlopen_mock,
                           unused_compress_mock, run_mock):
        run_mock.return_value = {
            'h': {'result': 'foobar', 'total': 200},
            'p': {'result': 'foobar', 'total': 500}
        }
        def func(x, y):
            return x + y
        runner.run(func, 'hp', args=('foo', 'bar'))
        json_mock.assert_called_with({
            'h': {'total': 200},
            'p': {'total': 500}
        })

    def testRunProfilers_AmbiguousConfig(self):
        with self.assertRaises(runner.AmbiguousConfigurationError):
            runner.run_profilers('dummy.py', 'mm')
        with self.assertRaises(runner.AmbiguousConfigurationError):
            runner.run_profilers('dummy.py', 'chc')

    def testRunProfilers_BadOption(self):
        with self.assertRaises(runner.BadOptionError):
            runner.run_profilers('dummy.py', 'z')
        with self.assertRaises(runner.BadOptionError):
            runner.run_profilers('dummy.py', 'mx')

    def testRunProfilers_RunsRequestedProfilers(self):
        prof_m = mock.MagicMock()
        prof_m.return_value.run.return_value = {'m_stat': 1}
        prof_h = mock.MagicMock()
        prof_h.return_value.run.return_value = {'h_stat': 2}
        with mock.patch.object(
                runner, '_PROFILERS', (('m', prof_m), ('h', prof_h))):
            stats = runner.run_profilers('dummy.py', 'hm')
        self.assertEqual(list(stats.keys()), ['m', 'h'])
        self.assertEqual(stats, {'m': {'m_stat': 1}, 'h': {'h_stat': 2}})

    def testRunProfilers_AsyncFunction(self):
        async def async_add(x, y):
            await asyncio.sleep(0)
            return x + y

        stats = runner.run_profilers((async_add, (2, 3), {}), 'mhp')
        self.assertEqual(stats['m']['result'], 5)
        self.assertEqual(stats['h']['result'], 5)
        self.assertEqual(stats['p']['result'], 5)
        self.assertGreater(stats['m']['totalEvents'], 0)
        self.assertGreater(len(stats['h']['heatmaps'][0]['executionCount']), 0)
        self.assertGreater(stats['p']['totalCalls'], 0)

    @mock.patch('vprof.runner.run_profilers')
    @mock.patch('gzip.compress', return_value=b'gz')
    @mock.patch('urllib.request.urlopen')
    def testRun_UsesEnvHostAndPort(self, urlopen_mock,
                                   _compress_mock, run_mock):
        run_mock.return_value = {'p': {'result': 42}}
        with mock.patch.dict(
            'os.environ', {'VPROF_HOST': '127.0.0.2', 'VPROF_PORT': '9123'}
        ):
            runner.run(lambda: 42, 'p', timeout=3.5)
        req = urlopen_mock.call_args.args[0]
        self.assertEqual(req.full_url, 'http://127.0.0.2:9123')
        self.assertEqual(urlopen_mock.call_args.kwargs['timeout'], 3.5)

    @mock.patch('vprof.runner.run_profilers')
    @mock.patch('urllib.request.urlopen',
                side_effect=urllib.error.URLError('Connection refused'))
    def testRun_RaisesRemoteServerErrorWhenUnreachable(
            self, _urlopen_mock, run_mock):
        run_mock.return_value = {'p': {'result': 1}}
        with self.assertRaisesRegex(runner.RemoteServerError, 'vprof -r'):
            runner.run(lambda: 1, 'p', host='localhost', port=9999)

    @mock.patch('vprof.runner.run', return_value=7)
    def testProfileDecorator(self, run_mock):
        @rprofile('cmhp', host='127.0.0.1', port=9000)
        def add(a, b=0):
            return a + b

        self.assertEqual(add(3, b=4), 7)
        run_mock.assert_called_once()
        call_args = run_mock.call_args
        self.assertEqual(call_args.args[1], 'cmhp')
        self.assertEqual(call_args.kwargs['args'], (3,))
        self.assertEqual(call_args.kwargs['kwargs'], {'b': 4})
        self.assertEqual(call_args.kwargs['host'], '127.0.0.1')
        self.assertEqual(call_args.kwargs['port'], 9000)

    def testProfileDecoratorDisabledReturnsOriginal(self):
        def orig(x):
            return x * 2

        decorated = rprofile('p', enabled=False)(orig)
        self.assertIs(decorated, orig)
