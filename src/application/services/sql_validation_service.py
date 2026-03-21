from __future__ import annotations

from src.domain.sql_policy import SQLSafetyPolicy
from src.types import SQLValidationOutput


class SQLValidationService:
    @staticmethod
    def validate(sql: str | None) -> SQLValidationOutput:
        return SQLSafetyPolicy.validate(sql)
