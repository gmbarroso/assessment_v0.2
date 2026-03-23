from __future__ import annotations

import unittest

from src.llm_client import OpenRouterLLMClient, _content_to_text, _extract_usage_stats
from src.pipeline import SQLValidator


class _UsageObject:
    def __init__(self, prompt_tokens=None, completion_tokens=None, total_tokens=None, input_tokens=None, output_tokens=None):
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens
        self.total_tokens = total_tokens
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


class _ResponseObject:
    def __init__(self, usage):
        self.usage = usage


class Phase1CoreTests(unittest.TestCase):
    def test_extract_usage_stats_from_prompt_completion_fields(self) -> None:
        usage = _UsageObject(prompt_tokens=11, completion_tokens=7, total_tokens=18)
        response = _ResponseObject(usage=usage)

        stats = _extract_usage_stats(response)

        self.assertEqual(stats["prompt_tokens"], 11)
        self.assertEqual(stats["completion_tokens"], 7)
        self.assertEqual(stats["total_tokens"], 18)

    def test_extract_usage_stats_fallbacks_input_output(self) -> None:
        response = {
            "usage": {
                "input_tokens": 5,
                "output_tokens": 3,
            }
        }

        stats = _extract_usage_stats(response)

        self.assertEqual(stats["prompt_tokens"], 5)
        self.assertEqual(stats["completion_tokens"], 3)
        self.assertEqual(stats["total_tokens"], 8)

    def test_sql_validator_accepts_select_on_allowed_table(self) -> None:
        result = SQLValidator.validate("SELECT COUNT(*) AS total FROM gaming_mental_health;")
        self.assertTrue(result.is_valid)
        self.assertIsNone(result.error)
        self.assertEqual(result.validated_sql, "SELECT COUNT(*) AS total FROM gaming_mental_health")

    def test_sql_validator_rejects_non_select(self) -> None:
        result = SQLValidator.validate("DELETE FROM gaming_mental_health")
        self.assertFalse(result.is_valid)
        self.assertIn("read-only", (result.error or "").lower())

    def test_sql_validator_rejects_multiple_statements(self) -> None:
        result = SQLValidator.validate("SELECT 1 FROM gaming_mental_health; SELECT 2")
        self.assertFalse(result.is_valid)
        self.assertIn("single sql statement", (result.error or "").lower())

    def test_sql_validator_allows_safe_select_without_from_clause(self) -> None:
        result = SQLValidator.validate("SELECT 1")
        self.assertTrue(result.is_valid)
        self.assertIsNone(result.error)

    def test_extract_sql_from_markdown_code_fence(self) -> None:
        raw = """Here is your query:\n```sql\nSELECT COUNT(*) AS total FROM gaming_mental_health;\n```"""
        sql = OpenRouterLLMClient._extract_sql(raw)
        self.assertEqual(sql, "SELECT COUNT(*) AS total FROM gaming_mental_health;")

    def test_extract_sql_from_verbose_text(self) -> None:
        raw = "Use this SQL:\nSELECT age, AVG(addiction_level) FROM gaming_mental_health GROUP BY age LIMIT 5;\nThis answers the question."
        sql = OpenRouterLLMClient._extract_sql(raw)
        self.assertEqual(sql, "SELECT age, AVG(addiction_level) FROM gaming_mental_health GROUP BY age LIMIT 5;")

    def test_extract_sql_from_json(self) -> None:
        raw = '{"sql": "SELECT 1;"}'
        sql = OpenRouterLLMClient._extract_sql(raw)
        self.assertEqual(sql, "SELECT 1;")

    def test_content_to_text_supports_block_list(self) -> None:
        content = [
            {"type": "text", "text": "SELECT 1;"},
            {"type": "text", "text": ""},
        ]
        text = _content_to_text(content)
        self.assertEqual(text, "SELECT 1;")

    def test_content_to_text_supports_dict(self) -> None:
        content = {"text": "SELECT 2;"}
        text = _content_to_text(content)
        self.assertEqual(text, "SELECT 2;")


if __name__ == "__main__":
    unittest.main()
