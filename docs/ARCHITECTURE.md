# Architecture

## Overview

```
 Browser (React SPA)
   │  JSON over HTTP (/api/*)
   ▼
 FastAPI app (app/main.py, app/api/routes.py)
   │  request validation (Pydantic) · error mapping · access log
   ▼
 Services (app/services/*)          ── orchestration, persistence, serialisation
   │                 │
   │                 └─► JobManager (app/workers/jobs.py): thread pool, cancel events, deadlines
   ▼
 Scientific core (app/quantum/*)     ── pure functions on NumPy arrays, no I/O
   │
   ├─ SQLAlchemy 2 (SQLite dev / PostgreSQL prod) ── metadata, results, provenance
   └─ Array storage (compressed .npz + SHA-256)   ── state vectors
```

The scientific core does not depend on the web layer, so it can be imported and tested on its own (the benchmark script does exactly that).

## Backend layers

| Layer | Path | Responsibility |
|---|---|---|
| Configuration | `core/config.py` | `pydantic-settings` with `QE_` env prefix; runtime overrides from the `app_settings` table (`services/settings_service.py`). |
| Errors | `core/errors.py` | `QEError` hierarchy mapped to HTTP codes: `ValidationFailure` 422, `NumericalError` 422, `ResourceLimitExceeded` 413, `NotFound` 404, `Cancelled` 409. Responses are `{error, message, details}`. |
| Resource limits | `core/resources.py` | Memory estimates (16·2ⁿ bytes for vectors, 16·4ⁿ for density matrices), qubit caps and memory budget, all checked before allocation. |
| Serialisation | `core/serialize.py` | NumPy → JSON; complex numbers become `{real, imag}`; NaN becomes `null`; keys starting with `_` are internal and never sent. |
| Persistence | `database/`, `models/` | Session factory with SQLite pragmas (WAL, foreign keys); `.npz` vector storage with a checksum verified on every load. |
| Migrations | `migrations/` | Alembic, batch mode (SQLite-compatible), applied at startup when `QE_RUN_MIGRATIONS_ON_STARTUP=true`. |
| Services | `services/` | One module per domain. Services load states, call the scientific core, persist results and return JSON-ready dicts. |
| Jobs | `workers/jobs.py` | Discovery runs in a thread pool. Each job has a cancel `Event` and a deadline (`QE_JOB_TIMEOUT_SECONDS`). Jobs left `running` by a crash are marked `interrupted` at the next startup. |
| API | `api/routes.py` | Thin handlers: validate, delegate, return. |

## Scientific core (`app/quantum`)

| Module | Contents |
|---|---|
| `core.py` | Validation, normalisation, partial trace (reshape/einsum), Schmidt decomposition (SVD), partial transpose, bipartition enumeration, fidelities, permutations, Haar sampling. |
| `gf2.py` | Linear algebra over GF(2): RREF, rank, null space, inverse. |
| `stabilizer.py` | Pauli algebra, Walsh–Hadamard Pauli spectrum, stabilizer Rényi entropy, stabilizer groups, tableau → graph reduction, cut-rank, local complementation, LC-equivalence with certificates, LC-class enumeration. |
| `state_generation/` | Circuit model and simulator (`circuits.py`), state families (`families.py`). |
| `entanglement/measures.py` | Scalar measures plus `MetricResult` wrappers carrying definition, formula, assumptions, interpretation, limitations, method and tolerance. |
| `multipartite/analyzer.py` | Bipartition profiles, tangles, symmetry, factorisation, geometric measure, pairwise analysis, MPS bond dimensions, the full *entanglement signature*. |
| `classification/` | Cited catalogue and equivalence tests (`compare_states`, `classify_against_catalogue`). |
| `discovery/` | Strategies (generators of candidate states) and the engine (evaluation, dedupe, scoring). |
| `experiments/` | Teleportation, MBQC, transformations. |
| `noise/channels.py` | Kraus channels, noise sweeps, GME fidelity witness. |
| `verification/verifier.py` | Independent re-checks producing structured evidence. |
| `tensor_network.py` | MPS simulator with SWAP routing (optional quimb cross-check). |
| `qiskit_bridge.py` | Conversion to Qiskit, bit-order correction, generic preparation cost. |
| `benchmarks/suite.py` | Benchmark rows and the Markdown report. |

## Frontend

React 18 + TypeScript + Vite; Tailwind v4 theme (navy `lab-*`, cyan, violet, plus `ok`/`warn`/`bad` status colours); shadcn-style primitives built on Radix Slot/Tabs.

- **Data:** TanStack Query. Every view reads from the API client in `src/services/api.ts`, and there is no client-side fake data. Running jobs are polled (1 s) and polling stops automatically when a job finishes.
- **Visualisation:** Recharts (bar/line/pie), a custom `MatrixHeatmap`, React Flow circuit diagrams and Plotly 3D surfaces (lazy-loaded, so the ~4.7 MB Plotly bundle is fetched only when the density-matrix tab opens).
- **Mathematics:** KaTeX renders the `formula` field each metric returns.
- **Structure:** `src/features/<page>/` per page; shared widgets in `src/components/science.tsx` (status badges, empty/error states, state picker, KV tables, JSON viewer).

## Request lifecycle (example: classify a state)

1. The UI posts `{"state_id": …}` to `/api/analysis/classify`.
2. `analysis_service.classify` loads the vector (checksum verified) and enforces resource limits.
3. `classification.equivalence.classify_against_catalogue` generates each catalogue reference with the same qubit count, runs `compare_states` (equality → LU → LU+permutation → SLOCC → LC), and collects evidence objects.
4. The service persists nothing for classification (it is a pure query) and returns the verdict, per-reference statuses and evidence.
5. The UI renders status badges, evidence and limitations.

## Deployment

`docker-compose.yml` runs PostgreSQL 16, the backend (uvicorn, non-root user, health check) and nginx serving the built SPA and proxying `/api` with a 900 s read timeout for long synchronous requests. Arrays live on a named volume.
