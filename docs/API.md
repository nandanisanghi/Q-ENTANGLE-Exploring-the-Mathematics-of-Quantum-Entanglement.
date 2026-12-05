# REST API

Base path `/api`. JSON in and out. The interactive OpenAPI documentation is served at `/docs` (Swagger UI) and `/openapi.json`.

## Conventions

- **Complex numbers** are `{"real": …, "imag": …}`; vectors are `{"real": [...], "imag": [...]}`; matrices are `{"real": [[...]], "imag": [[...]]}`.
- **Amplitude input** uses `[[re, im], …]` in big-endian order (qubit 0 = most significant bit).
- **NaN / ∞** are serialised as `null`.
- **Errors** look like `{"error": "<code>", "message": "...", "details": {...}}`:

| HTTP | code | Meaning |
|---|---|---|
| 404 | `not_found` | unknown id |
| 409 | `cancelled` | job was cancelled |
| 413 | `resource_limit_exceeded` | qubit / memory limit (details give the estimate and the limit) |
| 422 | `invalid_request` | request body failed schema validation (Pydantic error list in `details`) |
| 422 | `validation_failed` | semantically invalid input (e.g. non-commuting generators, unknown vertex) |
| 422 | `numerical_error` | e.g. a significantly negative eigenvalue, checksum mismatch |
| 422 | `unsupported` | operation outside the implemented scope |
| 500 | `internal_error` | unexpected exception (logged with traceback) |

## Meta

| Method | Path | Description |
|---|---|---|
| GET | `/health` | `{status, version, database}` |
| GET | `/meta` | families, gates, noise channels, strategies, default weights and score definitions, catalogue, limits, tolerance, installed independent libraries, memory estimates |
| GET | `/dashboard` | aggregate statistics for the dashboard (all computed from the database) |
| GET | `/catalogue` | reference catalogue with citations |
| GET / PUT | `/settings` | effective settings and the editable keys; PUT takes a partial `{key: value}` object, validated against type and range |

## States

| Method | Path | Body / query | Description |
|---|---|---|---|
| POST | `/states/generate` | `{family, num_qubits?, params, seed?, name?, save=true}` | Generate (and by default store) a state. Returns the state with its vector for n ≤ 10. |
| POST | `/states/upload` | `{amplitudes? \| circuit?, normalize=false, name?}` | Exactly one of amplitudes or circuit. |
| GET | `/states` | `q, family, source, qubits, limit≤500, offset` | `{total, items}` |
| GET | `/states/{id}` | | state plus `validation` (norm, dimension) and its vector for n ≤ 12 |
| DELETE | `/states/{id}` | | removes the row and its array file |
| GET | `/states/{id}/density-matrix` | `subsystem=0,1` | ρ or ρ_A (≤ 6 qubits) with Hermiticity / trace / positivity checks |
| GET | `/states/{id}/signature` | `geometric=true` | full multipartite entanglement signature |
| GET | `/states/{id}/analyses` | | stored analysis log |

`params` by family: `basis {bitstring}`, `bell {variant: phi+|phi-|psi+|psi-}`, `dicke {k}`, `cluster {topology: linear|ring}`, `graph {topology | edges}`, `hypergraph {hyperedges}`, `stabilizer {generators?}`, `product {angles?}`, `parameterized {layers, connectivity, params?}`, `symmetric {coefficients}`, `custom {amplitudes, normalize}`, `circuit {circuit}`.

Circuit JSON: `{"num_qubits": 3, "gates": [{"name": "h", "qubits": [0]}, {"name": "ry", "qubits": [2], "params": [0.7]}, {"name": "cx", "qubits": [0, 1]}]}`. `GET /meta` lists the supported gates.

## Analysis and classification

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/analysis/entanglement` | `{state_id, subsystem?, subsystem_b?, metrics?}` | `metrics: {name: MetricResult}`; each metric has `value, definition, formula (LaTeX), assumptions, interpretation, limitations, method, tolerance, subsystem, extra` |
| POST | `/analysis/bipartitions` | `{state_id}` | every cut (entropy, Schmidt rank and spectrum, purity, linear entropy, negativity, log-negativity) and pairwise concurrence / mutual-information matrices |
| POST | `/analysis/equivalence` | `{state_a, state_b, allow_permutations=true, lu_optimization=true}` | per relation (`equality, lu, lu_up_to_permutation, slocc, lc`): `status, summary, evidence[]`, plus `overall_status, overall_relation, limitations` |
| POST | `/analysis/classify` | `{state_id}` | `verdict, novelty_status, novelty_note, slocc_class, comparisons[], approximate_matches[]` |
| POST | `/analysis/tensor-network` | `{circuit, max_bond=64, cutoff=1e-12}` | MPS simulation (bond dimensions, discarded weight), `dense_cross_check_fidelity` when the dense simulation fits in memory, circuit metrics, `quimb_available` |

## Discovery

| Method | Path | Description |
|---|---|---|
| POST | `/discovery/start` | `{name, num_qubits 2..8, strategies[], budget 1..500, seed, max_depth, max_preparation_depth?, require_gme=true, weights?, noise_probe?, strategy_options?}`. Returns the job (status `queued`). |
| GET | `/discovery` | list jobs |
| GET | `/discovery/{id}` | job with progress, message, summary (weights and score definitions) |
| POST | `/discovery/{id}/stop` | request cancellation |
| GET | `/discovery/{id}/candidates` | `include_rejected=true, sort=score\|index` |
| POST | `/discovery/{id}/rerank` | `{weights}`: recomputes weighted scores and returns the candidates |
| POST | `/discovery/{id}/export` | `format=json\|csv` (file download) |
| DELETE | `/discovery/{id}` | only when the job is not running |
| GET | `/candidates/{id}` | full record: metadata (signature, classification evidence, preparation, robustness), ranking metrics, references |
| POST | `/candidates/{id}/references` | `{citation, identifier?, notes?, reviewer?, relevance}` |
| POST | `/candidates/{id}/novelty` | `{status, mathematical_assessment?, literature_scope?, reviewer?}`. `researcher_assessed_novel_candidate` requires recorded references **and** an assessment (otherwise 422). |

`strategy_options.optimization`: `{objective: {type: k_uniform|max_entanglement|entropy_profile|schmidt_ranks, k?, targets?, symmetry?}, method: lbfgs|evolutionary, layers, connectivity, max_iterations}`.

## Verification

| Method | Path | Description |
|---|---|---|
| POST | `/verification/run` | exactly one of `{state_id}`, `{candidate_id}`, `{experiment_id}`; returns `{run_id, overall, checks[], counts}` |
| GET | `/verification/reports` | `result=<status>` filter |
| GET | `/verification/queue` | accepted candidates not yet verified |
| GET | `/verification/summary` | counts per result, number of runs, queue length |

Each check has `claim, definition, method, evidence, tolerance, result, limitations`.

## Experiments

| Method | Path | Body |
|---|---|---|
| POST | `/experiments/teleportation` | `{state_id, sender, receiver, noise?, shots=0, seed?, inputs?, assistant_bases?, compare_bell=true}` |
| POST | `/experiments/mbqc` | `{angles[] \| target_unitary, input_state?, noise?}` |
| POST | `/experiments/transformation` | `{kind: majorization\|slocc\|graph\|preparation, source_state_id?, target_state_id?, cut?, num_qubits?, edges?, ops?, circuit?}`. Graph ops: `{"op": "lc"\|"measure_z"\|"measure_y", "vertex": v}` |
| POST | `/noise/analyze` | `{state_id, channel, strengths? \| p_min, p_max, steps, qubits?, cut?, teleport_pair?}` |
| POST | `/benchmarks/run` | `{fast=true}` |
| GET | `/experiments` | `q, type` filters |
| GET | `/experiments/{id}` | full record including results |
| POST | `/experiments/compare` | `{ids: [...]}`: metric table, configuration differences, reproducibility flag |
| POST | `/experiments/{id}/duplicate` | re-runs the stored configuration as a new experiment |
| POST | `/experiments/{id}/export` | `format=json\|csv\|markdown` (markdown for benchmarks) |
| DELETE | `/experiments/{id}` | |

All experiment responses share the envelope `{id, name, experiment_type, configuration, input_state_id, num_qubits, software_version, random_seed, runtime, verification_status, created_at, headline, results}`.

## Example

```bash
curl -s -X POST localhost:8000/api/states/generate -H 'content-type: application/json' \
     -d '{"family": "w", "num_qubits": 3}' | jq .id
curl -s -X POST localhost:8000/api/experiments/teleportation -H 'content-type: application/json' \
     -d '{"state_id": "<id>", "sender": 0, "receiver": 1}' | jq .headline
# {"average_fidelity": 0.8888888888888888, "classical_limit": 0.6666666666666666}
```
