"""Unit tests for vprof.stats_server."""
import os
import unittest
from unittest import mock

from vprof import stats_server


def _make_handler(path='/', profile_json=None, debug_mode=False):
    handler = stats_server.StatsHandler.__new__(stats_server.StatsHandler)
    handler._profile_json = {} if profile_json is None else profile_json
    handler._debug_mode = debug_mode
    handler.path = path
    return handler


class StatsHandlerUnittest(unittest.TestCase):

    def testHandleRootReturnsProfileHtml(self):
        content, content_type = stats_server.StatsHandler._handle_root()
        self.assertEqual(content_type, 'text/html')
        self.assertIn(b'<title>vprof</title>', content)

    def testHandleProfileReturnsJson(self):
        handler = _make_handler(profile_json={'p': {'totalTime': 0.5}})
        content, content_type = handler._handle_profile()
        self.assertEqual(content_type, 'application/json')
        self.assertEqual(content, b'{"p": {"totalTime": 0.5}}')

    def testHandleOtherServesStaticAsset(self):
        handler = _make_handler(path='/css/vprof.css')
        content, content_type = handler._handle_other()
        self.assertEqual(content_type, 'text/css')
        self.assertIsNotNone(content)
        self.assertIn(b'.main-tab-header', content)

    def testHandleOtherStripsQueryString(self):
        handler = _make_handler(path='/css/vprof.css?cachebust=1')
        content, content_type = handler._handle_other()
        self.assertEqual(content_type, 'text/css')
        self.assertIsNotNone(content)

    def testHandleOtherMissingFileReturnsNone(self):
        handler = _make_handler(path='/does_not_exist.js')
        self.assertEqual(handler._handle_other(), (None, None))

    def testHandleOtherDirectoryReturnsNone(self):
        handler = _make_handler(path='/css')
        self.assertEqual(handler._handle_other(), (None, None))

    def testHandleOtherBlocksPathTraversal(self):
        for bad_path in (
            '/../__init__.py',
            '/%2e%2e/__init__.py',
            '/css/../../__init__.py',
            '/../stats_server.py',
        ):
            handler = _make_handler(path=bad_path)
            self.assertEqual(
                handler._handle_other(), (None, None), msg=bad_path
            )

    @mock.patch('vprof.stats_server.StatsServer')
    @mock.patch('vprof.stats_server.webbrowser.open')
    def testStartRespectsDontStartBrowserAndKeyboardInterrupt(
        self, open_mock, server_cls_mock
    ):
        server_cls_mock.return_value.serve_forever.side_effect = (
            KeyboardInterrupt
        )
        with self.assertRaises(SystemExit) as cm:
            stats_server.start('localhost', 8000, {}, True, False)
        self.assertEqual(cm.exception.code, 0)
        open_mock.assert_not_called()

    @mock.patch('vprof.stats_server.StatsServer')
    @mock.patch('vprof.stats_server.webbrowser.open')
    def testStartOpensBrowserWhenEnabled(self, open_mock, server_cls_mock):
        stats_server.start('127.0.0.1', 8080, {}, False, False)
        open_mock.assert_called_once_with('http://127.0.0.1:8080/')
        server_cls_mock.return_value.serve_forever.assert_called_once()

    def testStaticRootExists(self):
        ui_dir = os.path.join(
            os.path.dirname(stats_server.__file__), stats_server._STATIC_DIR
        )
        self.assertTrue(os.path.isdir(ui_dir))

    def testDoGetIgnoresClientDisconnect(self):
        for exc_cls in (BrokenPipeError, ConnectionResetError):
            handler = _make_handler(path='/profile', profile_json={'p': {}})
            handler.uri_map = {'/profile': handler._handle_profile}
            handler._send_response = mock.MagicMock()
            handler.wfile = mock.MagicMock()
            handler.wfile.write.side_effect = exc_cls
            handler.do_GET()
            handler.wfile.write.assert_called_once()
