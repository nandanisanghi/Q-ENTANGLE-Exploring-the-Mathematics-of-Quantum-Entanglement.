import { describe, expect, it } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import App from "@/App";
import { EMPTY_DASHBOARD, GHZ_STATE, META, mockApi, renderWithProviders } from "./utils";

const base = {
  "GET /api/health": { status: "ok", version: "0.1.0" },
  "GET /api/meta": META,
  "GET /api/dashboard": EMPTY_DASHBOARD,
  "GET /api/states": { total: 0, items: [] },
};

describe("navigation", () => {
  it("renders every navigation entry and switches pages", async () => {
    mockApi(base);
    renderWithProviders(<App />);
    const nav = screen.getByRole("navigation", { name: /main navigation/i });
    for (const label of ["Research Dashboard", "State Laboratory", "Entanglement Explorer", "Discovery Studio", "State Classification", "Computational Experiments", "Noise Laboratory", "Verification Center", "Research Repository", "Benchmarks", "Settings"]) {
      expect(within(nav).getByText(label)).toBeInTheDocument();
    }
    fireEvent.click(within(nav).getByText("State Laboratory"));
    expect(await screen.findByRole("heading", { name: "State Laboratory" })).toBeInTheDocument();
    expect(await screen.findByText(/backend online/i)).toBeInTheDocument();
  });
});

describe("empty and error states", () => {
  it("dashboard shows an explicit empty state when no data exists", async () => {
    mockApi(base);
    renderWithProviders(<App />);
    expect(await screen.findByText("No research data yet")).toBeInTheDocument();
  });

  it("surfaces API errors with code and message", async () => {
    mockApi({ ...base, "GET /api/dashboard": () => new Response(JSON.stringify({ error: "internal_error", message: "database unavailable" }), { status: 500, headers: { "content-type": "application/json" } }) });
    renderWithProviders(<App />);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("database unavailable");
    expect(alert).toHaveTextContent("500");
  });
});

describe("state generation workflow", () => {
  it("posts the generation request and shows the stored state", async () => {
    let stored = false;
    const calls = mockApi({
      ...base,
      "GET /api/states": () => (stored ? { total: 1, items: [GHZ_STATE] } : { total: 0, items: [] }),
      "POST /api/states/generate": () => {
        stored = true;
        return GHZ_STATE;
      },
      "GET /api/states/s1": GHZ_STATE,
      "GET /api/states/s1/density-matrix": { matrix: { real: [[0.5]], imag: [[0]] }, checks: {} },
    });
    renderWithProviders(<App />, "/states");
    fireEvent.click(await screen.findByRole("button", { name: "Generate state" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.url.includes("/api/states/generate"))).toBe(true));
    const req = calls.find((c) => c.url.includes("/generate"))!.body as Record<string, unknown>;
    expect(req.family).toBe("ghz");
    expect(req.num_qubits).toBe(3);
    expect(req.seed).toBe(1234);
    const inspector = await screen.findByTestId("state-inspector");
    expect(within(inspector).getByText("|000⟩")).toBeInTheDocument();
    expect(within(inspector).getByText("|111⟩")).toBeInTheDocument();
  });
});

describe("analysis display", () => {
  it("shows metric definitions, formulas and values from the API", async () => {
    mockApi({
      ...base,
      "GET /api/states": { total: 1, items: [GHZ_STATE] },
      "GET /api/states/s1": GHZ_STATE,
      "POST /api/analysis/bipartitions": { bipartitions: [], pairwise: { concurrence: [[0]], mutual_information: [[0]], single_qubit_entropy: [1] }, heatmap_note: "" },
      "GET /api/states/s1/signature": { signature: {} },
      "POST /api/analysis/entanglement": {
        state_id: "s1",
        num_qubits: 3,
        subsystem: [0],
        runtime_seconds: 0.001,
        metrics: {
          von_neumann_entropy: {
            metric: "von_neumann_entropy",
            value: 1,
            definition: "Von Neumann entropy of the reduced state",
            formula: "S(\\rho_A)",
            assumptions: [],
            interpretation: "1 ebit across the cut",
            limitations: [],
            method: "SVD",
            tolerance: 1e-9,
            subsystem: [0],
            extra: {},
          },
        },
      },
    });
    renderWithProviders(<App />, "/explorer?state=s1");
    fireEvent.click(await screen.findByRole("button", { name: "Analyse subsystem" }));
    const panel = await screen.findByTestId("metric-von_neumann_entropy");
    expect(panel).toHaveTextContent("Von Neumann entropy of the reduced state");
    expect(panel).toHaveTextContent("1 ebit across the cut");
    expect(panel).toHaveTextContent("method: SVD");
  });
});

describe("discovery configuration", () => {
  it("sends the configured search to the API", async () => {
    const calls = mockApi({
      ...base,
      "GET /api/discovery": [],
      "POST /api/discovery/start": { id: "j1", name: "discovery run", configuration: { num_qubits: 5, strategies: ["graph", "circuit"] }, status: "queued", progress: 0, message: null, summary: null, error_message: null, created_at: "", started_at: null, completed_at: null },
      "GET /api/discovery/j1": { id: "j1", name: "discovery run", configuration: { num_qubits: 5, strategies: ["graph", "circuit"] }, status: "completed", progress: 1, message: "completed", summary: null, error_message: null, created_at: "", started_at: null, completed_at: null },
      "GET /api/discovery/j1/candidates": [],
    });
    renderWithProviders(<App />, "/discovery");
    expect(await screen.findByText("No discovery jobs yet")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Qubits"), { target: { value: "5" } });
    fireEvent.change(screen.getByLabelText("Candidate budget"), { target: { value: "7" } });
    fireEvent.click(screen.getByRole("button", { name: "Start discovery" }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/api/discovery/start"))).toBe(true));
    const body = calls.find((c) => c.url.endsWith("/api/discovery/start"))!.body as Record<string, unknown>;
    expect(body).toMatchObject({ num_qubits: 5, budget: 7, strategies: ["graph", "circuit"], require_gme: true });
    expect(await screen.findByTestId("job-view")).toBeInTheDocument();
  });
});

describe("experiment execution", () => {
  it("runs an MBQC pattern and renders the branch table", async () => {
    const calls = mockApi({
      ...base,
      "POST /api/experiments/mbqc": {
        id: "e1",
        name: "MBQC 2-step",
        experiment_type: "mbqc",
        configuration: {},
        input_state_id: null,
        num_qubits: 3,
        software_version: "0.1.0",
        random_seed: null,
        runtime: 0.002,
        verification_status: "not_yet_verified",
        created_at: "",
        headline: {},
        results: {
          pattern: "1D cluster",
          all_branches_correct: true,
          average_output_fidelity: 1,
          minimum_branch_fidelity: 1,
          resources: { qubits: 3 },
          branches: [{ outcomes: "01", probability: 0.25, adapted_angles: [0.3, -0.5], final_byproduct: { x: 0, z: 1 }, fidelity: 1 }],
          limitations: [],
        },
      },
    });
    renderWithProviders(<App />, "/experiments");
    fireEvent.mouseDown(await screen.findByRole("tab", { name: "Measurement-based computation" }), { button: 0 });
    fireEvent.change(await screen.findByLabelText("Measurement angles"), { target: { value: "0.3, 0.5" } });
    fireEvent.click(screen.getByRole("button", { name: "Run MBQC pattern" }));
    const result = await screen.findByTestId("experiment-result");
    expect(within(result).getByText(/all 1 branches reproduce the target/)).toBeInTheDocument();
    expect(calls.find((c) => c.url.endsWith("/api/experiments/mbqc"))!.body).toMatchObject({ angles: [0.3, 0.5] });
  });
});
