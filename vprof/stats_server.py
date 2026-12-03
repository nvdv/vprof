"""Profiler server."""
import functools
import gzip
import json
import mimetypes
import os
import socketserver
import sys
import threading
import urllib.parse
import webbrowser
import zlib
from collections.abc import Callable
from collections.abc import Sequence
from http import server
from typing import Any

_STATIC_DIR = 'ui'
_PROFILE_HTML = f'{_STATIC_DIR}/profile.html'
_GZIP_COMPRESS_LEVEL = 1


class StatsServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    """Declares multithreaded HTTP server."""
    allow_reuse_address = True

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self._profile_lock = threading.Lock()
        self._cached_profile_bytes: bytes | None = None
        super().__init__(*args, **kwargs)

    @property
    def server_port(self) -> int:
        """Returns bound server port."""
        return int(self.server_address[1])


class StatsHandler(server.SimpleHTTPRequestHandler):
    """Program stats request handler."""

    def __init__(
            self,
            profile_json: dict[str, Any],
            *args: Any,
            debug_mode: bool = True,
            **kwargs: Any
    ) -> None:
        self._profile_json = profile_json
        self._debug_mode = debug_mode
        self.uri_map: dict[str, Callable[[], tuple[bytes, str]]] = {
            '/': self._handle_root,
            '/profile': self._handle_profile,
        }
        super().__init__(*args, **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        """Logs HTTP server messages only when debug_mode is enabled."""
        if self._debug_mode:
            super().log_message(format, *args)

    @staticmethod
    def _handle_root() -> tuple[bytes, str]:
        """Handles index.html requests."""
        res_filename = os.path.join(
            os.path.dirname(__file__), _PROFILE_HTML)
        with open(res_filename, 'rb') as res_file:
            content = res_file.read()
        return content, 'text/html'

    def _handle_profile(self) -> tuple[bytes, str]:
        """Handles profile stats requests."""
        return json.dumps(self._profile_json).encode(), 'application/json'

    def _handle_other(self) -> tuple[bytes | None, str | None]:
        """Handles static files requests."""
        static_root = os.path.realpath(
            os.path.join(os.path.dirname(__file__), _STATIC_DIR))
        rel_path = urllib.parse.unquote(self.path.split('?', 1)[0]).lstrip('/')
        res_filename = os.path.realpath(os.path.join(static_root, rel_path))
        if (os.path.commonpath([static_root, res_filename]) != static_root or
                not os.path.isfile(res_filename)):
            return None, None
        with open(res_filename, 'rb') as res_file:
            content = res_file.read()
        content_type, _ = mimetypes.guess_type(res_filename)
        return content, content_type or 'application/octet-stream'

    def do_GET(self) -> None:
        """Handles HTTP GET requests."""
        srv = getattr(self, 'server', None)
        if self.path == '/profile' and isinstance(srv, StatsServer):
            with srv._profile_lock:
                if srv._cached_profile_bytes is None:
                    content, _ = self._handle_profile()
                    srv._cached_profile_bytes = gzip.compress(
                        content, compresslevel=_GZIP_COMPRESS_LEVEL)
                compressed_content = srv._cached_profile_bytes
            content_type: str | None = 'application/json'
        else:
            handler = self.uri_map.get(self.path) or self._handle_other
            content, content_type = handler()
            if content is None:
                self.send_error(404, 'File not found')
                return
            compressed_content = gzip.compress(
                content, compresslevel=_GZIP_COMPRESS_LEVEL)
        self._send_response(
            200, headers=(('Content-type', f'{content_type}; charset=utf-8'),
                          ('Content-Encoding', 'gzip'),
                          ('Content-Length', str(len(compressed_content)))))
        try:
            self.wfile.write(compressed_content)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self) -> None:
        """Handles HTTP POST requests."""
        raw_length = self.headers.get('Content-Length')
        if raw_length is None:
            self.send_error(400, 'Missing Content-Length header')
            return
        try:
            content_length = int(raw_length)
        except ValueError:
            self.send_error(400, 'Invalid Content-Length header')
            return
        if content_length < 0:
            self.send_error(400, 'Invalid Content-Length header')
            return

        post_data = self.rfile.read(content_length)
        try:
            json_data = gzip.decompress(post_data)
            payload = json.loads(json_data.decode('utf-8'))
        except (OSError, EOFError, zlib.error, UnicodeDecodeError,
                json.JSONDecodeError):
            self.send_error(400, 'Invalid gzipped JSON payload')
            return
        if not isinstance(payload, dict):
            self.send_error(400, 'Expected JSON object payload')
            return

        srv = getattr(self, 'server', None)
        if isinstance(srv, StatsServer):
            with srv._profile_lock:
                self._profile_json.clear()
                self._profile_json.update(payload)
                srv._cached_profile_bytes = None
        else:
            self._profile_json.clear()
            self._profile_json.update(payload)
        self._send_response(
            200, headers=(('Content-type', 'application/json; charset=utf-8'),
                          ('Content-Length', '0')))

    def _send_response(
            self,
            http_code: int,
            message: str | None = None,
            headers: Sequence[tuple[str, str]] | None = None
    ) -> None:
        """Sends HTTP response code, message and headers."""
        self.send_response(http_code, message)
        if headers:
            for header in headers:
                self.send_header(*header)
            self.end_headers()


def start(
        host: str,
        port: int,
        profiler_stats: dict[str, Any],
        dont_start_browser: bool,
        debug_mode: bool
) -> None:
    """Starts HTTP server with specified parameters.

    Args:
        host: Server host name.
        port: Server port.
        profiler_stats: A dict with collected program stats.
        dont_start_browser: Whether to open browser after profiling.
        debug_mode: Whether to log HTTP requests to stderr.
    """
    stats_handler = functools.partial(
        StatsHandler, profiler_stats, debug_mode=debug_mode)
    httpd = StatsServer((host, port), stats_handler)
    url = f'http://{host}:{httpd.server_port}/'
    print(f'Serving vprof at {url}')
    if not dont_start_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print('Stopping...')
        sys.exit(0)
