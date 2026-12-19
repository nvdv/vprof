"""Profiler wrapper module."""
import asyncio
import cProfile
import inspect
import operator
import pstats
import runpy
import time
from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from vprof import base_profiler
from vprof import stats_types

_BUILTIN_EXEC_FUNC = '<built-in method builtins.exec>'
_CPROFILE_DISABLE_FUNC = "<method 'disable' of '_lsprof.Profiler' objects>"


class Profiler(base_profiler.BaseProfiler):
    """Python profiler wrapper.

    Runs cProfile on specified program and returns collected stats.
    """

    @staticmethod
    def _transform_stats(
            prof: Any) -> list[stats_types.ProfilerCallRecord]:
        """Processes collected stats for UI."""
        records = []
        for info, params in prof.stats.items():
            filename, lineno, funcname = info
            cum_calls, num_calls, time_per_call, cum_time, callers = params
            if filename == '~' and lineno == 0:
                if funcname == _CPROFILE_DISABLE_FUNC:
                    continue
                if funcname == _BUILTIN_EXEC_FUNC:
                    if not callers:
                        continue
                    caller_nc = sum(c[0] for c in callers.values())
                    if num_calls > caller_nc:
                        num_calls = caller_nc
                        cum_calls = sum(c[1] for c in callers.values())
                        time_per_call = sum(c[2] for c in callers.values())
                        cum_time = sum(c[3] for c in callers.values())
            if prof.total_tt == 0:
                percentage = 0.0
            else:
                percentage = round(100 * (cum_time / prof.total_tt), 4)
            cum_time = round(cum_time, 4)
            func_name = f'{funcname} @ {filename}'
            color_hash = base_profiler.hash_name(func_name)
            category = base_profiler.classify_code_origin(filename)
            is_stdlib = category in (
                stats_types.CodeOrigin.STDLIB,
                stats_types.CodeOrigin.BUILTIN,
            )
            records.append(
                (filename, lineno, funcname, cum_time, percentage, num_calls,
                 cum_calls, time_per_call, filename, color_hash, is_stdlib,
                 category))
        return sorted(records, key=operator.itemgetter(4), reverse=True)

    @staticmethod
    def _compute_category_percentages(
            records: Sequence[stats_types.ProfilerCallRecord]
    ) -> dict[str, float]:
        """Computes exclusive time percentage per code-origin category."""
        totals: dict[stats_types.CodeOrigin, float] = defaultdict(float)
        for rec in records:
            totals[rec[11]] += rec[7]
        return base_profiler.compute_category_percentages(totals)

    def _profile_package(self) -> stats_types.ProfilerStats:
        """Runs cProfile on a package."""
        prof = cProfile.Profile()
        prof.enable()
        try:
            runpy.run_path(self._run_object, run_name='__main__')
        except SystemExit:
            pass
        prof.disable()
        prof_stats: Any = pstats.Stats(prof)
        call_stats = self._transform_stats(prof_stats)
        return {
            'objectName': self._object_name,
            'callStats': call_stats,
            'categoryPercentages': self._compute_category_percentages(
                call_stats),
            'totalTime': prof_stats.total_tt,
            'primitiveCalls': prof_stats.prim_calls,
            'totalCalls': prof_stats.total_calls,
            'timestamp': int(time.time())
        }

    def profile_package(self) -> stats_types.ProfilerStats:
        """Runs package profiler in a separate process."""
        return base_profiler.run_in_separate_process(self._profile_package)

    def _profile_module(self) -> stats_types.ProfilerStats:
        """Runs cProfile on a module."""
        prof = cProfile.Profile()
        try:
            with open(self._run_object, 'rb') as srcfile:
                code: Any = compile(srcfile.read(), self._run_object, 'exec')
            with self._main_module_context() as globs:
                prof.runctx(code, globs, globs)
        except SystemExit:
            pass
        prof_stats: Any = pstats.Stats(prof)
        call_stats = self._transform_stats(prof_stats)
        return {
            'objectName': self._object_name,
            'callStats': call_stats,
            'categoryPercentages': self._compute_category_percentages(
                call_stats),
            'totalTime': prof_stats.total_tt,
            'primitiveCalls': prof_stats.prim_calls,
            'totalCalls': prof_stats.total_calls,
            'timestamp': int(time.time())
        }

    def profile_module(self) -> stats_types.ProfilerStats:
        """Runs module profiler in a separate process."""
        return base_profiler.run_in_separate_process(self._profile_module)

    def profile_function(self) -> stats_types.ProfilerStats:
        """Runs cProfile on a function."""
        prof = cProfile.Profile()
        prof.enable()
        result = self._run_object(*self._run_args, **self._run_kwargs)
        if inspect.iscoroutine(result):
            result = asyncio.run(result)
        prof.disable()
        prof_stats: Any = pstats.Stats(prof)
        call_stats = self._transform_stats(prof_stats)
        return {
            'objectName': self._object_name,
            'callStats': call_stats,
            'categoryPercentages': self._compute_category_percentages(
                call_stats),
            'totalTime': prof_stats.total_tt,
            'primitiveCalls': prof_stats.prim_calls,
            'totalCalls': prof_stats.total_calls,
            'result': result,
            'timestamp': int(time.time())
        }
