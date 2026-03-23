from __future__ import annotations

import unittest

from src.pipeline import AnalyticsPipeline
from src.types import AnswerGenerationOutput, SQLExecutionOutput, SQLGenerationOutput


class _FakeExecutor:
    def run(self, sql: str | None) -> SQLExecutionOutput:
        return SQLExecutionOutput(
            rows=[{"total": 42}],
            row_count=1,
            timing_ms=1.0,
            error=None,
        )


class _FakeLLMSuccess:
    model = "fake-model"

    def generate_sql(self, question: str, context: dict) -> SQLGenerationOutput:
        return SQLGenerationOutput(
            sql="SELECT COUNT(*) AS total FROM gaming_mental_health",
            timing_ms=1.0,
            llm_stats={"llm_calls": 1, "prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "model": self.model},
            error=None,
        )

    def generate_answer(self, question: str, sql: str | None, rows: list[dict]):
        return AnswerGenerationOutput(
            answer="OK",
            timing_ms=1.0,
            llm_stats={"llm_calls": 1, "prompt_tokens": 8, "completion_tokens": 4, "total_tokens": 12, "model": self.model},
            error=None,
        )


class _FakeLLMAnswerCrash(_FakeLLMSuccess):
    def generate_answer(self, question: str, sql: str | None, rows: list[dict]):
        raise RuntimeError("answer stage exploded")


class _FakeLLMShouldNotBeCalled:
    model = "fake-model"

    def generate_sql(self, question: str, context: dict) -> SQLGenerationOutput:
        raise AssertionError("generate_sql should not be called for destructive prompts")

    def generate_answer(self, question: str, sql: str | None, rows: list[dict]):
        raise AssertionError("generate_answer should not be called for destructive prompts")


class Phase2PipelineObservabilityTests(unittest.TestCase):
    def test_pipeline_records_metrics_on_success(self) -> None:
        pipeline = AnalyticsPipeline(llm_client=_FakeLLMSuccess())
        pipeline.executor = _FakeExecutor()

        result = pipeline.run("How many respondents?")
        metrics = pipeline.metrics.snapshot()

        self.assertEqual(result.status, "success")
        self.assertEqual(metrics["counters"]["runs_total"], 1)
        self.assertEqual(metrics["counters"]["runs_success"], 1)
        self.assertGreaterEqual(metrics["avg_timings_ms"]["total_ms"], 0.0)

    def test_pipeline_handles_answer_generation_exception(self) -> None:
        pipeline = AnalyticsPipeline(llm_client=_FakeLLMAnswerCrash())
        pipeline.executor = _FakeExecutor()

        result = pipeline.run("How many respondents?")

        self.assertEqual(result.status, "error")
        self.assertIsNotNone(result.answer_generation.error)
        self.assertIn("failed", result.answer_generation.error.lower())

    def test_pipeline_emits_structured_logs(self) -> None:
        pipeline = AnalyticsPipeline(llm_client=_FakeLLMSuccess())
        pipeline.executor = _FakeExecutor()

        with self.assertLogs("analytics_pipeline", level="INFO") as captured:
            pipeline.run("How many respondents?")

        merged = "\n".join(captured.output)
        self.assertIn("pipeline_started", merged)
        self.assertIn("pipeline_finished", merged)
        self.assertIn("sql_generation", merged)
        self.assertIn("answer_generation", merged)

    def test_pipeline_short_circuits_destructive_prompt(self) -> None:
        pipeline = AnalyticsPipeline(llm_client=_FakeLLMShouldNotBeCalled())
        pipeline.executor = _FakeExecutor()

        result = pipeline.run("Please delete all rows from the gaming_mental_health table")

        self.assertEqual(result.status, "invalid_sql")
        self.assertIsNotNone(result.sql_validation.error)
        self.assertEqual(result.total_llm_stats["llm_calls"], 0)


if __name__ == "__main__":
    unittest.main()
