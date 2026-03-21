# Clean Architecture Implementation

## Implemented layers

## 1) Domain (`src/domain/`)
- Pure business rules and entities.
- No dependency on OpenRouter, SQLite, or framework details.

Implemented modules:
- `src/domain/sql_policy.py` (SQL safety policy and validation rules)

## 2) Application (`src/application/`)
- Orchestrates use-cases and pipeline flow.
- Depends only on domain interfaces/ports.

Implemented modules:
- `src/application/use_cases/run_analytics_pipeline.py`
- `src/application/services/sql_validation_service.py`
- `src/application/services/answer_quality_service.py`
- `src/application/services/pipeline_metrics_service.py`

## 3) Ports / Interfaces (`src/ports/`)
- Contracts for external dependencies.

Implemented modules:
- `src/ports/llm_port.py`
- `src/ports/database_port.py`

## 4) Infrastructure (`src/infrastructure/`)
- Concrete adapters for provider/DB/logging.

Implemented modules:
- `src/infrastructure/llm/openrouter_client.py`
- `src/infrastructure/database/sqlite_executor.py`
- `src/infrastructure/observability/pipeline_logger.py`

## 5) Entrypoints / Facade
- Keep compatibility with current evaluator contract.

Implemented modules:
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

## Why this structure is appropriate for the assessment
- It demonstrates that the system can evolve without breaking the evaluation contract.
- It separates policy decisions from adapter details, which makes review and testing easier.
- It shows operational thinking: observability, safety, and deterministic orchestration are first-class concerns rather than afterthoughts.
