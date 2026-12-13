"""Code heatmap module."""
import inspect
import os
import runpy
import sys
import time
from collections import defaultdict
from types import CodeType
from types import FrameType
from typing import Any
from typing import Self

from vprof import base_profiler
from vprof import stats_types

_PathTables = tuple[dict[int, float], dict[int, int]]


def check_standard_dir(module_path: str) -> bool:
    """Checks whether path belongs to standard library or installed modules."""
    return base_profiler.classify_code_origin(module_path) in (
        stats_types.CodeOrigin.STDLIB,
        stats_types.CodeOrigin.THIRD_PARTY,
    )


class _CodeHeatmapCalculator:
    """Calculates Python code heatmap.

    Class that contains all logic related to calculating code heatmap
    for a Python program.
    """

    def __init__(self) -> None:
        self.original_trace_function = sys.gettrace()
        self._cur_tables: _PathTables | None = None
        self._cur_lineno: int = 0
        self._prev_timestamp: float = 0.0
        self._caller_stack: list[tuple[_PathTables | None, int]] = []
        self._ignored_internal_paths = {
            os.path.abspath(__file__),
            os.path.abspath(base_profiler.__file__),
        }
        self._path_tables: dict[str, _PathTables | None] = {}
        self._tool_id: int | None = None
        self._disable: Any = None
        self._execution_count: dict[str, dict[int, int]] = {}
        self._heatmap: dict[str, dict[int, float]] = {}

    def _resolve_path(self, filename: str) -> _PathTables | None:
        """Returns (heatmap, execution_count) tables for user files, or None."""
        abspath = os.path.abspath(filename)
        if (check_standard_dir(filename) or
                abspath in self._ignored_internal_paths):
            self._path_tables[filename] = None
            return None
        file_heatmap = self._heatmap.get(abspath)
        if file_heatmap is None:
            file_heatmap = defaultdict(float)
            file_counts: dict[int, int] = defaultdict(int)
            self._heatmap[abspath] = file_heatmap
            self._execution_count[abspath] = file_counts
        else:
            file_counts = self._execution_count[abspath]
        tables = (file_heatmap, file_counts)
        self._path_tables[filename] = tables
        return tables

    def _get_tables(self, filename: str) -> _PathTables | None:
        tables = self._path_tables.get(filename)
        if tables is None and filename not in self._path_tables:
            return self._resolve_path(filename)
        return tables

    def _credit_current(self, now: float) -> None:
        if self._cur_tables is not None and self._cur_lineno:
            self._cur_tables[0][self._cur_lineno] += now - self._prev_timestamp

    def _enter_frame(self, tables: _PathTables) -> None:
        now = time.perf_counter()
        self._credit_current(now)
        self._caller_stack.append((self._cur_tables, self._cur_lineno))
        self._cur_tables = tables
        self._cur_lineno = 0
        self._prev_timestamp = now

    def _enter_line(self, tables: _PathTables, line_number: int) -> None:
        now = time.perf_counter()
        self._credit_current(now)
        self._cur_tables = tables
        self._cur_lineno = line_number
        tables[1][line_number] += 1
        self._prev_timestamp = now

    def _exit_frame(self) -> None:
        now = time.perf_counter()
        self._credit_current(now)
        if self._caller_stack:
            self._cur_tables, self._cur_lineno = self._caller_stack.pop()
        else:
            self._cur_tables, self._cur_lineno = None, 0
        self._prev_timestamp = now

    def __enter__(self) -> Self:
        """Enables heatmap calculator."""
        if sys.version_info >= (3, 12):
            tool_id = sys.monitoring.PROFILER_ID
            events = sys.monitoring.events
            sys.monitoring.use_tool_id(tool_id, 'vprof_heatmap')
            sys.monitoring.register_callback(
                tool_id, events.PY_START, self._monitor_enter)
            sys.monitoring.register_callback(
                tool_id, events.PY_RESUME, self._monitor_enter)
            sys.monitoring.register_callback(
                tool_id, events.LINE, self._monitor_line)
            sys.monitoring.register_callback(
                tool_id, events.PY_RETURN, self._monitor_exit)
            sys.monitoring.register_callback(
                tool_id, events.PY_YIELD, self._monitor_exit)
            sys.monitoring.register_callback(
                tool_id, events.PY_UNWIND, self._monitor_unwind)
            sys.monitoring.set_events(
                tool_id,
                events.PY_START | events.PY_RESUME | events.LINE |
                events.PY_RETURN | events.PY_YIELD | events.PY_UNWIND,
            )
            self._disable = sys.monitoring.DISABLE
            self._tool_id = tool_id
        else:
            # Fallback to sys.settrace is required for Python 3.11.
            sys.settrace(self.record_line)
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tbf: Any) -> None:
        """Disables heatmap calculator."""
        if sys.version_info >= (3, 12) and self._tool_id is not None:
            events = sys.monitoring.events
            sys.monitoring.set_events(self._tool_id, 0)
            for event_type in (
                events.PY_START, events.PY_RESUME, events.LINE,
                events.PY_RETURN, events.PY_YIELD, events.PY_UNWIND,
            ):
                sys.monitoring.register_callback(
                    self._tool_id, event_type, None)
            sys.monitoring.free_tool_id(self._tool_id)
            self._tool_id = None
        else:
            sys.settrace(self.original_trace_function)
        self._credit_current(time.perf_counter())
        self._cur_tables = None
        self._cur_lineno = 0
        self._caller_stack.clear()

    def _monitor_enter(self, code: CodeType, _offset: int) -> Any:
        """Tracks frame entry via sys.monitoring (Python 3.12+)."""
        tables = self._get_tables(code.co_filename)
        if tables is None:
            return self._disable
        self._enter_frame(tables)
        return None

    def _monitor_line(self, code: CodeType, line_number: int) -> Any:
        """Records line execution time via sys.monitoring (Python 3.12+)."""
        tables = self._get_tables(code.co_filename)
        if tables is None:
            return self._disable
        self._enter_line(tables, line_number)
        return None

    def _monitor_exit(
            self, code: CodeType, _offset: int, _value: Any
    ) -> Any:
        """Restores caller line on return/yield (Python 3.12+)."""
        tables = self._get_tables(code.co_filename)
        if tables is None:
            return self._disable
        self._exit_frame()
        return None

    def _monitor_unwind(
            self, code: CodeType, _offset: int, _exception: Any
    ) -> None:
        """Restores caller line on exception unwind (Python 3.12+)."""
        if self._get_tables(code.co_filename) is not None:
            self._exit_frame()

    def record_line(self, frame: FrameType, event: str, _arg: Any) -> Any:
        """Records line execution time."""
        tables = self._get_tables(frame.f_code.co_filename)
        if tables is None:
            return None
        if event == 'call':
            self._enter_frame(tables)
        elif event == 'line':
            self._enter_line(tables, frame.f_lineno)
        elif event == 'return':
            self._exit_frame()
        return self.record_line

    @property
    def heatmap(self) -> dict[str, dict[int, float]]:
        """Returns heatmap with absolute path names."""
        return self._heatmap

    @property
    def execution_count(self) -> dict[str, dict[int, int]]:
        """Returns execution count map with absolute path names."""
        return self._execution_count


class CodeHeatmapProfiler(base_profiler.BaseProfiler):
    """Code heatmap wrapper."""

    SKIP_LINES = 10
    MIN_SKIP_SIZE = 100

    def _calc_skips(
            self, heatmap: dict[int, float], num_lines: int
    ) -> list[tuple[int, int]]:
        """Calculates skip map for large sources.
        Skip map is a list of tuples where first element of tuple is a line
        number and second is a length of the skip region:
            [(1, 10), (15, 10)] means skipping 10 lines after line 1 and
            10 lines after line 15.
        """
        if num_lines < self.MIN_SKIP_SIZE:
            return []
        skips, prev_line = [], 0
        for line in sorted(heatmap):
            curr_skip = line - prev_line - 1
            if curr_skip > self.SKIP_LINES:
                skips.append((prev_line, curr_skip))
            prev_line = line
        if num_lines - prev_line > self.SKIP_LINES:
            skips.append((prev_line, num_lines - prev_line))
        return skips

    @staticmethod
    def _skip_lines(
            src_code: list[str], skip_map: list[tuple[int, int]]
    ) -> list[list[Any]]:
        """Skips lines in src_code specified by a skip map."""
        if not skip_map:
            return [
                ['line', j + 1, src_line]
                for j, src_line in enumerate(src_code)
            ]
        code_with_skips: list[list[Any]] = []
        i = 0
        for line, length in skip_map:
            code_with_skips.extend(
                ['line', i + j + 1, src_line]
                for j, src_line in enumerate(src_code[i:line]))
            if (code_with_skips
                    and code_with_skips[-1][0] == 'skip'):  # Merge skips.
                code_with_skips[-1][1] += length
            else:
                code_with_skips.append(['skip', length])
            i = line + length
        code_with_skips.extend(
            ['line', i + j + 1, src_line]
            for j, src_line in enumerate(src_code[i:]))
        return code_with_skips

    def _profile_package(self) -> stats_types.CodeHeatmapStats:
        """Calculates heatmap for a package."""
        with _CodeHeatmapCalculator() as prof:
            try:
                runpy.run_path(self._run_object, run_name='__main__')
            except SystemExit:
                pass

        heatmaps = []
        for filename, heatmap in prof.heatmap.items():
            if os.path.isfile(filename):
                heatmaps.append(
                    self._format_heatmap(
                        filename, heatmap, prof.execution_count[filename]))

        run_time = sum(heatmap['runTime'] for heatmap in heatmaps)
        return {
            'objectName': self._object_name,
            'runTime': run_time,
            'heatmaps': heatmaps,
            'timestamp': int(time.time()),
        }

    def profile_package(self) -> stats_types.CodeHeatmapStats:
        """Runs package profiler in a separate process."""
        return base_profiler.run_in_separate_process(self._profile_package)

    def _format_heatmap(
            self,
            filename: str,
            heatmap: dict[int, float],
            execution_count: dict[int, int]
    ) -> stats_types.ModuleHeatmap:
        """Formats heatmap for UI."""
        with open(filename, encoding='utf-8') as src_file:
            file_source = src_file.read().split('\n')
            skip_map = self._calc_skips(heatmap, len(file_source))
        run_time = sum(time for time in heatmap.values())
        return {
            'name': filename,
            'heatmap': heatmap,
            'executionCount': execution_count,
            'srcCode': self._skip_lines(file_source, skip_map),
            'runTime': run_time
        }

    def _profile_module(self) -> stats_types.CodeHeatmapStats:
        """Calculates heatmap for a module."""
        with open(self._run_object, encoding='utf-8') as srcfile:
            src_code = srcfile.read()
            code = compile(src_code, self._run_object, 'exec')
        try:
            with (
                self._main_module_context() as globs,
                _CodeHeatmapCalculator() as prof,
            ):
                exec(code, globs, None)
        except SystemExit:
            pass

        heatmaps = []
        for filename, heatmap in prof.heatmap.items():
            if os.path.isfile(filename):
                heatmaps.append(
                    self._format_heatmap(
                        filename, heatmap, prof.execution_count[filename]))

        run_time = sum(heatmap['runTime'] for heatmap in heatmaps)
        return {
            'objectName': self._object_name,
            'runTime': run_time,
            'heatmaps': heatmaps,
            'timestamp': int(time.time()),
        }

    def profile_module(self) -> stats_types.CodeHeatmapStats:
        """Runs module profiler in a separate process."""
        return base_profiler.run_in_separate_process(self._profile_module)

    def profile_function(self) -> stats_types.CodeHeatmapStats:
        """Calculates heatmap for a function."""
        with _CodeHeatmapCalculator() as prof:
            result = self._invoke_function()
        code_lines, start_line = inspect.getsourcelines(self._run_object)

        source_lines: list[stats_types.SourceLineEntry] = []
        for line in code_lines:
            source_lines.append(('line', start_line, line))
            start_line += 1

        src_file = inspect.getsourcefile(self._run_object) or ''
        filename = os.path.abspath(src_file)
        heatmap = prof.heatmap.get(filename, {})
        run_time = sum(time for time in heatmap.values())
        return {
            'objectName': self._object_name,
            'runTime': run_time,
            'result': result,
            'timestamp': int(time.time()),
            'heatmaps': [{
                'name': self._object_name,
                'heatmap': heatmap,
                'executionCount': prof.execution_count.get(filename, {}),
                'srcCode': source_lines,
                'runTime': run_time
            }]
        }
