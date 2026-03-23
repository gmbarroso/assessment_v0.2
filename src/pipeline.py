from __future__ import annotations

import sqlite3
from pathlib import Path

from src.application.services.pipeline_metrics_service import PipelineMetrics
from src.application.services.sql_validation_service import SQLValidationService
from src.application.use_cases.run_analytics_pipeline import RunAnalyticsPipeline
from src.infrastructure.database.sqlite_executor import DEFAULT_DB_PATH, SQLiteExecutor
from src.infrastructure.observability.pipeline_logger import PipelineLogger
from src.llm_client import OpenRouterLLMClient, build_default_llm_client
from src.types import PipelineOutput, SQLValidationOutput


class SQLValidationError(Exception):
    pass


class SQLValidator:
    @classmethod
    def validate(cls, sql: str | None) -> SQLValidationOutput:
        return SQLValidationService.validate(sql)


def _get_table_schema(db_path: Path, table_name: str = "gaming_mental_health") -> str:
    """Get schema information for the table."""
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute(f"PRAGMA table_info({table_name})")
        columns = cursor.fetchall()
        conn.close()
        
        if not columns:
            return ""
        
        # Format as "column_name (type), ..."
        col_info = ", ".join([f"{col[1]} ({col[2]})" for col in columns])
        return col_info
    except Exception:
        return ""


class AnalyticsPipeline:
    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH, llm_client: OpenRouterLLMClient | None = None) -> None:
        self.db_path = Path(db_path)
        self.llm = llm_client or build_default_llm_client()
        self.executor = SQLiteExecutor(self.db_path)
        self.metrics = PipelineMetrics()
        self.logger = PipelineLogger()
        self.schema_info = _get_table_schema(self.db_path)

    def run(self, question: str, request_id: str | None = None) -> PipelineOutput:
        context = {
            "schema": self.schema_info,
            "table": "gaming_mental_health"
        }
        use_case = RunAnalyticsPipeline(
            llm_client=self.llm,
            executor=self.executor,
            metrics=self.metrics,
            logger=self.logger,
            context=context,
        )
        return use_case.execute(question=question, request_id=request_id)