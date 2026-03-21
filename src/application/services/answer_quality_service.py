from __future__ import annotations

from typing import Any

from src.types import AnswerGenerationOutput


class AnswerQualityService:
    UNANSWERABLE_MESSAGE = (
        "I cannot answer this with the available table and schema. "
        "Please rephrase using known survey fields."
    )

    @staticmethod
    def is_unanswerable_execution_error(error: str | None) -> bool:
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
    def fallback_answer_from_rows(rows: list[dict[str, Any]]) -> str:
        if not rows:
            return "Query executed, but no rows were returned."
        first_row = rows[0]
        if len(first_row) == 1:
            key, value = next(iter(first_row.items()))
            return f"Based on the query result, {key} is {value}."
        preview = ", ".join(f"{key}={value}" for key, value in first_row.items())
        return f"Top result row: {preview}."

    @classmethod
    def apply_answer_quality_guards(
        cls,
        status: str,
        answer_output: AnswerGenerationOutput,
        rows: list[dict[str, Any]],
    ) -> AnswerGenerationOutput:
        answer_text = (answer_output.answer or "").strip()
        if status in {"unanswerable", "invalid_sql"}:
            if "cannot answer" not in answer_text.lower():
                answer_text = cls.UNANSWERABLE_MESSAGE
        elif status == "success" and not answer_text:
            answer_text = cls.fallback_answer_from_rows(rows)
        elif status == "success" and answer_text.lower().startswith("error generating answer"):
            answer_text = cls.fallback_answer_from_rows(rows)

        return AnswerGenerationOutput(
            answer=answer_text,
            timing_ms=answer_output.timing_ms,
            llm_stats=answer_output.llm_stats,
            intermediate_outputs=answer_output.intermediate_outputs,
            error=answer_output.error,
        )
