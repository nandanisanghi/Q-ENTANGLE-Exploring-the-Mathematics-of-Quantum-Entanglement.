# Database schema

SQLAlchemy 2 models in `backend/app/models/entities.py`; migration `backend/migrations/versions/0001_initial_schema.py`. SQLite (WAL mode, foreign keys on) in development, PostgreSQL in production. Primary keys are 32-character hex UUIDs. JSON columns use the generic `JSON` type (JSONB-compatible on PostgreSQL). Timestamps are timezone-aware UTC.

State vectors are **not** stored in the database. They are written as compressed `.npz` files under `QE_STORAGE_DIR`; the row keeps the path (`state_data_reference`) and a SHA-256 `checksum`, verified on every load.

```
quantum_states 1──* entanglement_analyses
       │ 1
       ├──* noise_experiments *──1 experiments
       ├──0..1 experiments.input_state_id
       ├──0..1 discovery_candidates.state_id ──* 1 discovery_jobs
       └──* verification_reports
discovery_candidates 1──* literature_references
discovery_candidates 1──* verification_reports
experiments 1──* verification_reports
app_settings (key/value)
```

## `quantum_states`

| column | type | notes |
|---|---|---|
| id | str(32) PK | |
| name | str(200) | |
| family | str(64), indexed | ghz, w, dicke, graph, circuit_exploration, … |
| qubit_count | int, indexed | |
| state_type | str(16) | `pure` |
| state_data_reference | str(500) | path of the `.npz` file |
| checksum | str(64) | SHA-256 of the complex128 bytes |
| generation_method | str(64) | analytic, circuit, optimisation, … |
| generation_parameters | JSON | full parameters for exact regeneration |
| random_seed | int? | |
| circuit | JSON? | preparation circuit when known |
| structure | JSON | e.g. graph edges, hyperedges, generators |
| exact | JSON? | closed-form data used by symbolic verification |
| source | str(32), indexed | `lab`, `upload`, `discovery` |
| signature_summary | JSON? | min/mean/max entropy, GME flag (for listing without recomputation) |
| created_at | datetime, indexed | |

## `entanglement_analyses`

Log of every metric computed through `/analysis/entanglement`: `state_id` FK (cascade), `metric_name`, `subsystem_partition` JSON, `result` JSON (the full MetricResult), `numerical_tolerance`, `method`, `created_at`.

## `discovery_jobs`

`id, name, configuration` JSON (the full request), `status` (`queued, running, completed, failed, cancelled, timeout, interrupted`), `progress` 0–1, `message, summary` JSON (counts, runtime, weights, score definitions), `error_message, created_at, started_at, completed_at`.

## `discovery_candidates`

| column | notes |
|---|---|
| job_id | FK → discovery_jobs (cascade) |
| state_id | FK → quantum_states (set null). Only accepted candidates are stored as states; rejected candidates keep full provenance in `candidate_metadata` and can be regenerated from strategy, parameters and seed. |
| index | evaluation order within the job |
| strategy | circuit, graph, hypergraph, symmetry, optimization |
| accepted, rejection_reason | e.g. `duplicate of candidate #2 (proven_equivalent via lu_up_to_permutation)` or `not genuinely multipartite entangled (product blocks …)` |
| candidate_metadata | JSON: provenance, signature, classification evidence, preparation, robustness, usefulness |
| ranking_metrics | JSON: component scores |
| weighted_score | float |
| classification_status | `known, approximately_known, unresolved, potentially_unexplored_candidate, rejected` |
| verification_status | verification vocabulary |
| novelty_assessment | JSON: researcher status, assessment text, literature scope, reviewer, timestamp |

## `verification_reports`

One row per check. `run_id` groups the checks of one verification run. Nullable FKs to `candidate_id`, `state_id`, `experiment_id` (cascade). Columns `claim, definition, method, evidence` JSON, `result` (indexed), `tolerance`, `limitations` JSON, `created_at`.

## `experiments`

`name, experiment_type` (teleportation, mbqc, transformation, noise, benchmark; indexed), `configuration` JSON (the request, enough to re-run), `input_state_id` FK (set null), `num_qubits, results` JSON, `verification_status, software_version, random_seed, runtime` (seconds), `notes, created_at`.

## `noise_experiments`

Denormalised view of noise sweeps for per-state queries: `experiment_id` FK, `state_id` FK, `noise_model, noise_parameters` JSON, `results` JSON.

## `literature_references`

`candidate_id` FK (cascade), `citation, identifier` (DOI / arXiv), `notes, reviewer, relevance` (`related, same_state, same_family, different, inconclusive`), `created_at`.

## `app_settings`

`key` PK, `value` JSON. Runtime overrides of editable settings (validated against type and range in `settings_service.EDITABLE`).

## Migrations

```bash
cd backend
alembic upgrade head                       # applied automatically at startup by default
alembic revision --autogenerate -m "..."   # after changing models
```

`render_as_batch=True` is enabled so ALTER-style migrations work on SQLite.
