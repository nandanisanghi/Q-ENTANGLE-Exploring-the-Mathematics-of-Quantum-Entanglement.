# Q-ENTANGLE — Multipartite Entanglement Laboratory

Q-ENTANGLE is a research platform for **generating, analysing, classifying, discovering and verifying multipartite entangled quantum states** by exact classical simulation. Every number shown in the UI is computed by the backend from stored data; nothing is pre-filled or mocked.

> **Scope statement.** Everything runs as classical simulation on your machine. Q-ENTANGLE never contacts quantum hardware, never claims quantum speedup, and never claims novelty. A discovery candidate that matches nothing in the reference catalogue is labelled a *potentially unexplored candidate* — a statement about the catalogue and the implemented tests, not about the literature.

## Features

| Module | What it does |
|---|---|
| **A · State generation** | 16 families: basis, product, Bell, GHZ, W, Dicke, cluster (linear/ring), graph (named or explicit), AME(5,2), hypergraph, stabilizer (generators or seeded random Clifford), Haar-random, parameterised ansatz, permutation-symmetric, custom amplitudes, custom circuits. Validation of dimension, normalisation and density-matrix positivity; seeds and full provenance stored. |
| **B · Entanglement analysis** | Von Neumann / linear entropy, purity, Schmidt decomposition, negativity and log-negativity, Wootters concurrence, mutual information, quantum Fisher information, reduced density matrices — each with definition, formula, assumptions, method, tolerance and limitations. |
| **C · Multipartite structure** | Full bipartition scan, k-uniformity / AME test, GME test (pure states), product-block factorisation, three-tangle and n-tangle, geometric measure (upper bound), permutation-symmetry group, MPS bond dimensions, stabilizer analysis (generators, stabilizer Rényi entropy M₂, LC-equivalent graph). |
| **D · Equivalence & classification** | Equality, LU, LU up to qubit permutation, SLOCC (Dür–Vidal–Cirac for 3 qubits; Schmidt-rank obstructions in general) and local-Clifford equivalence (Van den Nest–Dehaene–De Moor, GF(2)) with checked certificates; classification against a cited catalogue using the strict status vocabulary `proven_equivalent · proven_inequivalent · numerically_consistent · potentially_equivalent · unknown`. |
| **E · Discovery engine** | Five strategies (random brickwork circuits, graph states, hypergraph states, symmetric superpositions, variational optimisation with L-BFGS-B/BFGS or an evolution strategy). Candidates are validated, GME-filtered, deduplicated by proof of equivalence, classified, probed for noise robustness and teleportation usefulness, and ranked by an exposed, re-weightable multi-objective score. Background jobs with progress, stop and timeout. |
| **F · Computational experiments** | Assisted teleportation (exact optimal correction from the magic-basis fully entangled fraction; optional shot sampling and noise), 1D-cluster MBQC with byproduct tracking on every branch, state transformations (Nielsen majorization / Vidal probability, SLOCC feasibility, graph-state local complementation and Pauli measurements, preparation-circuit checks). |
| **Verification engine** | Independent re-checks: SymPy exact arithmetic, loop-based partial traces, Qiskit circuit simulation and Pauli expectation values, optional QuTiP, analytic GF(2) cut-rank. Status vocabulary `verified_analytically · verified_numerically · partially_verified · failed_verification · not_yet_verified`. |
| **Noise lab** | Six Kraus channels; sweeps of fidelity, purity, entropies, negativity on all cuts, a GME fidelity witness and optional teleportation fidelity. |
| **Experiment management** | Save, search, compare (with reproducibility check), duplicate (re-run), export JSON/CSV/Markdown, delete. |
| **Benchmarks** | 85 rows reproducing analytic and literature values (74 match, 0 mismatch, 11 computed without a baseline in full mode). See [docs/benchmark_results.md](docs/benchmark_results.md). |
| **Literature tracking** | Per-candidate references and researcher assessments; the status `researcher_assessed_novel_candidate` is refused unless references **and** a mathematical assessment are recorded. |

The web UI has eleven pages: Research Dashboard, State Laboratory, Entanglement Explorer, Discovery Studio, State Classification, Computational Experiments, Noise Laboratory, Verification Center, Research Repository, Benchmarks and Settings.

## Repository layout

```
q-entangle/
├── backend/                     FastAPI + scientific core (Python 3.12)
│   ├── app/
│   │   ├── api/routes.py        REST API (all endpoints under /api)
│   │   ├── core/                settings, errors, resource limits, logging, serialisation
│   │   ├── database/            SQLAlchemy session, compressed .npz array storage
│   │   ├── models/entities.py   ORM models (9 tables)
│   │   ├── schemas/requests.py  Pydantic request models
│   │   ├── services/            state, analysis, discovery, verification, experiment, settings
│   │   ├── workers/jobs.py      thread-pool job manager (cancel + timeout)
│   │   └── quantum/             core · gf2 · stabilizer · state_generation · entanglement ·
│   │                            multipartite · classification · discovery · experiments ·
│   │                            noise · verification · benchmarks · tensor_network · qiskit_bridge
│   ├── migrations/              Alembic (0001_initial_schema)
│   ├── tests/                   pytest (81 tests)
│   ├── Dockerfile
│   ├── requirements.txt, requirements-optional.txt (QuTiP, quimb)
│   └── pyproject.toml           pytest, ruff, mypy configuration
├── frontend/                    React 18 + Vite + TypeScript + Tailwind v4
│   ├── src/features/<page>/     one folder per page
│   ├── src/components/          UI kit, science widgets, circuit diagram, 3D plot
│   ├── src/test/                Vitest + Testing Library
│   ├── Dockerfile, nginx.conf
├── docs/                        architecture, science, methods, API, schema, benchmarks, guides
├── scripts/run_benchmarks.py    regenerates docs/benchmark_results.md
├── docker-compose.yml           PostgreSQL + backend + nginx frontend
├── .env.example
└── .github/workflows/ci.yml     ruff, mypy, pytest (SQLite + PostgreSQL), vitest, build, docker build
```

## Installation

Requirements: Python 3.12, Node.js 20+.

```bash
# backend
cd backend
python -m venv .venv
. .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-optional.txt   # optional: QuTiP and quimb cross-checks

# frontend
cd ../frontend
npm ci
```

## Running

**Development (two processes, hot reload):**

```bash
cd backend && uvicorn app.main:app --reload --port 8000     # API on :8000, migrations run at startup
cd frontend && npm run dev                                   # UI on :5173, proxies /api to :8000
```

Set `VITE_API_TARGET` if the API runs elsewhere.

**Single process:** `npm run build` in `frontend/`, then start the backend. When `frontend/dist` exists the backend serves the UI as well (override with `QE_FRONTEND_DIST`).

**Docker (PostgreSQL):**

```bash
cp .env.example .env        # set POSTGRES_PASSWORD
docker compose up --build   # UI + API on http://localhost:8080
```

Interactive API docs: `http://localhost:8000/docs` (OpenAPI).

## Testing and quality checks

```bash
cd backend
pytest -q                 # 81 tests
ruff check .
mypy app
python ../scripts/run_benchmarks.py          # full benchmark suite -> docs/benchmark_results.md
python ../scripts/run_benchmarks.py --fast

cd ../frontend
npm run typecheck
npm test                  # Vitest
npm run build
```

## Configuration

All backend settings use the `QE_` prefix (see [.env.example](.env.example)): database URL, array storage directory, resource limits (`QE_MAX_QUBITS_STATEVECTOR=14`, `QE_MAX_QUBITS_DENSITY=8`, `QE_MEMORY_BUDGET_MB=512`), job timeout, worker threads, numerical tolerance (`1e-9`) and the separation factor (`1e3`) used to call an invariant difference *proven*. Several limits can also be changed at runtime on the Settings page.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Scientific foundations](docs/SCIENTIFIC_FOUNDATIONS.md)
- [Mathematical methods](docs/MATHEMATICAL_METHODS.md)
- [API](docs/API.md)
- [Database schema](docs/DATABASE_SCHEMA.md)
- [Benchmarking](docs/BENCHMARKING.md) · [latest results](docs/benchmark_results.md)
- [Experiment guide](docs/EXPERIMENT_GUIDE.md)
- [Research limitations](docs/RESEARCH_LIMITATIONS.md)
- [Development roadmap](docs/DEVELOPMENT_ROADMAP.md)

## Conventions

- **Qubit order is big-endian:** qubit 0 is the most significant bit of the basis index, so |q₀q₁…qₙ₋₁⟩. Qiskit output (little-endian) is converted explicitly.
- All amplitudes are `complex128`. The default tolerance is `1e-9`. An invariant difference counts as a *proof* of inequivalence only when it exceeds `separation_factor × tolerance`.
