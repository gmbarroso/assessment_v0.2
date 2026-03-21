from __future__ import annotations

import logging
import sqlite3
import time
import re
import uuid
from pathlib import Path
from typing import Any

from src.llm_client import OpenRouterLLMClient, build_default_llm_client
from src.types import (
    AnswerGenerationOutput,
    SQLValidationOutput,
    SQLExecutionOutput,
    SQLGenerationOutput,
    PipelineOutput,
)


BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = BASE_DIR / "data" / "gaming_mental_health.sqlite"


class SQLValidationError(Exception):
    pass


LOGGER = logging.getLogger("analytics_pipeline")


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


class SQLValidator:
    _ALLOWED_TABLE = "gaming_mental_health"
    _FORBIDDEN_KEYWORDS = (
        "insert",
        "update",
        "delete",
        "drop",
        "alter",
        "create",
        "replace",
        "truncate",
        "attach",
        "detach",
        "pragma",
        "vacuum",
        "begin",
        "commit",
        "rollback",
        "savepoint",
        "release",
    )

    @classmethod
    def validate(cls, sql: str | None) -> SQLValidationOutput:
        start = time.perf_counter()

        if sql is None:
            return SQLValidationOutput(
                is_valid=False,
                validated_sql=None,
                error="No SQL provided",
                timing_ms=(time.perf_counter() - start) * 1000,
            )

        normalized = sql.strip()
        if not normalized:
            return SQLValidationOutput(
                is_valid=False,
                validated_sql=None,
                error="Empty SQL provided",
                timing_ms=(time.perf_counter() - start) * 1000,
            )

        if "--" in normalized or "/*" in normalized or "*/" in normalized:
            return SQLValidationOutput(
                is_valid=False,
                validated_sql=None,
                error="SQL comments are not allowed",
                timing_ms=(time.perf_counter() - start) * 1000,
            )

        if ";" in normalized[:-1] or normalized.count(";") > 1:
            return SQLValidationOutput(
                is_valid=False,
                validated_sql=None,
                error="Only a single SQL statement is allowed",
                timing_ms=(time.perf_counter() - start) * 1000,
            )

        normalized = normalized[:-1].strip() if normalized.endswith(";") else normalized

        if not re.match(r"^\s*(select|with)\b", normalized, flags=re.IGNORECASE):
            return SQLValidationOutput(
                is_valid=False,
                validated_sql=None,
                error="Only read-only SELECT queries are allowed",
                timing_ms=(time.perf_counter() - start) * 1000,
            )

        lowered = normalized.lower()
        for keyword in cls._FORBIDDEN_KEYWORDS:
            if re.search(rf"\b{keyword}\b", lowered):
                return SQLValidationOutput(
                    is_valid=False,
                    validated_sql=None,
                    error=f"Forbidden SQL keyword detected: {keyword}",
                    timing_ms=(time.perf_counter() - start) * 1000,
                )

        if cls._ALLOWED_TABLE.lower() not in lowered:
            return SQLValidationOutput(
                is_valid=False,
                validated_sql=None,
                error=f"SQL must reference the '{cls._ALLOWED_TABLE}' table",
                timing_ms=(time.perf_counter() - start) * 1000,
            )

        return SQLValidationOutput(
            is_valid=True,
            validated_sql=normalized,
            error=None,
            timing_ms=(time.perf_counter() - start) * 1000,
        )


class SQLiteExecutor:
    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)

    def run(self, sql: str | None) -> SQLExecutionOutput:
        start = time.perf_counter()
        error = None
        rows = []
        row_count = 0

        if sql is None:
            return SQLExecutionOutput(
                rows=[],
                row_count=0,
                timing_ms=(time.perf_counter() - start) * 1000,
                error=None,
            )

        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cur = conn.cursor()
                cur.execute(sql)
                rows = [dict(r) for r in cur.fetchmany(100)]
                row_count = len(rows)
        except Exception as exc:
            error = str(exc)
            rows = []
            row_count = 0

        return SQLExecutionOutput(
            rows=rows,
            row_count=row_count,
            timing_ms=(time.perf_counter() - start) * 1000,
            error=error,
        )


class AnalyticsPipeline:
    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH, llm_client: OpenRouterLLMClient | None = None) -> None:
        self.db_path = Path(db_path)
        self.llm = llm_client or build_default_llm_client()
        self.executor = SQLiteExecutor(self.db_path)
        self.metrics = PipelineMetrics()

    @staticmethod
    def _log_stage(event: str, request_id: str, stage: str, **kwargs: Any) -> None:
        payload: dict[str, Any] = {
            "event": event,
            "request_id": request_id,
            "stage": stage,
        }
        payload.update(kwargs)
        LOGGER.info(payload)

    @staticmethod
    def _status_from_outputs(
        sql_gen_output: SQLGenerationOutput,
        validation_output: SQLValidationOutput,
        execution_output: SQLExecutionOutput,
        answer_output: AnswerGenerationOutput,
        sql: str | None,
    ) -> str:
        if not validation_output.is_valid:
            return "invalid_sql"
        if execution_output.error and AnalyticsPipeline._is_unanswerable_execution_error(execution_output.error):
            return "unanswerable"
        if execution_output.error:
            return "error"
        if sql_gen_output.sql is None:
            return "unanswerable"
        if answer_output.error:
            return "error"
        if sql is None:
            return "unanswerable"
        return "success"

    @staticmethod
    def _is_unanswerable_execution_error(error: str | None) -> bool:
        if not error:
            return False
        lowered = error.lower()
        return any(
            marker in lowered
            for marker in (
                "no such column",
                "no such table",
                "no such function",
                "misuse of aggregate",
                "ambiguous column name",
            )
        )

    @staticmethod
    def _fallback_answer_from_rows(rows: list[dict[str, Any]]) -> str:
        if not rows:
            return "Query executed, but no rows were returned."
        first_row = rows[0]
        if len(first_row) == 1:
            key, value = next(iter(first_row.items()))
            return f"Based on the query result, {key} is {value}."
        preview = ", ".join(f"{key}={value}" for key, value in first_row.items())
        return f"Top result row: {preview}."

    @staticmethod
    def _apply_answer_quality_guards(
        status: str,
        answer_output: AnswerGenerationOutput,
        rows: list[dict[str, Any]],
    ) -> AnswerGenerationOutput:
        answer_text = (answer_output.answer or "").strip()
        if status in {"unanswerable", "invalid_sql"}:
            required = "I cannot answer this with the available table and schema. Please rephrase using known survey fields."
            if "cannot answer" not in answer_text.lower():
                answer_text = required
        elif status == "success" and not answer_text:
            answer_text = AnalyticsPipeline._fallback_answer_from_rows(rows)
        elif status == "success" and answer_text.lower().startswith("error generating answer"):
            answer_text = AnalyticsPipeline._fallback_answer_from_rows(rows)

        return AnswerGenerationOutput(
            answer=answer_text,
            timing_ms=answer_output.timing_ms,
            llm_stats=answer_output.llm_stats,
            intermediate_outputs=answer_output.intermediate_outputs,
            error=answer_output.error,
        )

    def run(self, question: str, request_id: str | None = None) -> PipelineOutput:
        start = time.perf_counter()
        run_request_id = request_id or str(uuid.uuid4())

        self._log_stage("pipeline_started", run_request_id, "pipeline", question=question)

        sql_gen_output = SQLGenerationOutput(
            sql=None,
            timing_ms=0.0,
            llm_stats={"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "model": "unknown"},
            error=None,
        )
        validation_output = SQLValidationOutput(is_valid=False, validated_sql=None, error="Validation not executed", timing_ms=0.0)
        execution_output = SQLExecutionOutput(rows=[], row_count=0, timing_ms=0.0, error="Execution not executed")
        answer_output = AnswerGenerationOutput(
            answer="I cannot answer this with the available table and schema. Please rephrase using known survey fields.",
            timing_ms=0.0,
            llm_stats={"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "model": "unknown"},
            error=None,
        )
        sql: str | None = None
        rows: list[dict[str, Any]] = []

        # Stage 1: SQL Generation
        try:
            sql_gen_output = self.llm.generate_sql(question, {})
            sql = sql_gen_output.sql
            self._log_stage(
                "stage_completed",
                run_request_id,
                "sql_generation",
                timing_ms=sql_gen_output.timing_ms,
                has_sql=sql is not None,
                error=sql_gen_output.error,
            )
        except Exception as exc:
            sql_gen_output = SQLGenerationOutput(
                sql=None,
                timing_ms=0.0,
                llm_stats={"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "model": getattr(self.llm, "model", "unknown")},
                error=f"SQL generation failed: {exc}",
            )
            self._log_stage("stage_failed", run_request_id, "sql_generation", error=sql_gen_output.error)

        # Stage 2: SQL Validation
        try:
            validation_output = SQLValidator.validate(sql)
            if not validation_output.is_valid:
                sql = None
            else:
                sql = validation_output.validated_sql
            self._log_stage(
                "stage_completed",
                run_request_id,
                "sql_validation",
                timing_ms=validation_output.timing_ms,
                is_valid=validation_output.is_valid,
                error=validation_output.error,
            )
        except Exception as exc:
            validation_output = SQLValidationOutput(
                is_valid=False,
                validated_sql=None,
                error=f"SQL validation failed: {exc}",
                timing_ms=0.0,
            )
            sql = None
            self._log_stage("stage_failed", run_request_id, "sql_validation", error=validation_output.error)

        # Stage 3: SQL Execution
        try:
            execution_output = self.executor.run(sql)
            rows = execution_output.rows
            self._log_stage(
                "stage_completed",
                run_request_id,
                "sql_execution",
                timing_ms=execution_output.timing_ms,
                row_count=execution_output.row_count,
                error=execution_output.error,
            )
        except Exception as exc:
            execution_output = SQLExecutionOutput(
                rows=[],
                row_count=0,
                timing_ms=0.0,
                error=f"SQL execution failed: {exc}",
            )
            rows = []
            self._log_stage("stage_failed", run_request_id, "sql_execution", error=execution_output.error)

        # Stage 4: Answer Generation
        try:
            sql_for_answer = sql
            if execution_output.error and self._is_unanswerable_execution_error(execution_output.error):
                sql_for_answer = None
            answer_output = self.llm.generate_answer(question, sql_for_answer, rows)
            self._log_stage(
                "stage_completed",
                run_request_id,
                "answer_generation",
                timing_ms=answer_output.timing_ms,
                has_answer=bool(answer_output.answer),
                error=answer_output.error,
            )
        except Exception as exc:
            model_name = getattr(self.llm, "model", "unknown")
            answer_output = AnswerGenerationOutput(
                answer="Error generating answer. Please try again.",
                timing_ms=0.0,
                llm_stats={"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "model": model_name},
                error=f"Answer generation failed: {exc}",
            )
            self._log_stage("stage_failed", run_request_id, "answer_generation", error=answer_output.error)

        # Determine status
        status = self._status_from_outputs(
            sql_gen_output=sql_gen_output,
            validation_output=validation_output,
            execution_output=execution_output,
            answer_output=answer_output,
            sql=sql,
        )
        answer_output = self._apply_answer_quality_guards(
            status=status,
            answer_output=answer_output,
            rows=rows,
        )

        # Build timings aggregate
        timings = {
            "sql_generation_ms": sql_gen_output.timing_ms,
            "sql_validation_ms": validation_output.timing_ms,
            "sql_execution_ms": execution_output.timing_ms,
            "answer_generation_ms": answer_output.timing_ms,
            "total_ms": (time.perf_counter() - start) * 1000,
        }

        # Build total LLM stats
        total_llm_stats = {
            "llm_calls": sql_gen_output.llm_stats.get("llm_calls", 0) + answer_output.llm_stats.get("llm_calls", 0),
            "prompt_tokens": sql_gen_output.llm_stats.get("prompt_tokens", 0) + answer_output.llm_stats.get("prompt_tokens", 0),
            "completion_tokens": sql_gen_output.llm_stats.get("completion_tokens", 0) + answer_output.llm_stats.get("completion_tokens", 0),
            "total_tokens": sql_gen_output.llm_stats.get("total_tokens", 0) + answer_output.llm_stats.get("total_tokens", 0),
            "model": sql_gen_output.llm_stats.get("model", "unknown"),
        }

        self.metrics.record(status=status, timings=timings)
        self._log_stage("pipeline_finished", run_request_id, "pipeline", status=status, timings=timings)

        return PipelineOutput(
            status=status,
            question=question,
            request_id=request_id,
            sql_generation=sql_gen_output,
            sql_validation=validation_output,
            sql_execution=execution_output,
            answer_generation=answer_output,
            sql=sql,
            rows=rows,
            answer=answer_output.answer,
            timings=timings,
            total_llm_stats=total_llm_stats,
        )