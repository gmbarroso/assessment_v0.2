# Clean Architecture Target (for this assignment)

## Proposed layers

## 1) Domain (`src/domain/`)
- Pure business rules and entities.
- No dependency on OpenRouter, SQLite, or framework details.

Suggested modules:
- `src/domain/entities.py` (request/response domain objects if needed)
- `src/domain/policies.py` (SQL safety policy and validation rules)
- `src/domain/errors.py` (domain-level error types)

## 2) Application (`src/application/`)
- Orchestrates use-cases and pipeline flow.
- Depends only on domain interfaces/ports.

Suggested modules:
- `src/application/use_cases/run_analytics_pipeline.py`
- `src/application/services/sql_validation_service.py`
- `src/application/services/answer_quality_service.py`

## 3) Ports / Interfaces (`src/ports/`)
- Contracts for external dependencies.

Suggested modules:
- `src/ports/llm_port.py`
- `src/ports/database_port.py`
- `src/ports/observability_port.py`

## 4) Infrastructure (`src/infrastructure/`)
- Concrete adapters for provider/DB/logging.

Suggested modules:
- `src/infrastructure/llm/openrouter_client.py`
- `src/infrastructure/db/sqlite_executor.py`
- `src/infrastructure/observability/logging_metrics.py`

## 5) Entrypoints / Facade
- Keep compatibility with current evaluator contract.

Suggested modules:
- `src/pipeline.py` (facade, thin adapter to application use-case)
- `src/types.py` (preserved output contract)

## Non-negotiable design constraints
- Preserve `PipelineOutput`/stage output schema compatibility.
- Keep public API shape of `AnalyticsPipeline.run()`.
- Keep implementation incremental (safe refactor, no big-bang rewrite).
- Use dependency injection to swap adapters in tests.

## Refactor strategy (incremental)
1. Introduce interfaces + adapters while preserving existing behavior.
2. Move SQL validation logic into dedicated service.
3. Move execution + observability concerns into infrastructure adapters.
4. Keep `src/pipeline.py` as compatibility facade.
5. Add tests at each step; avoid broad unverified rewrites.
