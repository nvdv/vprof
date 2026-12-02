"""Module with functions that run profilers."""
import functools
import gzip
import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from vprof import code_heatmap
from vprof import flame_graph
from vprof import memory_profiler
from vprof import profiler

_PROFILERS: tuple[tuple[str, type], ...] = (
    ('m', memory_profiler.MemoryProfiler),
    ('c', flame_graph.FlameGraphProfiler),
    ('h', code_heatmap.CodeHeatmapProfiler),
    ('p', profiler.Profiler)
)


class Error(Exception):
    """Base exception for current module."""


class AmbiguousConfigurationError(Error):
    """Raised when profiler configuration is ambiguous."""


class BadOptionError(Error):
    """Raised when unknown options are present in the configuration."""


class RemoteServerError(Error):
    """Raised when sending stats to a remote vprof server fails."""


def run_profilers(
        run_object: Any, prof_config: str, verbose: bool = False
) -> dict[str, Any]:
    """Runs profilers on run_object.

    Args:
        run_object: An object (string or tuple) for profiling.
        prof_config: A string with profilers configuration.
        verbose: True if info about running profilers should be shown.
    Returns:
        An ordered dictionary with collected stats.
    Raises:
        AmbiguousConfigurationError: when prof_config is ambiguous.
        BadOptionError: when unknown options are present in configuration.
    """
    if len(prof_config) > len(set(prof_config)):
        raise AmbiguousConfigurationError(
            f'Profiler configuration {prof_config} is ambiguous')

    available_profilers = {opt for opt, _ in _PROFILERS}
    for option in prof_config:
        if option not in available_profilers:
            raise BadOptionError(f'Unknown option: {option}')

    run_stats: dict[str, Any] = {}
    present_profilers = ((o, p) for o, p in _PROFILERS if o in prof_config)
    for option, prof in present_profilers:
        curr_profiler = prof(run_object)
        if verbose:
            print(f'Running {curr_profiler.__class__.__name__}...')
        run_stats[option] = curr_profiler.run()
    return run_stats


_DEFAULT_HOST = 'localhost'
_DEFAULT_PORT = 8000
_DEFAULT_TIMEOUT = 10.0
_GZIP_COMPRESS_LEVEL = 1


def run(  # noqa: PLR0913, PLR0917
        func: Callable[..., Any],
        options: str,
        args: tuple[Any, ...] = (),
        kwargs: dict[str, Any] | None = None,
        host: str | None = None,
        port: int | None = None,
        timeout: float = _DEFAULT_TIMEOUT
) -> Any:
    """Runs profilers on a function.

    Args:
        func: A Python function.
        options: A string with profilers configuration (i.e. 'cmh').
        args: func non-keyword arguments.
        kwargs: func keyword arguments.
        host: Host name to send collected data (defaults to VPROF_HOST or
            'localhost').
        port: Port number to send collected data (defaults to VPROF_PORT or
            8000).
        timeout: HTTP request timeout in seconds.

    Returns:
        A result of func execution.
    Raises:
        RemoteServerError: when uploading stats to the remote server fails.
    """
    if kwargs is None:
        kwargs = {}
    if host is None:
        host = os.environ.get('VPROF_HOST', _DEFAULT_HOST)
    if port is None:
        port = int(os.environ.get('VPROF_PORT', _DEFAULT_PORT))
    run_stats = run_profilers((func, args, kwargs), options)

    result = None
    for prof_stats in run_stats.values():
        if result is None:
            result = prof_stats['result']
        del prof_stats['result']  # Don't send result to remote host

    post_data = gzip.compress(
        json.dumps(run_stats).encode('utf-8'),
        compresslevel=_GZIP_COMPRESS_LEVEL,
    )
    url = f'http://{host}:{port}'
    request = urllib.request.Request(
        url,
        data=post_data,
        headers={
            'Content-Type': 'application/json',
            'Content-Encoding': 'gzip',
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout):
            pass
    except urllib.error.URLError as exc:
        raise RemoteServerError(
            f'Failed to send profile to {url}: {exc.reason}. '
            'Is "vprof -r" running?'
        ) from exc
    return result


def rprofile(  # noqa: PLR0913, PLR0917
        options: str,
        host: str | None = None,
        port: int | None = None,
        timeout: float = _DEFAULT_TIMEOUT,
        enabled: bool = True
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator that profiles a function and sends stats to a remote server.

    Args:
        options: A string with profilers configuration (i.e. 'cmhp').
        host: Remote server host (defaults to VPROF_HOST or 'localhost').
        port: Remote server port (defaults to VPROF_PORT or 8000).
        timeout: HTTP request timeout in seconds.
        enabled: When False, returns the original function with no overhead.
    """
    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        if not enabled:
            return func

        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            return run(
                func, options, args=args, kwargs=kwargs,
                host=host, port=port, timeout=timeout,
            )
        return wrapper

    return decorator
