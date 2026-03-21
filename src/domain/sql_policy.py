from __future__ import annotations

import re
import time

from src.types import SQLValidationOutput


class SQLSafetyPolicy:
    ALLOWED_TABLE = "gaming_mental_health"
    FORBIDDEN_KEYWORDS = (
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
        for keyword in cls.FORBIDDEN_KEYWORDS:
            if re.search(rf"\b{keyword}\b", lowered):
                return SQLValidationOutput(
                    is_valid=False,
                    validated_sql=None,
                    error=f"Forbidden SQL keyword detected: {keyword}",
                    timing_ms=(time.perf_counter() - start) * 1000,
                )

        if cls.ALLOWED_TABLE.lower() not in lowered:
            return SQLValidationOutput(
                is_valid=False,
                validated_sql=None,
                error=f"SQL must reference the '{cls.ALLOWED_TABLE}' table",
                timing_ms=(time.perf_counter() - start) * 1000,
            )

        return SQLValidationOutput(
            is_valid=True,
            validated_sql=normalized,
            error=None,
            timing_ms=(time.perf_counter() - start) * 1000,
        )
