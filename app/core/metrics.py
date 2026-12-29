"""Minimal Prometheus text-format metrics registry (zero extra dependencies)."""

from __future__ import annotations

import threading
from collections import defaultdict


class MetricsRegistry:
    """Collects HTTP request counters, latency aggregates, and cache hits/misses."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._http_requests: dict[tuple[str, str, int], int] = defaultdict(int)
        self._http_latency_sum_ms: float = 0.0
        self._http_latency_count: int = 0
        self._cache_hits: int = 0
        self._cache_misses: int = 0

    def record_request(self, method: str, path: str, status_code: int, latency_ms: float) -> None:
        with self._lock:
            self._http_requests[(method, path, status_code)] += 1
            self._http_latency_sum_ms += latency_ms
            self._http_latency_count += 1

    def record_cache(self, *, hit: bool) -> None:
        with self._lock:
            if hit:
                self._cache_hits += 1
            else:
                self._cache_misses += 1

    def render_prometheus(self, *, outbox_pending: int = 0) -> str:
        lines = [
            "# HELP courierflow_http_requests_total Total HTTP requests handled.",
            "# TYPE courierflow_http_requests_total counter",
        ]
        with self._lock:
            for (method, path, status_code), count in sorted(self._http_requests.items()):
                lines.append(
                    f'courierflow_http_requests_total{{method="{method}",'
                    f'path="{path}",status="{status_code}"}} {count}'
                )
            lines.extend(
                [
                    "# HELP courierflow_http_request_duration_ms_sum Total request duration (ms).",
                    "# TYPE courierflow_http_request_duration_ms_sum counter",
                    f"courierflow_http_request_duration_ms_sum {self._http_latency_sum_ms:.2f}",
                    "# HELP courierflow_http_request_duration_ms_count Total timed requests.",
                    "# TYPE courierflow_http_request_duration_ms_count counter",
                    f"courierflow_http_request_duration_ms_count {self._http_latency_count}",
                    "# HELP courierflow_tracking_cache_events_total Tracking cache hits/misses.",
                    "# TYPE courierflow_tracking_cache_events_total counter",
                    f'courierflow_tracking_cache_events_total{{result="hit"}} {self._cache_hits}',
                    (
                        'courierflow_tracking_cache_events_total{result="miss"} '
                        f"{self._cache_misses}"
                    ),
                    "# HELP courierflow_outbox_pending_events Unpublished outbox rows.",
                    "# TYPE courierflow_outbox_pending_events gauge",
                    f"courierflow_outbox_pending_events {outbox_pending}",
                ]
            )
        return "\n".join(lines) + "\n"

    def reset(self) -> None:
        with self._lock:
            self._http_requests.clear()
            self._http_latency_sum_ms = 0.0
            self._http_latency_count = 0
            self._cache_hits = 0
            self._cache_misses = 0


_metrics = MetricsRegistry()


def get_metrics() -> MetricsRegistry:
    return _metrics
