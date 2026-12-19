"""TypedDict contracts for profiler JSON payloads."""
from __future__ import annotations

import enum
from collections.abc import Sequence
from typing import Any
from typing import Literal
from typing import TypedDict


class CodeOrigin(enum.StrEnum):
    """Origin category for a profiled function or module."""

    USER = 'user'
    THIRD_PARTY = 'third_party'
    STDLIB = 'stdlib'
    BUILTIN = 'builtin'


class FlameGraphNode(TypedDict):
    """Recursive call tree node produced by FlameGraphProfiler."""

    stack: tuple[str, str, int]
    children: list[FlameGraphNode]
    sampleCount: int
    samplePercentage: float
    colorHash: int
    category: CodeOrigin


class _FlameGraphStatsBase(TypedDict):
    objectName: str
    sampleInterval: float
    runTime: float
    callStats: FlameGraphNode | dict[str, Any]
    categoryPercentages: dict[str, float]
    totalSamples: int
    timestamp: int


class FlameGraphStats(_FlameGraphStatsBase, total=False):
    """JSON payload produced by FlameGraphProfiler ('c')."""

    result: Any


SourceLineEntry = (
    list[Any] | tuple[Literal['line'], int, str] | tuple[Literal['skip'], int]
)


class ModuleHeatmap(TypedDict):
    """Per-file heatmap entry inside CodeHeatmapStats."""

    name: str
    heatmap: dict[int, float]
    executionCount: dict[int, int]
    srcCode: Sequence[SourceLineEntry]
    runTime: float


class _CodeHeatmapStatsBase(TypedDict):
    objectName: str
    runTime: float
    heatmaps: list[ModuleHeatmap]


class CodeHeatmapStats(_CodeHeatmapStatsBase, total=False):
    """JSON payload produced by CodeHeatmapProfiler ('h')."""

    result: Any
    timestamp: int


MemoryEvent = tuple[int, int, float, str, str]
ObjectCountEntry = tuple[str, int]


class _MemoryStatsBase(TypedDict):
    objectName: str
    codeEvents: list[MemoryEvent]
    totalEvents: int
    objectsCount: list[ObjectCountEntry]
    timestamp: int


class MemoryStats(_MemoryStatsBase, total=False):
    """JSON payload produced by MemoryProfiler ('m')."""

    result: Any


ProfilerCallRecord = tuple[
    str, int, str, float, float, int, int, float, str, int, bool, CodeOrigin
]


class _ProfilerStatsBase(TypedDict):
    objectName: str
    callStats: list[ProfilerCallRecord]
    categoryPercentages: dict[str, float]
    totalTime: float
    primitiveCalls: int
    totalCalls: int
    timestamp: int


class ProfilerStats(_ProfilerStatsBase, total=False):
    """JSON payload produced by Profiler ('p')."""

    result: Any


class VprofProfilePayload(TypedDict, total=False):
    """Top-level JSON payload served on /profile and saved by -o."""

    version: str
    c: FlameGraphStats
    h: CodeHeatmapStats
    m: MemoryStats
    p: ProfilerStats
