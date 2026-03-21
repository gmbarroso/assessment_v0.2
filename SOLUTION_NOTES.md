# Solution Notes

## Executive summary
I treated this assignment as a production-hardening exercise rather than a prompt-tuning exercise.

The baseline already demonstrated the intended product shape: natural-language question in, SQL generation, SQL execution, answer out. The main issue was that several of the engineering controls required for a production-facing system were either missing or skeletal. I focused on closing those gaps first: safety, observability, deterministic failure handling, efficiency accounting, and codebase structure.

## What this project is about
This project is a backend analytics pipeline that translates natural-language questions into SQLite queries over a single table containing gaming and mental health survey data, executes those queries, and then synthesizes a human-readable answer from the returned rows.

In practical terms, the assignment is testing whether the system can behave like a production-quality analytics assistant:
- turn user questions into safe and accurate SQL,
- run reliably against a local SQLite dataset,
- explain results clearly,
- expose observability and efficiency data,
- and stay robust when prompts are invalid, ambiguous, or outside the schema.

## What I changed
- Implemented token accounting in the OpenRouter client so prompt, completion, and total token usage are tracked.
- Replaced placeholder SQL validation with a concrete safety policy for analytics-only queries.
- Added structured logging, request correlation, and lightweight pipeline metrics.
- Added deterministic quality guards for unanswerable prompts, empty answers, and schema-related SQL failures.
- Fixed the benchmark script to use the dataclass output contract correctly.
- Refactored the code into clean architecture layers:
  - domain: SQL safety policy
  - application: validation, answer quality, metrics, orchestration use case
  - ports: LLM and database interfaces
  - infrastructure: SQLite executor, logging adapter, LLM compatibility adapter
  - facade: compatibility-preserving `src/pipeline.py`
- Added focused unit tests for core behavior without depending on live LLM calls.

## Why I changed it
- The baseline did not fully satisfy the assignment hard requirements because token counting and robust SQL validation were still TODOs.
- Observability and failure handling were too weak for a production-readiness submission.
- The original orchestration concentrated too many responsibilities in one module, which is not a strong architecture signal for a senior or staff-level assessment.
- The refactor makes the system easier to extend, test, and defend from an engineering-judgment perspective.

## Architecture summary
The current implementation is organized so policy, orchestration, and infrastructure concerns are separated cleanly:

- Domain:
  - SQL safety and validation policy
- Application:
  - orchestration use case
  - validation service
  - answer quality service
  - metrics service
- Ports:
  - LLM client contract
  - database executor contract
- Infrastructure:
  - OpenRouter compatibility adapter
  - SQLite executor
  - structured pipeline logger
- Facade:
  - `src/pipeline.py` preserves the evaluator-facing API

This is a better fit for a Staff-level discussion because it makes tradeoffs explicit: the code is structured around operational concerns and future extensibility, not just around getting the happy path to work.

## Measured impact
### Verified locally in this environment
- Focused regression suite passes:
  - `python3 -m unittest tests/test_phase1_core.py tests/test_phase2_pipeline_observability.py tests/test_phase3_quality_efficiency.py`

### Engineering impact
- Safety: invalid and unsafe SQL is rejected deterministically.
- Reliability: stage exceptions no longer break the output contract.
- Operability: each run now has structured logs, request correlation, and recorded timings.
- Maintainability: orchestration logic is no longer coupled directly to infrastructure details.

### Benchmark status
Before/after end-to-end benchmark numbers were not measured in this environment because the full benchmark requires:
- the Kaggle dataset loaded into `data/`,
- installed runtime dependencies including `pandas`,
- and a valid `OPENROUTER_API_KEY`.

Once the environment is provisioned, run:

```bash
python3 -m pip install -r requirements.txt
python3 scripts/gaming_csv_to_db.py
python3 -m unittest discover -s tests -p "test_public.py"
python3 scripts/benchmark.py --runs 3
```

Recommended benchmark reporting format:
- baseline avg / p50 / p95 / success rate
- optimized avg / p50 / p95 / success rate
- average tokens per request
- average LLM calls per request

## Tradeoffs
- SQL validation is intentionally conservative. It reduces risk and improves explainability, but it may reject some complex yet valid analytical queries.
- Answer-quality fallback logic prioritizes deterministic behavior over stylistic richness when the LLM output is weak.
- Metrics are currently in-memory and request-local, which is appropriate for the assignment but not sufficient for a distributed production deployment.

## What I would defend in review
- I chose deterministic controls before chasing model cleverness. For an analytics system, safety and debuggability matter more than permissive SQL generation.
- I kept the external contract stable while refactoring internals. That reduces delivery risk and makes the changes easier to validate incrementally.
- I did not invent benchmark numbers. The correct engineering move is to separate completed code changes from measurements that still depend on environment setup.

## Next steps
- Add schema introspection and column-aware SQL validation.
- Add retry/backoff and provider timeout strategy for LLM calls.
- Export metrics to a real monitoring backend.
- Add semantic validation for aggregate questions versus returned result shape.
- Implement optional multi-turn follow-up support if desired.
