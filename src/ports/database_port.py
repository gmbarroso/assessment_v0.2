from __future__ import annotations

from typing import Protocol, runtime_checkable

from src.types import SQLExecutionOutput


@runtime_checkable
class DatabaseExecutorPort(Protocol):
    def run(self, sql: str | None) -> SQLExecutionOutput:
        ...
