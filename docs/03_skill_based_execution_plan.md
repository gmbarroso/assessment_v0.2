# Skill-Based Execution Plan (Ordered)

This plan separates work into execution skills, each with ordered tasks and Definition of Done (DoD).

## Skill 1 — Contract Safety & Baseline Guardrails
Goal: Preserve evaluator compatibility before refactoring.

Tasks (in order):
1. Freeze contract assumptions from `src/types.py` and `tests/test_public.py`.
2. Add private tests for output shape/status transitions.
3. Add regression checks around `AnalyticsPipeline.run()` behavior.

DoD:
- Public tests still pass.
- No contract-breaking change in outputs.

---

## Skill 2 — SQL Safety & Validation
Goal: Ensure reliable, safe, analytics-only SQL.

Tasks:
1. Build SQL policy (SELECT-only, single statement, deny dangerous keywords).
2. Add schema-aware checks for table/column usage (at least table allowlist).
3. Normalize and return validated SQL.
4. Return deterministic validation errors for invalid_sql status.

DoD:
- Prompt asking DELETE/UPDATE/DDL becomes `invalid_sql`.
- Valid analytical SELECT queries pass.

---

## Skill 3 — LLM Usage Accounting & Efficiency
Goal: Implement required token tracking and optimize requests.

Tasks:
1. Implement robust extraction of `prompt_tokens`, `completion_tokens`, `total_tokens`, and call count.
2. Aggregate per-stage stats without losing model metadata.
3. Tighten prompts/max token settings while preserving answer quality.

DoD:
- `total_llm_stats` contains non-negative ints and realistic values.
- Benchmark token usage is measurable and documented.

---

## Skill 4 — Observability (Logs, Metrics, Tracing-lite)
Goal: Add production-grade visibility with minimal complexity.

Tasks:
1. Add structured logging with `request_id`, stage, duration, status.
2. Expose stage-level counters/timers in a simple metrics collector.
3. Add trace-like correlation across all stages (request-scoped IDs).

DoD:
- Each run emits consistent stage logs.
- Failures include actionable context.

---

## Skill 5 — Result/Answer Quality Validation
Goal: Prevent low-quality or inconsistent outputs.

Tasks:
1. Add result sanity checks (row count, expected columns for aggregate queries when possible).
2. Add answer guardrails: no invented values, handle empty rows/unanswerable consistently.
3. Add fallback answers for known failure patterns.

DoD:
- Unanswerable and empty-result scenarios are handled predictably.
- No silent failures.

---

## Skill 6 — Clean Architecture Refactor (Incremental)
Goal: Restructure code into layers without breaking compatibility.

Tasks:
1. Introduce ports/interfaces.
2. Move OpenRouter + SQLite code to infrastructure adapters.
3. Move orchestration to application use-case.
4. Keep `src/pipeline.py` as facade.

DoD:
- Same external behavior, cleaner internals.
- Modules have single responsibility and low coupling.

---

## Skill 7 — Benchmarking & Delivery Docs
Goal: Complete deliverables expected by evaluators.

Tasks:
1. Run benchmark before/after.
2. Fill `CHECKLIST.md` fully and concretely.
3. Write `SOLUTION_NOTES.md` (changes, reasons, impact, tradeoffs).

DoD:
- All required docs completed.
- Evidence of performance/quality impact included.
