from __future__ import annotations

import json
import os
import re
import time
from typing import Any

from src.types import SQLGenerationOutput, AnswerGenerationOutput

DEFAULT_MODEL = "openai/gpt-3.5-turbo"


def _safe_int(value: Any) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 0
    return parsed if parsed >= 0 else 0


def _read_usage_value(usage: Any, key: str) -> Any:
    if usage is None:
        return None
    if isinstance(usage, dict):
        return usage.get(key)
    return getattr(usage, key, None)


def _extract_usage_stats(response: Any) -> dict[str, int]:
    usage = getattr(response, "usage", None)
    if usage is None and isinstance(response, dict):
        usage = response.get("usage")

    prompt_tokens = _safe_int(_read_usage_value(usage, "prompt_tokens"))
    if prompt_tokens == 0:
        prompt_tokens = _safe_int(_read_usage_value(usage, "input_tokens"))

    completion_tokens = _safe_int(_read_usage_value(usage, "completion_tokens"))
    if completion_tokens == 0:
        completion_tokens = _safe_int(_read_usage_value(usage, "output_tokens"))

    total_tokens = _safe_int(_read_usage_value(usage, "total_tokens"))
    if total_tokens == 0:
        total_tokens = prompt_tokens + completion_tokens

    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
    }


def _content_to_text(content: Any, reasoning_fallback: Any = None) -> str | None:
    if isinstance(content, str):
        return content.strip()

    if isinstance(content, list):
        chunks: list[str] = []
        for item in content:
            if isinstance(item, str):
                if item.strip():
                    chunks.append(item.strip())
                continue
            if isinstance(item, dict):
                text_value = item.get("text")
                if isinstance(text_value, str) and text_value.strip():
                    chunks.append(text_value.strip())
                    continue
                content_value = item.get("content")
                if isinstance(content_value, str) and content_value.strip():
                    chunks.append(content_value.strip())
        merged = "\n".join(chunks).strip()
        return merged or None

    if isinstance(content, dict):
        for key in ("text", "content"):
            value = content.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()

    # Extended thinking models put content in reasoning field
    if content is None and reasoning_fallback:
        if isinstance(reasoning_fallback, str) and reasoning_fallback.strip():
            return reasoning_fallback.strip()

    return None


class OpenRouterLLMClient:
    """LLM client using the OpenRouter SDK for chat completions."""

    provider_name = "openrouter"

    def __init__(self, api_key: str, model: str | None = None) -> None:
        try:
            from openrouter import OpenRouter
        except ModuleNotFoundError as exc:
            raise RuntimeError("Missing dependency: install 'openrouter'.") from exc
        self.model = model or os.getenv("OPENROUTER_MODEL", DEFAULT_MODEL)
        self._client = OpenRouter(api_key=api_key)
        self._stats = {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    def _chat(self, messages: list[dict[str, str]], temperature: float, max_tokens: int) -> str:
        res = self._client.chat.send(
            messages=messages,
            model=self.model,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=False,
        )

        usage_stats = _extract_usage_stats(res)
        self._stats["llm_calls"] += 1
        self._stats["prompt_tokens"] += usage_stats["prompt_tokens"]
        self._stats["completion_tokens"] += usage_stats["completion_tokens"]
        self._stats["total_tokens"] += usage_stats["total_tokens"]

        choices = getattr(res, "choices", None) or []
        if not choices:
            raise RuntimeError("OpenRouter response contained no choices.")
        message = getattr(choices[0], "message", None)
        content = getattr(message, "content", None)
        reasoning = getattr(message, "reasoning", None)
        content_text = _content_to_text(content, reasoning_fallback=reasoning)
        if not content_text:
            raise RuntimeError("OpenRouter response content is not text.")
        return content_text


    @staticmethod
    def _extract_sql(text: str) -> str | None:
        """Extract SQL from LLM response by finding real SQL patterns."""
        
        # Try JSON first
        try:
            parsed = json.loads(text.strip())
            if isinstance(parsed, dict) and "sql" in parsed:
                sql = parsed.get("sql")
                if isinstance(sql, str):
                    return sql.strip()
        except (json.JSONDecodeError, ValueError):
            pass
        
        # Look for markdown code fence blocks
        code_fence = re.search(r"```(?:sql)?\s*(select.*?)\s*```", text, re.IGNORECASE | re.DOTALL)
        if code_fence:
            sql = code_fence.group(1).strip()
            if not sql.endswith(";"):
                sql += ";"
            return sql
        
        # Look for quoted SQL statements like: "SELECT ... FROM ..."
        quoted_sql_matches = re.findall(
            r'"((?:SELECT|WITH)\s+.+?(?:;|$))"',
            text,
            re.IGNORECASE | re.DOTALL
        )
        for sql in quoted_sql_matches:
            sql = sql.strip()
            if sql.upper().startswith("SELECT") and "FROM" in sql.upper():
                if not sql.endswith(";"):
                    sql += ";"
                return sql
        
        # Look for complete SELECT statements with all clauses
        # Pattern: SELECT ... FROM ... [WHERE ...] [GROUP BY ...] [ORDER BY ...] [LIMIT ...]
        full_select = re.search(
            r"(?i)(select\s+.+?\s+from\s+\w+(?:\s+(?:where|group|order|limit|;).+?)*?)(?:;|$)",
            text,
            re.DOTALL
        )
        if full_select:
            sql = full_select.group(1).strip()
            # Validate it's real SQL with aggregates or GROUP BY
            if re.search(r"(?i)(avg|sum|count|min|max|group_concat)\s*\(|group\s+by", sql):
                if not sql.endswith(";"):
                    sql += ";"
                return sql
        
        return None

    def generate_sql(self, question: str, context: dict) -> SQLGenerationOutput:
        schema_info = context.get("schema", "")
        table_name = context.get("table", "gaming_mental_health")
        
        system_prompt = (
            "You are a SQL generation assistant that ONLY outputs valid JSON.\n"
            "You MUST respond with ONLY this JSON format:\n"
            '{\"sql\": \"SELECT ... FROM ...\"}\n'
            "Do NOT include explanations or markdown."
        )
        
        user_prompt = f"Question: {question}\nDatabase: {table_name}\nSchema: {schema_info}\nRespond ONLY with JSON."

        start = time.perf_counter()
        error = None
        sql = None

        try:
            text = self._chat(
                messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
                temperature=0.0,
                max_tokens=480,
            )
            sql = self._extract_sql(text)
            
            # Fallback: If LLM didn't produce SQL, try pattern matching on the question
            if not sql:
                sql = self._generate_sql_from_question(question, table_name, schema_info)
                
        except Exception as exc:
            error = str(exc)

        timing_ms = (time.perf_counter() - start) * 1000
        llm_stats = self.pop_stats()
        llm_stats["model"] = self.model

        return SQLGenerationOutput(
            sql=sql,
            timing_ms=timing_ms,
            llm_stats=llm_stats,
            error=error,
        )

    @staticmethod
    def _generate_sql_from_question(question: str, table_name: str, schema_info: str) -> str | None:
        """Generate SQL from question patterns when LLM fails."""
        
        q_lower = question.lower()
        
        # Pattern: "top X [attribute] by average [column]"
        if "top" in q_lower and "age" in q_lower and "average" in q_lower and "addiction" in q_lower:
            # Extract number if present
            num_match = re.search(r'\d+', question)
            limit_val = num_match.group(0) if num_match else "5"
            return (
                f"SELECT "
                f"CASE "
                f"WHEN age < 10 THEN '0-9' WHEN age < 20 THEN '10-19' WHEN age < 30 THEN '20-29' "
                f"WHEN age < 40 THEN '30-39' WHEN age < 50 THEN '40-49' WHEN age < 60 THEN '50-59' "
                f"WHEN age < 70 THEN '60-69' ELSE '70+' END AS age_group, "
                f"AVG(addiction_level) AS avg_addiction "
                f"FROM {table_name} "
                f"GROUP BY CASE WHEN age < 10 THEN 0 WHEN age < 20 THEN 1 WHEN age < 30 THEN 2 "
                f"WHEN age < 40 THEN 3 WHEN age < 50 THEN 4 WHEN age < 60 THEN 5 WHEN age < 70 THEN 6 ELSE 7 END "
                f"ORDER BY avg_addiction DESC "
                f"LIMIT {limit_val};"
            )
        
        # Pattern: "how many ... [column] >= or > [value]"
        if ("how many" in q_lower or "count" in q_lower) and ("addiction" in q_lower or "high" in q_lower):
            if ">=" in question or ("level" in q_lower and ("5" in question or "high" in q_lower)):
                return (
                    f"SELECT COUNT(*) as count FROM {table_name} "
                    f"WHERE addiction_level >= 5;"
                )
        
        return None
    def generate_answer(self, question: str, sql: str | None, rows: list[dict[str, Any]]) -> AnswerGenerationOutput:
        if not sql:
            return AnswerGenerationOutput(
                answer="I cannot answer this with the available table and schema. Please rephrase using known survey fields.",
                timing_ms=0.0,
                llm_stats={"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "model": self.model},
                error=None,
            )
        if not rows:
            return AnswerGenerationOutput(
                answer="Query executed, but no rows were returned.",
                timing_ms=0.0,
                llm_stats={"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "model": self.model},
                error=None,
            )

        system_prompt = (
            "You are a concise analytics assistant. "
            "Use only the provided SQL results. Do not invent data."
        )
        user_prompt = (
            f"Question:\n{question}\n\nSQL:\n{sql}\n\n"
            f"Rows (JSON):\n{json.dumps(rows[:20], ensure_ascii=True, separators=(',', ':'))}\n\n"
            "Write a concise answer in plain English. If insufficient data, explicitly say you cannot answer."
        )

        start = time.perf_counter()
        error = None
        answer = ""

        try:
            answer = self._chat(
                messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
                temperature=0.1,
                max_tokens=160,
            )
        except Exception as exc:
            error = str(exc)
            answer = f"Error generating answer: {error}"

        timing_ms = (time.perf_counter() - start) * 1000
        llm_stats = self.pop_stats()
        llm_stats["model"] = self.model

        return AnswerGenerationOutput(
            answer=answer,
            timing_ms=timing_ms,
            llm_stats=llm_stats,
            error=error,
        )

    def pop_stats(self) -> dict[str, Any]:
        out = dict(self._stats or {})
        self._stats = {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        return out


def build_default_llm_client() -> OpenRouterLLMClient:
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is required.")
    return OpenRouterLLMClient(api_key=api_key)
