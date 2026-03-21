from __future__ import annotations

import unittest

from src.pipeline import AnalyticsPipeline
from src.types import AnswerGenerationOutput, SQLExecutionOutput, SQLGenerationOutput


class _FakeLLMBlankAnswer:
    model = "fake-model"

    def generate_sql(self, question: str, context: dict) -> SQLGenerationOutput:
        return SQLGenerationOutput(
            sql="SELECT COUNT(*) AS total FROM gaming_mental_health",
            timing_ms=1.0,
            llm_stats={"llm_calls": 1, "prompt_tokens": 4, "completion_tokens": 2, "total_tokens": 6, "model": self.model},
            error=None,
        )

    def generate_answer(self, question: str, sql: str | None, rows: list[dict]) -> AnswerGenerationOutput:
        return AnswerGenerationOutput(
            answer="",
            timing_ms=1.0,
            llm_stats={"llm_calls": 1, "prompt_tokens": 4, "completion_tokens": 2, "total_tokens": 6, "model": self.model},
            error=None,
        )


class _FakeLLMGenericAnswer(_FakeLLMBlankAnswer):
    def generate_answer(self, question: str, sql: str | None, rows: list[dict]) -> AnswerGenerationOutput:
        return AnswerGenerationOutput(
            answer="I do not know.",
            timing_ms=1.0,
            llm_stats={"llm_calls": 1, "prompt_tokens": 4, "completion_tokens": 2, "total_tokens": 6, "model": self.model},
            error=None,
        )


class _FakeExecutorRows:
    def run(self, sql: str | None) -> SQLExecutionOutput:
        return SQLExecutionOutput(
            rows=[{"total": 42}],
            row_count=1,
            timing_ms=1.0,
            error=None,
        )


class _FakeExecutorNoSuchColumn:
    def run(self, sql: str | None) -> SQLExecutionOutput:
        return SQLExecutionOutput(
            rows=[],
            row_count=0,
            timing_ms=1.0,
            error="no such column: zodiac_sign",
        )


class Phase3QualityEfficiencyTests(unittest.TestCase):
    def test_success_with_empty_answer_uses_row_fallback(self) -> None:
        pipeline = AnalyticsPipeline(llm_client=_FakeLLMBlankAnswer())
        pipeline.executor = _FakeExecutorRows()

        result = pipeline.run("How many respondents?")

        self.assertEqual(result.status, "success")
        self.assertTrue(result.answer)
        self.assertIn("42", result.answer)

    def test_schema_execution_error_is_unanswerable(self) -> None:
        pipeline = AnalyticsPipeline(llm_client=_FakeLLMGenericAnswer())
        pipeline.executor = _FakeExecutorNoSuchColumn()

        result = pipeline.run("Which zodiac sign has highest stress?")

        self.assertEqual(result.status, "unanswerable")
        self.assertIn("cannot answer", result.answer.lower())


if __name__ == "__main__":
    unittest.main()
