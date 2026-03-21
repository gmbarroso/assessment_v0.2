from __future__ import annotations

from typing import Any


class PipelineMetrics:
    def __init__(self) -> None:
        self._counters: dict[str, int] = {
            "runs_total": 0,
            "runs_success": 0,
            "runs_unanswerable": 0,
            "runs_invalid_sql": 0,
            "runs_error": 0,
        }
        self._timings: dict[str, list[float]] = {
            "sql_generation_ms": [],
            "sql_validation_ms": [],
            "sql_execution_ms": [],
            "answer_generation_ms": [],
            "total_ms": [],
        }

    def record(self, status: str, timings: dict[str, float]) -> None:
        self._counters["runs_total"] += 1
        counter_key = f"runs_{status}"
        if counter_key in self._counters:
            self._counters[counter_key] += 1
        for key, value in timings.items():
            if key in self._timings:
                self._timings[key].append(float(value))

    def snapshot(self) -> dict[str, Any]:
        averages = {
            key: (sum(values) / len(values) if values else 0.0)
            for key, values in self._timings.items()
        }
        return {
            "counters": dict(self._counters),
            "avg_timings_ms": averages,
        }
