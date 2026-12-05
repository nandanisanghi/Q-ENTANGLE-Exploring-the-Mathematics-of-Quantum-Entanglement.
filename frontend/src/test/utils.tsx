import type { ReactElement } from "react";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { vi } from "vitest";

export type Handler = (url: string, init?: RequestInit) => unknown;

/** Mock fetch: route table keyed by "METHOD path-prefix"; longest matching prefix wins. */
export function mockApi(routes: Record<string, unknown | Handler>) {
  const calls: { method: string; url: string; body: unknown }[] = [];
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, url, body });
    const key = Object.keys(routes)
      .filter((k) => {
        const [m, p] = k.split(" ");
        return m === method && url.startsWith(p);
      })
      .sort((a, b) => b.length - a.length)[0];
    if (!key) return new Response(JSON.stringify({ error: "not_found", message: `no mock for ${method} ${url}` }), { status: 404, headers: { "content-type": "application/json" } });
    const v = routes[key];
    const out = typeof v === "function" ? (v as Handler)(url, init) : v;
    if (out instanceof Response) return out;
    return new Response(JSON.stringify(out), { status: 200, headers: { "content-type": "application/json" } });
  });
  vi.stubGlobal("fetch", fn);
  return calls;
}

export function renderWithProviders(ui: ReactElement, route = "/") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

export const META = {
  version: "0.1.0",
  families: ["ghz", "w", "dicke", "cluster"],
  gates: ["h", "cx"],
  noise_channels: { depolarizing: "rho -> (1-p) rho + p I/2" },
  discovery_strategies: ["circuit", "graph", "hypergraph", "symmetry", "optimization"],
  default_weights: {},
  score_definitions: {},
  catalogue: [],
  limits: { max_qubits_statevector: 14, max_qubits_density: 8, memory_budget_mb: 512, max_discovery_qubits: 8 },
  tolerance: 1e-9,
  independent_libraries: { qiskit: "1.2", quimb: false, qutip: null },
  memory_estimates: [],
};

export const EMPTY_DASHBOARD = {
  total_states: 0,
  analyzed_states: 0,
  candidates_total: 0,
  verified_candidates: 0,
  unverified_candidates: 0,
  rejected_candidates: 0,
  experiment_count: 0,
  experiments_by_type: {},
  verification_checks: {},
  family_distribution: [],
  classification_distribution: [],
  entanglement_by_family: [],
  recent_experiments: [],
  recent_jobs: [],
  discovery_activity: [],
};

export const GHZ_STATE = {
  id: "s1",
  name: "GHZ_3",
  family: "ghz",
  qubit_count: 3,
  generation_method: "analytic",
  generation_parameters: {},
  random_seed: null,
  circuit: { num_qubits: 3, gates: [{ name: "h", qubits: [0] }, { name: "cx", qubits: [0, 1] }, { name: "cx", qubits: [1, 2] }] },
  structure: {},
  source: "lab",
  signature_summary: { mean_entropy: 1, max_entropy: 1, min_entropy: 1, genuinely_multipartite_entangled: true },
  created_at: "2026-01-01T00:00:00",
  checksum: "abc",
  vector: { real: [Math.SQRT1_2, 0, 0, 0, 0, 0, 0, Math.SQRT1_2], imag: [0, 0, 0, 0, 0, 0, 0, 0] },
  validation: { norm_squared: 1, normalized: true, dimension: 8, dimension_ok: true },
};
