# Requirements

## Hard requirements (must pass)
1. Keep `tests/test_public.py` unchanged.
2. Public tests must pass.
3. Project must run locally with standard Python.
4. `AnalyticsPipeline.run()` must return `PipelineOutput` and all stage outputs must conform to `src/types.py`.
5. Token counting must be implemented in `src/llm_client.py`.

## Baseline gaps identified in current code
- `src/llm_client.py`
  - Token accounting is TODO in `_chat()`.
  - No robust extraction of usage metadata from provider response.
- `src/pipeline.py`
  - SQL validation is placeholder and currently accepts nearly everything.
  - Minimal status/error handling flow.
- Validation quality
  - No schema-aware checks (table/column existence, allowed SQL surface).
  - No query safety policy beyond simple flow.
- Observability
  - No structured logs, metrics, or trace-level visibility across stages.
- Reliability
  - No retry/timeouts/backoff strategy around LLM calls.
  - Limited edge-case handling for malformed SQL and empty/invalid result context.
- Efficiency
  - No explicit optimization of prompt size, output constraints, or execution path.
- Documentation deliverables
  - `CHECKLIST.md` not filled.
  - `SOLUTION_NOTES.md` not present.

## What needs to be done
- Implement token counting from OpenRouter response usage fields.
- Implement strict SQL validation for analytics use-case:
  - SELECT-only policy.
  - Single statement.
  - No write/DDL/pragma/attach/transaction commands.
  - Optional whitelist of allowed table(s).
- Improve pipeline error handling and deterministic statuses.
- Add observability primitives (logging + timing + minimal per-stage metrics).
- Add quality checks for SQL/result/answer consistency.
- Add targeted tests for new validation and token counting behavior (without changing public tests).
- Run benchmarks and report before/after in documentation.
- Complete `CHECKLIST.md` and create `SOLUTION_NOTES.md`.
