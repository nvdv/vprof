"""Base class of a profiler wrapper."""
import asyncio
import contextlib
import fnmatch
import inspect
import multiprocessing
import os
import pkgutil
import shlex
import sys
import sysconfig
import types
import zlib
from collections.abc import Callable
from collections.abc import Generator
from collections.abc import Mapping
from typing import Any

from vprof import stats_types

CodeOrigin = stats_types.CodeOrigin


def _collect_stdlib_paths() -> list[str]:
    """Collects absolute and symlink-resolved standard library paths."""
    raw_prefixes = (
        sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix
    )
    prefixes = tuple({
        os.path.normcase(p)
        for base in raw_prefixes
        for p in (os.path.abspath(base), os.path.realpath(base))
    })
    candidates: list[str] = []
    for key in ('stdlib', 'platstdlib'):
        path = sysconfig.get_path(key)
        if path:
            candidates.append(path)
    for path in sys.path:
        if os.path.isdir(path):
            abs_p = os.path.normcase(os.path.abspath(path))
            real_p = os.path.normcase(os.path.realpath(path))
            if abs_p.startswith(prefixes) or real_p.startswith(prefixes):
                candidates.append(path)
    seen: set[str] = set()
    result: list[str] = []
    for path in candidates:
        for resolved in (os.path.abspath(path), os.path.realpath(path)):
            if resolved not in seen:
                seen.add(resolved)
                result.append(resolved)
    return result


_STDLIB_PATHS = _collect_stdlib_paths()


def classify_code_origin(filename: str) -> CodeOrigin:
    """Classifies a file path as user, third_party, stdlib, or builtin."""
    if not filename or filename == '~' or (
            filename.startswith('<') and filename.endswith('>')):
        return CodeOrigin.BUILTIN
    if 'site-packages' in filename or 'dist-packages' in filename:
        return CodeOrigin.THIRD_PARTY
    norm_path = os.path.normcase(filename)
    real_path = os.path.normcase(os.path.realpath(filename))
    for stdlib_path in _STDLIB_PATHS:
        pattern = os.path.normcase(stdlib_path) + '*'
        if (fnmatch.fnmatchcase(norm_path, pattern) or
                fnmatch.fnmatchcase(real_path, pattern)):
            return CodeOrigin.STDLIB
    return CodeOrigin.USER


def compute_category_percentages(
        category_totals: Mapping[CodeOrigin, float]
) -> dict[str, float]:
    """Converts per-category totals into percentage shares summing to 100%."""
    total = sum(category_totals.values())
    if total == 0:
        return {}
    return {
        str(cat): round(100.0 * category_totals.get(cat, 0.0) / total, 4)
        for cat in CodeOrigin
    }


def get_pkg_module_names(package_path: str) -> set[str]:
    """Returns module filenames from package.

    Args:
        package_path: Path to Python package.
    Returns:
        A set of module filenames.
    """
    module_names = set()
    for fobj, modname, _ in pkgutil.iter_modules(path=[package_path]):
        fobj_path = getattr(fobj, 'path', package_path)
        filename = os.path.join(fobj_path, f'{modname}.py')
        if os.path.exists(filename):
            module_names.add(os.path.abspath(filename))
    return module_names


def hash_name(name: str) -> int:
    """Computes hash of the name."""
    return zlib.crc32(name.encode('utf-8'))


def _get_stdin_tty() -> str | None:
    """Returns the TTY device path for stdin on POSIX, if any."""
    if sys.platform == 'win32' or sys.stdin is None:
        return None
    try:
        if sys.stdin.isatty():
            return os.ttyname(sys.stdin.fileno())
    except (AttributeError, OSError, ValueError):
        return None
    return None


def _attach_stdin_tty(tty_path: str) -> None:
    """Re-attaches fd 0 and sys.stdin to tty_path in a child process."""
    try:
        tty_fd = os.open(tty_path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.dup2(tty_fd, 0)
    finally:
        if tty_fd != 0:
            os.close(tty_fd)
    encoding = getattr(sys.stdin, 'encoding', None) or 'utf-8'
    sys.stdin = open(0, encoding=encoding, closefd=False)


class ProcessWithException(multiprocessing.Process):
    """Process subclass that propagates exceptions to parent process.

    Also handles sending function output to parent process.
    Args:
        parent_conn: Parent end of multiprocessing.Pipe.
        child_conn: Child end of multiprocessing.Pipe.
    """

    _target: Callable[..., Any]
    _args: tuple[Any, ...]
    _kwargs: dict[str, Any]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.parent_conn, self.child_conn = multiprocessing.Pipe()
        self._stdin_tty = _get_stdin_tty()

    def run(self) -> None:
        self.parent_conn.close()
        if self._stdin_tty is not None:
            _attach_stdin_tty(self._stdin_tty)
        try:
            output = self._target(*self._args, **self._kwargs)
            self.child_conn.send((output, None))
        except Exception as exc:
            self.child_conn.send((None, exc))
        finally:
            self.child_conn.close()

    def recv_result(self) -> tuple[Any, Exception | None]:
        """Returns (output, exception) tuple from child process."""
        try:
            return self.parent_conn.recv()
        finally:
            self.parent_conn.close()


def run_in_separate_process(
        func: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Runs function in separate process.

    This function is used instead of a decorator, since Python multiprocessing
    module can't serialize decorated function on all platforms.
    """
    process = ProcessWithException(target=func, args=args, kwargs=kwargs)
    process.start()
    process.child_conn.close()
    try:
        output, exc = process.recv_result()
    finally:
        process.join()
    if exc:
        raise exc
    return output


class BaseProfiler:
    """Base class for a profiler wrapper."""

    _run_object: Any
    _run_args: Any
    _run_kwargs: dict[str, Any]
    _object_name: str
    _globs: dict[str, Any]
    profile: Callable[[], Any]

    def __init__(self, run_object: Any) -> None:
        """Initializes profiler.

        Args:
            run_object: object to be profiled.
        """
        run_obj_type = self.get_run_object_type(run_object)
        if run_obj_type == 'module':
            self.init_module(run_object)
        elif run_obj_type == 'package':
            self.init_package(run_object)
        else:
            self.init_function(run_object)

    @staticmethod
    def get_run_object_type(run_object: Any) -> str:
        """Determines run object type."""
        if isinstance(run_object, tuple):
            return 'function'
        run_object, _, _ = run_object.partition(' ')
        if os.path.isdir(run_object):
            return 'package'
        return 'module'

    def init_module(self, run_object: str) -> None:
        """Initializes profiler with a module."""
        self.profile = self.profile_module
        self._run_object, _, self._run_args = run_object.partition(' ')
        self._object_name = f'{self._run_object} (module)'
        self._globs = {
            '__file__': self._run_object,
            '__name__': '__main__',
            '__package__': None,
        }
        program_path = os.path.dirname(self._run_object)
        if sys.path[0] != program_path:
            sys.path.insert(0, program_path)
        self._replace_sysargs()

    def init_package(self, run_object: str) -> None:
        """Initializes profiler with a package."""
        self.profile = self.profile_package
        self._run_object, _, self._run_args = run_object.partition(' ')
        self._object_name = f'{self._run_object} (package)'
        self._replace_sysargs()

    def init_function(
            self,
            run_object: tuple[Callable[..., Any], Any, dict[str, Any]]
    ) -> None:
        """Initializes profiler with a function."""
        self.profile = self.profile_function
        self._run_object, self._run_args, self._run_kwargs = run_object
        filename = inspect.getsourcefile(self._run_object)
        func_name = getattr(
            self._run_object, '__name__', repr(self._run_object))
        self._object_name = f'{func_name} @ {filename} (function)'

    def _invoke_function(self) -> Any:
        """Invokes the profiled function, running coroutines via asyncio."""
        result = self._run_object(*self._run_args, **self._run_kwargs)
        if inspect.iscoroutine(result):
            return asyncio.run(result)
        return result

    def _replace_sysargs(self) -> None:
        """Replaces sys.argv with proper args to pass to script."""
        sys.argv[:] = [self._run_object]
        if self._run_args:
            sys.argv += shlex.split(self._run_args)

    @contextlib.contextmanager
    def _main_module_context(self) -> Generator[dict[str, Any], None, None]:
        """Installs a fresh __main__ module backed by self._globs."""
        main_mod = types.ModuleType('__main__')
        main_mod.__dict__.update(self._globs)
        prev_main = sys.modules.get('__main__')
        sys.modules['__main__'] = main_mod
        try:
            yield main_mod.__dict__
        finally:
            if prev_main is not None:
                sys.modules['__main__'] = prev_main
            else:
                sys.modules.pop('__main__', None)

    def profile_package(self) -> Any:
        """Profiles package specified by filesystem path.

        Runs object self._run_object as a package specified by filesystem path.
        Must be overridden.
        """
        raise NotImplementedError

    def profile_module(self) -> Any:
        """Profiles a module.

        Runs object self._run_object as a Python module.
        Must be overridden.
        """
        raise NotImplementedError

    def profile_function(self) -> Any:
        """Profiles a function.

        Runs object self._run_object as a Python function.
        Must be overridden.
        """
        raise NotImplementedError

    def run(self) -> Mapping[str, Any]:
        """Runs a profiler and returns collected stats."""
        return self.profile()
