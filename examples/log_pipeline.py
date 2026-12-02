"""Production access-log ingestion and latency timeseries pipeline.

Parses structured HTTP access logs, normalizes URLs and IPv4 /24 subnets,
computes 1m/5m/15m latency & error timeseries (quantiles, rolling baselines,
z-score anomalies, cross-service correlations), and exports CSV + gzip JSON.

To profile this with vprof run:
    vprof -c cmhp examples/log_pipeline.py
"""
import collections
import csv
import dataclasses
import datetime
import gzip
import io
import ipaddress
import json
import random
import re
import statistics
import urllib.parse

LOG_RE = re.compile(
    r'^(?P<ts>\S+)\s+service=(?P<svc>\S+)\s+method=(?P<method>\S+)\s+'
    r'path=(?P<path>\S+)\s+status=(?P<status>\d+)\s+'
    r'latency_ms=(?P<ms>[\d.]+)\s+ip=(?P<ip>\S+)$'
)
ID_RE = re.compile(r'/\d+(?=/|$)')
SECRET_PARAMS = frozenset({'token', 'api_key', 'secret'})
SERVICES = ('api-gateway', 'auth', 'checkout', 'search', 'inventory')
ROUTES = (
    '/api/v1/orders/{id}',
    '/api/v1/orders/{id}/items',
    '/api/v1/users/{id}/profile?token=tok_{id}&view=compact',
    '/api/v1/search?q=widget&page={id}&api_key=key_{id}',
    '/api/v1/inventory/{id}/stock',
)


@dataclasses.dataclass
class LogRecord:
    """Parsed HTTP access log entry."""
    minute: int
    service: str
    endpoint: str
    status: int
    latency_ms: float
    subnet: str
    severity: str


@dataclasses.dataclass
class WindowMetrics:
    """Aggregated latency and error metrics for a timeseries window."""
    bucket: int
    service: str
    count: int
    error_rate: float
    mean_ms: float
    p95_ms: float
    p99_ms: float


def simulate_request_outcome(
        minute: int, svc: str, idx: int, rng: random.Random
) -> tuple[float, int]:
    """Simulates latency (ms) and HTTP status, including incident spikes."""
    base = 18.0 + (idx % 7) * 4.5 + rng.gauss(0.0, 3.0)
    in_incident = (
        ((27 <= minute % 100 <= 31) or (61 <= minute % 100 <= 65))
        and svc in ('checkout', 'search')
    )
    if in_incident:
        ms = max(5.0, base * 6.5 + rng.uniform(40.0, 140.0))
        status = 503 if rng.random() < 0.28 else 200
        return ms, status
    ms = max(2.0, base)
    r = rng.random()
    status = 500 if r < 0.01 else (404 if r < 0.04 else 200)
    return ms, status


def format_log_event(
        t0: datetime.datetime, idx: int, rng: random.Random
) -> str:
    """Formats a single structured HTTP access log line."""
    ts = (t0 + datetime.timedelta(seconds=idx)).isoformat()
    svc = SERVICES[idx % len(SERVICES)]
    method = 'POST' if idx % 5 == 0 else 'GET'
    route = ROUTES[idx % len(ROUTES)].format(id=10_000 + (idx % 900))
    ms, status = simulate_request_outcome(idx // 60, svc, idx, rng)
    ip = f'10.24.{idx % 250}.{(idx * 7) % 254 + 1}'
    return (
        f'{ts} service={svc} method={method} path={route} '
        f'status={status} latency_ms={ms:.2f} ip={ip}'
    )


def generate_access_logs(num_lines: int = 15_000) -> list[str]:
    """Generates a deterministic stream of structured HTTP access logs."""
    rng = random.Random(42)
    t0 = datetime.datetime(2026, 11, 30, 8, 0, tzinfo=datetime.timezone.utc)
    return [format_log_event(t0, i, rng) for i in range(num_lines)]


def redact_query_params(raw_query: str) -> str:
    """Redacts sensitive query parameter values and re-encodes the query."""
    params = [
        (k, 'REDACTED' if k in SECRET_PARAMS else v)
        for k, v in urllib.parse.parse_qsl(raw_query)
    ]
    return urllib.parse.urlencode(params)


def normalize_endpoint(raw_path: str) -> str:
    """Redacts secret query parameters and collapses numeric path IDs."""
    parts = urllib.parse.urlsplit(raw_path)
    clean_path = ID_RE.sub('/:id', parts.path)
    if not parts.query:
        return clean_path
    return f'{clean_path}?{redact_query_params(parts.query)}'


def anonymize_ip(ip_addr: str) -> str:
    """Aggregates an IPv4 address to its /24 subnet."""
    return str(ipaddress.ip_network(f'{ip_addr}/24', strict=False))


def classify_severity(status: int, latency_ms: float) -> str:
    """Classifies a request into ok/warn/error based on status and latency."""
    if status >= 500:
        return 'error'
    if status >= 400 or latency_ms >= 150.0:
        return 'warn'
    return 'ok'


def parse_log_line(line: str) -> LogRecord | None:
    """Parses and normalizes a single access log line."""
    m = LOG_RE.match(line)
    if not m:
        return None
    ts = datetime.datetime.fromisoformat(m.group('ts'))
    status = int(m.group('status'))
    ms = float(m.group('ms'))
    return LogRecord(
        minute=int(ts.timestamp()) // 60,
        service=m.group('svc'),
        endpoint=normalize_endpoint(m.group('path')),
        status=status,
        latency_ms=ms,
        subnet=anonymize_ip(m.group('ip')),
        severity=classify_severity(status, ms),
    )


def ingest_logs(raw_lines: list[str]) -> list[LogRecord]:
    """Parses and normalizes a batch of raw access log lines."""
    return [rec for line in raw_lines if (rec := parse_log_line(line))]


def summarize_bucket(
        service: str, bucket: int, records: list[LogRecord]
) -> WindowMetrics:
    """Computes request count, error rate, and latency quantiles."""
    latencies = [r.latency_ms for r in records]
    if len(latencies) >= 2:
        pcts = statistics.quantiles(latencies, n=100, method='inclusive')
        mean_ms, p95, p99 = statistics.fmean(latencies), pcts[94], pcts[98]
    else:
        mean_ms = p95 = p99 = latencies[0] if latencies else 0.0
    errors = sum(1 for r in records if r.status >= 500)
    return WindowMetrics(
        bucket=bucket, service=service, count=len(records),
        error_rate=round(errors / len(records), 4),
        mean_ms=round(mean_ms, 2), p95_ms=round(p95, 2), p99_ms=round(p99, 2),
    )


def compute_rolling_baseline(
        series: list[WindowMetrics], window: int = 8, alpha: float = 0.25
) -> list[dict[str, float]]:
    """Computes sliding-window mean/stdev, EWMA, and z-scores over p95."""
    baselines: list[dict[str, float]] = []
    ewma = series[0].p95_ms if series else 0.0
    for idx, pt in enumerate(series):
        hist = [p.p95_ms for p in series[max(0, idx - window):idx]] or [
            pt.p95_ms
        ]
        mean = statistics.fmean(hist)
        stdev = max(statistics.pstdev(hist) if len(hist) > 1 else 1.0, 1.0)
        ewma = alpha * pt.p95_ms + (1.0 - alpha) * ewma
        baselines.append({
            'bucket': float(pt.bucket), 'rolling_mean_ms': round(mean, 2),
            'ewma_ms': round(ewma, 2),
            'z_score': round((pt.p95_ms - mean) / stdev, 2),
        })
    return baselines


def detect_anomalies(
        series: list[WindowMetrics], baselines: list[dict[str, float]]
) -> list[dict[str, object]]:
    """Flags windows breaching latency z-score or error-rate SLOs."""
    return [
        {
            'service': m.service, 'bucket': m.bucket, 'p95_ms': m.p95_ms,
            'z_score': b['z_score'], 'error_rate': m.error_rate,
        }
        for m, b in zip(series, baselines, strict=True)
        if b['z_score'] >= 3.0 or m.error_rate >= 0.05
    ]


def compute_service_correlations(
        minute_series: dict[str, list[WindowMetrics]],
) -> dict[str, float]:
    """Computes pairwise p95 latency correlation across services."""
    names = sorted(minute_series)
    corrs: dict[str, float] = {}
    for i, svc_a in enumerate(names):
        vals_a = [m.p95_ms for m in minute_series[svc_a]]
        for svc_b in names[i + 1:]:
            vals_b = [m.p95_ms for m in minute_series[svc_b]]
            n = min(len(vals_a), len(vals_b))
            if n >= 2:
                corrs[f'{svc_a}:{svc_b}'] = round(
                    statistics.correlation(vals_a[:n], vals_b[:n]), 3
                )
    return corrs


def group_records_by_bucket(
        records: list[LogRecord], resolution_min: int
) -> dict[str, dict[int, list[LogRecord]]]:
    """Groups log records by service and aligned time bucket."""
    buckets: dict[str, dict[int, list[LogRecord]]] = (
        collections.defaultdict(lambda: collections.defaultdict(list))
    )
    for rec in records:
        bkt = (rec.minute // resolution_min) * resolution_min
        buckets[rec.service][bkt].append(rec)
    return buckets


def build_resolution_rollup(
        records: list[LogRecord], resolution_min: int
) -> tuple[dict[str, list[WindowMetrics]], list[dict[str, object]]]:
    """Computes per-service bucket metrics, baselines, and SLO anomalies."""
    buckets = group_records_by_bucket(records, resolution_min)
    res_series: dict[str, list[WindowMetrics]] = {}
    anomalies: list[dict[str, object]] = []
    for svc, svc_buckets in sorted(buckets.items()):
        series = [
            summarize_bucket(svc, bkt, recs)
            for bkt, recs in sorted(svc_buckets.items())
        ]
        baselines = compute_rolling_baseline(series)
        res_series[svc] = series
        if resolution_min == 1:
            anomalies.extend(detect_anomalies(series, baselines))
    return res_series, anomalies


def analyze_timeseries(
        records: list[LogRecord],
) -> tuple[
        dict[str, dict[str, list[WindowMetrics]]],
        list[dict[str, object]],
        dict[str, float],
]:
    """Builds 1m/5m/15m rollups, SLO anomalies, and service correlations."""
    rollups: dict[str, dict[str, list[WindowMetrics]]] = {}
    anomalies: list[dict[str, object]] = []
    for res in (1, 5, 15):
        res_series, res_anomalies = build_resolution_rollup(records, res)
        rollups[f'{res}m'] = res_series
        anomalies.extend(res_anomalies)
    return rollups, anomalies, compute_service_correlations(rollups['1m'])


def write_csv_export(records: list[LogRecord]) -> str:
    """Serializes parsed log records to a CSV string."""
    buf = io.StringIO()
    fields = ['minute', 'service', 'endpoint', 'status', 'latency_ms', 'subnet']
    writer = csv.DictWriter(buf, fieldnames=fields, extrasaction='ignore')
    writer.writeheader()
    for rec in records:
        writer.writerow(dataclasses.asdict(rec))
    return buf.getvalue()


def serialize_incident_report(
        total_records: int,
        rollups: dict[str, dict[str, list[WindowMetrics]]],
        anomalies: list[dict[str, object]],
        correlations: dict[str, float],
) -> bytes:
    """Serializes rollups, anomalies, and correlations into gzipped JSON."""
    report: dict[str, object] = {
        'total_records': total_records,
        'rollups': {
            res: {
                svc: [dataclasses.asdict(m) for m in pts]
                for svc, pts in svc_map.items()
            }
            for res, svc_map in rollups.items()
        },
        'anomalies': anomalies,
        'correlations': correlations,
    }
    payload = json.dumps(report, indent=2).encode('utf-8')
    return gzip.compress(payload)


def export_report(
        records: list[LogRecord],
        rollups: dict[str, dict[str, list[WindowMetrics]]],
        anomalies: list[dict[str, object]],
        correlations: dict[str, float],
) -> tuple[bytes, str]:
    """Builds CSV export and gzip-compressed JSON incident report."""
    csv_text = write_csv_export(records)
    archive = serialize_incident_report(
        len(records), rollups, anomalies, correlations
    )
    return archive, csv_text


def run_log_pipeline() -> tuple[
        list[LogRecord], list[dict[str, object]], bytes
]:
    """Executes the end-to-end log ingestion and timeseries pipeline."""
    raw_lines = generate_access_logs()
    records = ingest_logs(raw_lines)
    rollups, anomalies, correlations = analyze_timeseries(records)
    archive, _ = export_report(records, rollups, anomalies, correlations)
    return records, anomalies, archive


PIPELINE_RESULT = run_log_pipeline()
