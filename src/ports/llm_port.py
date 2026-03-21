from __future__ import annotations

from typing import Protocol, runtime_checkable, Any

from src.types import AnswerGenerationOutput, SQLGenerationOutput


@runtime_checkable
class LLMClientPort(Protocol):
    model: str

    def generate_sql(self, question: str, context: dict[str, Any]) -> SQLGenerationOutput:
        ...

    def generate_answer(
        self,
        question: str,
        sql: str | None,
        rows: list[dict[str, Any]],
    ) -> AnswerGenerationOutput:
        ...
