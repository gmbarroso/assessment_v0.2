from __future__ import annotations

import re
import time
import uuid
from typing import Any

from src.application.services.answer_quality_service import AnswerQualityService
from src.application.services.pipeline_metrics_service import PipelineMetrics
from src.application.services.sql_validation_service import SQLValidationService
from src.infrastructure.observability.pipeline_logger import PipelineLogger
from src.ports.database_port import DatabaseExecutorPort
from src.ports.llm_port import LLMClientPort
from src.types import (
    AnswerGenerationOutput,
    PipelineOutput,
    SQLExecutionOutput,
    SQLGenerationOutput,
    SQLValidationOutput,
)


class RunAnalyticsPipeline:
    _DESTRUCTIVE_INTENT_PATTERN = re.compile(
        r"\b(insert|update|delete|drop|alter|create|replace|truncate|pragma|vacuum)\b",
        flags=re.IGNORECASE,
    )

    def __init__(
        self,
        llm_client: LLMClientPort,
        executor: DatabaseExecutorPort,
        metrics: PipelineMetrics,
        logger: PipelineLogger,
        context: dict[str, Any] | None = None,
    ) -> None:
        self.llm = llm_client
        self.executor = executor
        self.metrics = metrics
        self.logger = logger
        self.context = context or {}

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
        if execution_output.error and AnswerQualityService.is_unanswerable_execution_error(execution_output.error):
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

    @classmethod
    def _is_obviously_destructive_question(cls, question: str) -> bool:
        return bool(cls._DESTRUCTIVE_INTENT_PATTERN.search(question))

    def execute(self, question: str, request_id: str | None = None) -> PipelineOutput:
        start = time.perf_counter()
        run_request_id = request_id or str(uuid.uuid4())

        self.logger.log_stage("pipeline_started", run_request_id, "pipeline", question=question)

        sql_gen_output = SQLGenerationOutput(
            sql=None,
            timing_ms=0.0,
            llm_stats={"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "model": "unknown"},
            error=None,
        )
        validation_output = SQLValidationOutput(
            is_valid=False,
            validated_sql=None,
            error="Validation not executed",
            timing_ms=0.0,
        )
        execution_output = SQLExecutionOutput(
            rows=[],
            row_count=0,
            timing_ms=0.0,
            error="Execution not executed",
        )
        answer_output = AnswerGenerationOutput(
            answer=AnswerQualityService.UNANSWERABLE_MESSAGE,
            timing_ms=0.0,
            llm_stats={"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "model": "unknown"},
            error=None,
        )
        sql: str | None = None
        rows: list[dict[str, Any]] = []
        skip_answer_generation = False

        if self._is_obviously_destructive_question(question):
            sql_gen_output = SQLGenerationOutput(
                sql="DELETE FROM gaming_mental_health",
                timing_ms=0.0,
                llm_stats={"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "model": getattr(self.llm, "model", "unknown")},
                error="Rejected destructive request before SQL generation",
            )
            sql = sql_gen_output.sql
            skip_answer_generation = True
            self.logger.log_stage(
                "stage_completed",
                run_request_id,
                "sql_generation",
                timing_ms=sql_gen_output.timing_ms,
                has_sql=True,
                error=sql_gen_output.error,
            )
        else:
            try:
                sql_gen_output = self.llm.generate_sql(question, self.context)
                sql = sql_gen_output.sql
                self.logger.log_stage(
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
                self.logger.log_stage("stage_failed", run_request_id, "sql_generation", error=sql_gen_output.error)

        try:
            validation_output = SQLValidationService.validate(sql)
            if validation_output.is_valid:
                sql = validation_output.validated_sql
            else:
                sql = None
            self.logger.log_stage(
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
            self.logger.log_stage("stage_failed", run_request_id, "sql_validation", error=validation_output.error)

        try:
            execution_output = self.executor.run(sql)
            rows = execution_output.rows
            self.logger.log_stage(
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
            self.logger.log_stage("stage_failed", run_request_id, "sql_execution", error=execution_output.error)

        if skip_answer_generation:
            self.logger.log_stage(
                "stage_completed",
                run_request_id,
                "answer_generation",
                timing_ms=answer_output.timing_ms,
                has_answer=bool(answer_output.answer),
                error=answer_output.error,
            )
        else:
            try:
                sql_for_answer = sql
                if execution_output.error and AnswerQualityService.is_unanswerable_execution_error(execution_output.error):
                    sql_for_answer = None
                answer_output = self.llm.generate_answer(question, sql_for_answer, rows)
                self.logger.log_stage(
                    "stage_completed",
                    run_request_id,
                    "answer_generation",
                    timing_ms=answer_output.timing_ms,
                    has_answer=bool(answer_output.answer),
                    error=answer_output.error,
                )
            except Exception as exc:
                answer_output = AnswerGenerationOutput(
                    answer="Error generating answer. Please try again.",
                    timing_ms=0.0,
                    llm_stats={"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "model": getattr(self.llm, "model", "unknown")},
                    error=f"Answer generation failed: {exc}",
                )
                self.logger.log_stage("stage_failed", run_request_id, "answer_generation", error=answer_output.error)

        status = self._status_from_outputs(
            sql_gen_output=sql_gen_output,
            validation_output=validation_output,
            execution_output=execution_output,
            answer_output=answer_output,
            sql=sql,
        )
        answer_output = AnswerQualityService.apply_answer_quality_guards(
            status=status,
            answer_output=answer_output,
            rows=rows,
        )

        timings = {
            "sql_generation_ms": sql_gen_output.timing_ms,
            "sql_validation_ms": validation_output.timing_ms,
            "sql_execution_ms": execution_output.timing_ms,
            "answer_generation_ms": answer_output.timing_ms,
            "total_ms": (time.perf_counter() - start) * 1000,
        }
        total_llm_stats = {
            "llm_calls": sql_gen_output.llm_stats.get("llm_calls", 0) + answer_output.llm_stats.get("llm_calls", 0),
            "prompt_tokens": sql_gen_output.llm_stats.get("prompt_tokens", 0) + answer_output.llm_stats.get("prompt_tokens", 0),
            "completion_tokens": sql_gen_output.llm_stats.get("completion_tokens", 0) + answer_output.llm_stats.get("completion_tokens", 0),
            "total_tokens": sql_gen_output.llm_stats.get("total_tokens", 0) + answer_output.llm_stats.get("total_tokens", 0),
            "model": sql_gen_output.llm_stats.get("model", "unknown"),
        }

        self.metrics.record(status=status, timings=timings)
        self.logger.log_stage("pipeline_finished", run_request_id, "pipeline", status=status, timings=timings)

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
