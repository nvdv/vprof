"""Memory profiler module."""
from __future__ import annotations

import gc
import inspect
import operator
import os
import runpy
import sys
import time
from collections import Counter
from collections import deque
from collections.abc import Iterable
from types import CodeType
from types import FrameType
from typing import Any

import psutil

import vprof
from vprof import base_profiler
from vprof import stats_types

_BYTES_IN_MB = 1024 * 1024


def _remove_duplicates(objects: Iterable[Any]) -> list[Any]:
    """Removes duplicate objects from collection.

    http://www.peterbe.com/plog/uniqifiers-benchmark.
    """
    seen, uniq = set(), []
    for obj in objects:
        obj_id = id(obj)
        if obj_id in seen:
            continue
        seen.add(obj_id)
        uniq.append(obj)
    return uniq


def _get_in_memory_objects() -> list[Any]:
    """Returns all objects in memory."""
    gc.collect()
    return gc.get_objects()


def _process_in_memory_objects(objects: Iterable[Any]) -> list[Any]:
    """Processes objects tracked by GC.

    Processing is done in separate function to avoid generating overhead.
    """
    return _remove_duplicates(obj for obj in objects
                              if not inspect.isframe(obj))


def _get_object_count_by_type(objects: Iterable[Any]) -> Counter[type]:
    """Counts Python objects by type."""
    return Counter(map(type, objects))


def _get_obj_count_difference(
        objs1: Iterable[Any], objs2: Iterable[Any]
) -> Counter[type]:
    """Returns count difference in two collections of Python objects."""
    clean_obj_list1 = _process_in_memory_objects(objs1)
    clean_obj_list2 = _process_in_memory_objects(objs2)
    obj_count_1 = _get_object_count_by_type(clean_obj_list1)
    obj_count_2 = _get_object_count_by_type(clean_obj_list2)
    return obj_count_1 - obj_count_2


def _format_obj_count(objects: Counter[type]) -> list[tuple[str, int]]:
    """Formats object count."""
    result = []
    for obj_type, obj_count in objects.items():
        if obj_count != 0:
            module = obj_type.__module__
            name = (
                obj_type.__qualname__
                if module == 'builtins'
                else f'{module}.{obj_type.__qualname__}'
            )
            result.append((name, obj_count))
    return sorted(result, key=operator.itemgetter(1), reverse=True)


class _CodeEventsTracker:
    """Tracks specified events during code execution.

    Contains all logic related to measuring memory usage.
    """

    def __init__(self, target_modules: set[str]) -> None:
        self._events_list: deque[tuple[int, int, str, str]] = deque()
        self._original_trace_function = sys.gettrace()
        self._process = psutil.Process(os.getpid())
        self._resulting_events: list[list[Any]] = []
        self.mem_overhead: int = 0
        self.target_modules = target_modules
        self._tool_id: int | None = None
        self._disable: Any = None

    def __enter__(self) -> _CodeEventsTracker:
        """Enables events tracker."""
        if sys.version_info >= (3, 12):
            tool_id = sys.monitoring.PROFILER_ID
            sys.monitoring.use_tool_id(tool_id, 'vprof_memory')
            sys.monitoring.register_callback(
                tool_id, sys.monitoring.events.LINE, self._monitor_line)
            sys.monitoring.set_events(tool_id, sys.monitoring.events.LINE)
            self._disable = sys.monitoring.DISABLE
            self._tool_id = tool_id
        else:
            # Fallback to sys.settrace is required for Python 3.10-3.11.
            sys.settrace(self._trace_memory_usage)
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tbf: Any) -> None:
        """Disables events tracker."""
        if sys.version_info >= (3, 12) and self._tool_id is not None:
            sys.monitoring.set_events(self._tool_id, 0)
            sys.monitoring.register_callback(
                self._tool_id, sys.monitoring.events.LINE, None)
            sys.monitoring.free_tool_id(self._tool_id)
            self._tool_id = None
        else:
            sys.settrace(self._original_trace_function)

    def _monitor_line(self, code: CodeType, line_number: int) -> Any:
        """Records RSS on each target line via sys.monitoring (3.12+)."""
        if code.co_filename not in self.target_modules:
            return self._disable
        self._events_list.append(
            (line_number, self._process.memory_info().rss,
             base_profiler.get_code_name(code), code.co_filename))
        return None

    def _trace_memory_usage(
            self, frame: FrameType, event: str, _arg: Any
    ) -> Any:
        """Checks memory usage when 'line' event occurs."""
        code = frame.f_code
        if code.co_filename not in self.target_modules:
            return None
        if event == 'line':
            self._events_list.append(
                (frame.f_lineno, self._process.memory_info().rss,
                 base_profiler.get_code_name(code), code.co_filename))
        return self._trace_memory_usage

    @property
    def code_events(self) -> list[list[Any]]:
        """Returns processed memory usage."""
        if self._resulting_events:
            return self._resulting_events
        for lineno, mem, func, fname in self._events_list:
            mem_in_mb = float(mem - self.mem_overhead) / _BYTES_IN_MB
            if (self._resulting_events and
                    self._resulting_events[-1][1] == lineno and
                    self._resulting_events[-1][3] == func and
                    self._resulting_events[-1][4] == fname):
                self._resulting_events[-1][2] = max(
                    self._resulting_events[-1][2], mem_in_mb)
            else:
                self._resulting_events.append(
                    [len(self._resulting_events) + 1, lineno, mem_in_mb,
                     func, fname])
        return self._resulting_events

    @property
    def obj_overhead(self) -> Counter[type]:
        """Returns all objects that are considered as profiler overhead.
        Objects are hardcoded for convenience.
        """
        overhead = [
            self,
            self._resulting_events,
            self._events_list,
            self._process
        ]
        overhead_count = _get_object_count_by_type(overhead)
        # One for reference to __dict__ and one for reference to
        # the current module.
        overhead_count[dict] += 2
        return overhead_count

    def compute_mem_overhead(self) -> None:
        """Computes memory overhead."""
        self.mem_overhead = (
            self._process.memory_info().rss - vprof.INITIAL_RSS_SIZE)


class MemoryProfiler(base_profiler.BaseProfiler):
    """Memory profiler wrapper.

    Runs memory profiler and processes collected stats.
    """

    def profile_package(self) -> tuple[_CodeEventsTracker, None]:
        """Returns memory stats for a package."""
        target_modules = base_profiler.get_pkg_module_names(self._run_object)
        try:
            with _CodeEventsTracker(target_modules) as prof:
                prof.compute_mem_overhead()
                runpy.run_path(self._run_object, run_name='__main__')
        except SystemExit:
            pass
        return prof, None

    def profile_module(self) -> tuple[_CodeEventsTracker, None]:
        """Returns memory stats for a module."""
        target_modules = {self._run_object}
        try:
            with (
                open(self._run_object, 'rb') as srcfile,
                self._main_module_context() as globs,
                _CodeEventsTracker(target_modules) as prof,
            ):
                code = compile(srcfile.read(), self._run_object, 'exec')
                prof.compute_mem_overhead()
                exec(code, globs, None)
        except SystemExit:
            pass
        return prof, None

    def profile_function(self) -> tuple[_CodeEventsTracker, Any]:
        """Returns memory stats for a function."""
        target_modules = {self._run_object.__code__.co_filename}
        with _CodeEventsTracker(target_modules) as prof:
            prof.compute_mem_overhead()
            result = self._invoke_function()
        return prof, result

    def run(self) -> stats_types.MemoryStats:
        """Collects memory stats for a specified Python program."""
        existing_objects = _get_in_memory_objects()
        prof, result = self.profile()
        new_objects = _get_in_memory_objects()

        new_obj_count = _get_obj_count_difference(new_objects, existing_objects)
        result_obj_count = new_obj_count - prof.obj_overhead

        # existing_objects list is also profiler overhead
        result_obj_count[list] -= 1
        pretty_obj_count = _format_obj_count(result_obj_count)
        return {
            'objectName': self._object_name,
            'codeEvents': prof.code_events,
            'totalEvents': len(prof.code_events),
            'objectsCount': pretty_obj_count,
            'result': result,
            'timestamp': int(time.time())
        }
