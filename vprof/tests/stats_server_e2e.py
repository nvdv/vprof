"""End-to-end HTTP server tests for vprof.stats_server."""
import functools
import gzip
import http.client
import json
import threading
import unittest

from vprof import stats_server

_HOST = '127.0.0.1'
_POLL_INTERVAL = 0.01


class StatsServerEndToEndTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.profile_stats = {}
        handler = functools.partial(
            stats_server.StatsHandler, cls.profile_stats, debug_mode=False
        )
        cls.server = stats_server.StatsServer((_HOST, 0), handler)
        cls.thread = threading.Thread(
            target=cls.server.serve_forever,
            kwargs={'poll_interval': _POLL_INTERVAL},
        )
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self):
        with self.server._profile_lock:
            self.profile_stats.clear()
            self.profile_stats.update({'p': {'totalTime': 0.25}})
            self.server._cached_profile_bytes = None

    def _request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection(_HOST, self.server.server_port)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            resp = conn.getresponse()
            data = resp.read()
            return resp.status, dict(resp.getheaders()), data
        finally:
            conn.close()

    def testGetRootServesProfileHtmlGzipped(self):
        status, headers, data = self._request('GET', '/')
        self.assertEqual(status, 200)
        self.assertEqual(headers.get('Content-Encoding'), 'gzip')
        self.assertIn('text/html', headers.get('Content-type', ''))
        body = gzip.decompress(data)
        self.assertIn(b'<title>vprof</title>', body)

    def testGetStaticCssAsset(self):
        status, headers, data = self._request('GET', '/css/vprof.css')
        self.assertEqual(status, 200)
        self.assertEqual(headers.get('Content-Encoding'), 'gzip')
        self.assertIn('text/css', headers.get('Content-type', ''))
        body = gzip.decompress(data)
        self.assertIn(b'.main-tab-header', body)

    def testGetStaticAssetWithQueryString(self):
        status, headers, data = self._request('GET', '/css/vprof.css?v=1')
        self.assertEqual(status, 200)
        self.assertEqual(headers.get('Content-Encoding'), 'gzip')
        self.assertIn(b'.main-tab-header', gzip.decompress(data))

    def testGetMissingFileOrDirectoryReturns404(self):
        for path in ('/no_such_asset.js', '/css'):
            status, _, _ = self._request('GET', path)
            self.assertEqual(status, 404, msg=path)

    def testGetPathTraversalReturns404(self):
        for bad_path in (
            '/../__init__.py',
            '/%2e%2e/__init__.py',
            '/css/../../stats_server.py',
            '/../stats_server.py',
        ):
            status, _, _ = self._request('GET', bad_path)
            self.assertEqual(status, 404, msg=bad_path)

    def testGetAndPostProfileStats(self):
        status, headers, data = self._request('GET', '/profile')
        self.assertEqual(status, 200)
        self.assertIn('application/json', headers.get('Content-type', ''))
        self.assertEqual(
            json.loads(gzip.decompress(data).decode('utf-8')),
            {'p': {'totalTime': 0.25}},
        )

        post_payload = gzip.compress(
            json.dumps({'m': {'totalEvents': 10}}).encode('utf-8')
        )
        status, _, _ = self._request(
            'POST', '/profile', body=post_payload,
            headers={'Content-Length': str(len(post_payload))},
        )
        self.assertEqual(status, 200)

        status, _, data = self._request('GET', '/profile')
        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(gzip.decompress(data).decode('utf-8')),
            {'m': {'totalEvents': 10}},
        )

    def testPostInvalidPayloadsReturn400(self):
        cases = [
            (b'not-gzip-data', None),
            (gzip.compress(b'{not valid json'), None),
            (gzip.compress(b'[1, 2, 3]'), None),
            (b'', {'Content-Length': 'invalid'}),
        ]
        for body, headers in cases:
            hdrs = headers if headers is not None else {
                'Content-Length': str(len(body))
            }
            status, _, _ = self._request('POST', '/profile', body=body,
                                         headers=hdrs)
            self.assertEqual(status, 400)

        # Existing profile data should remain intact after rejected POSTs.
        status, _, data = self._request('GET', '/profile')
        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(gzip.decompress(data).decode('utf-8')),
            {'p': {'totalTime': 0.25}},
        )

    def testConcurrentGetAndPostProfileStats(self):
        errors = []

        def writer():
            try:
                for i in range(15):
                    body = gzip.compress(
                        json.dumps({'p': {'totalTime': i}}).encode('utf-8')
                    )
                    status, _, _ = self._request(
                        'POST', '/profile', body=body,
                        headers={'Content-Length': str(len(body))},
                    )
                    self.assertEqual(status, 200)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        def reader():
            try:
                for _ in range(15):
                    status, _, data = self._request('GET', '/profile')
                    self.assertEqual(status, 200)
                    parsed = json.loads(gzip.decompress(data).decode('utf-8'))
                    self.assertIn('p', parsed)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [
            threading.Thread(target=writer),
            threading.Thread(target=reader),
            threading.Thread(target=reader),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
            self.assertFalse(t.is_alive())
        self.assertEqual(errors, [])
