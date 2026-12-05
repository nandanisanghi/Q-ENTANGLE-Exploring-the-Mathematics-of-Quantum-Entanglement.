import { lazy, Suspense, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Trash2 } from "lucide-react";
import { api } from "@/services/api";
import type { QState } from "@/types/api";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Checkbox, Field, Input, Select, Table, Tabs, TabsContent, TabsList, TabsTrigger, Td, Textarea, Th } from "@/components/ui";
import { EmptyState, ErrorBox, KV, Loading, MatrixHeatmap, SectionTitle, useStates } from "@/components/science";
import { CircuitDiagram } from "@/components/CircuitDiagram";
import { fmt, shortId } from "@/lib/utils";

const Plot3D = lazy(() => import("@/components/Plot3D"));

const FAMILY_INFO: Record<string, string> = {
  basis: "Computational basis state |b⟩",
  product: "Product of single-qubit states (random with seed, or explicit angles)",
  bell: "Two-qubit Bell state",
  ghz: "(|0…0⟩ + |1…1⟩)/√2",
  w: "Uniform superposition of single excitations",
  dicke: "Symmetric state with k excitations",
  cluster: "Graph state of a path (linear) or cycle (ring)",
  graph: "Graph state ∏ CZ_e |+⟩^n for a named or explicit graph",
  ame: "AME(5,2): 5-cycle graph state",
  hypergraph: "∏ C^{|e|}Z_e |+⟩^n",
  stabilizer: "Stabilizer state from generators, or random Clifford circuit (seeded)",
  random: "Haar-random pure state (seeded)",
  parameterized: "Hardware-efficient ansatz: RY·RZ layers + entanglers",
  symmetric: "Σ_k c_k |D(n,k)⟩ (permutation-symmetric)",
  custom: "User-defined amplitudes",
  circuit: "User-defined circuit (JSON)",
};

const SAMPLE_CIRCUIT = JSON.stringify({ num_qubits: 3, gates: [{ name: "h", qubits: [0] }, { name: "cx", qubits: [0, 1] }, { name: "ry", qubits: [2], params: [0.7] }, { name: "cz", qubits: [1, 2] }] }, null, 1);

export default function StateLabPage() {
  const qc = useQueryClient();
  const meta = useQuery({ queryKey: ["meta"], queryFn: () => api.get<{ families: string[] }>("/api/meta") });
  const [family, setFamily] = useState("ghz");
  const [n, setN] = useState(3);
  const [seed, setSeed] = useState("1234");
  const [name, setName] = useState("");
  const [save, setSave] = useState(true);
  const [p, setP] = useState<Record<string, string>>({ bitstring: "010", k: "2", topology: "path", variant: "phi+", layers: "2", edges: "[[0,1],[1,2]]", hyperedges: "[[0,1,2]]", generators: "XZI, ZXZ, IZX", amplitudes: "[[0.7071067811865476,0],[0,0],[0,0],[0.7071067811865476,0]]", circuit: SAMPLE_CIRCUIT, coefficients: "[1, 0, 1, 0]", connectivity: "linear", normalize: "true" });
  const [selected, setSelected] = useState<string | null>(null);
  const setParam = (k: string, v: string) => setP((o) => ({ ...o, [k]: v }));

  const gen = useMutation({
    mutationFn: () => {
      const params: Record<string, unknown> = {};
      const parse = (s: string) => JSON.parse(s);
      if (family === "basis") params.bitstring = p.bitstring;
      if (family === "dicke") params.k = Number(p.k);
      if (family === "cluster") params.topology = p.topology === "ring" ? "ring" : "linear";
      if (family === "graph") {
        if (p.topology === "explicit") params.edges = parse(p.edges);
        else params.topology = p.topology;
      }
      if (family === "bell") params.variant = p.variant;
      if (family === "hypergraph") params.hyperedges = parse(p.hyperedges);
      if (family === "stabilizer" && p.generators.trim()) params.generators = p.generators.split(/[,\n]+/).map((s) => s.trim()).filter(Boolean);
      if (family === "parameterized") Object.assign(params, { layers: Number(p.layers), connectivity: p.connectivity });
      if (family === "symmetric") params.coefficients = parse(p.coefficients);
      if (family === "custom") Object.assign(params, { amplitudes: parse(p.amplitudes), normalize: p.normalize === "true" });
      if (family === "circuit") params.circuit = parse(p.circuit);
      return api.post<QState>("/api/states/generate", { family, num_qubits: ["custom", "circuit", "bell"].includes(family) ? null : n, params, seed: seed === "" ? null : Number(seed), name: name || null, save });
    },
    onSuccess: (s) => {
      if (s.id) setSelected(s.id);
      qc.invalidateQueries({ queryKey: ["states"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const states = useStates();
  const del = useMutation({
    mutationFn: (id: string) => api.del(`/api/states/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["states"] }),
  });

  return (
    <div>
      <SectionTitle title="State Laboratory" subtitle="Construct multipartite states, validate them (dimension, normalisation, density-matrix positivity) and store them with full provenance and seed for exact reproduction." />
      <div className="grid gap-5 xl:grid-cols-[380px_1fr]">
        <Card>
          <CardHeader>
            <CardTitle>Generate a state</CardTitle>
            <CardDescription>{FAMILY_INFO[family]}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <Field label="Family">
              <Select value={family} onChange={(e) => setFamily(e.target.value)}>
                {(meta.data?.families ?? Object.keys(FAMILY_INFO)).map((f) => (
                  <option key={f} value={f}>
                    {f}
                  </option>
                ))}
              </Select>
            </Field>
            {!["custom", "circuit", "bell"].includes(family) && (
              <Field label="Number of qubits" hint="Dense simulation: memory 16·2ⁿ bytes; limit configurable in Settings.">
                <Input type="number" min={1} max={16} value={n} onChange={(e) => setN(Number(e.target.value))} />
              </Field>
            )}
            {family === "basis" && (
              <Field label="Bitstring">
                <Input value={p.bitstring} onChange={(e) => setParam("bitstring", e.target.value)} />
              </Field>
            )}
            {family === "dicke" && (
              <Field label="Excitations k">
                <Input type="number" value={p.k} onChange={(e) => setParam("k", e.target.value)} />
              </Field>
            )}
            {family === "bell" && (
              <Field label="Variant">
                <Select value={p.variant} onChange={(e) => setParam("variant", e.target.value)}>
                  {["phi+", "phi-", "psi+", "psi-"].map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </Select>
              </Field>
            )}
            {(family === "cluster" || family === "graph") && (
              <Field label="Topology">
                <Select value={p.topology} onChange={(e) => setParam("topology", e.target.value)}>
                  {(family === "cluster" ? ["linear", "ring"] : ["path", "cycle", "complete", "star", "bipartite", "wheel", "random", "regular", "explicit"]).map((t) => (
                    <option key={t}>{t}</option>
                  ))}
                </Select>
              </Field>
            )}
            {family === "graph" && p.topology === "explicit" && (
              <Field label="Edges (JSON)">
                <Textarea value={p.edges} onChange={(e) => setParam("edges", e.target.value)} />
              </Field>
            )}
            {family === "hypergraph" && (
              <Field label="Hyperedges (JSON)">
                <Textarea value={p.hyperedges} onChange={(e) => setParam("hyperedges", e.target.value)} />
              </Field>
            )}
            {family === "stabilizer" && (
              <Field label="Generators (blank = random Clifford)" hint="Pauli strings, e.g. +XZI, -ZZI. Must commute and be independent.">
                <Textarea value={p.generators} onChange={(e) => setParam("generators", e.target.value)} />
              </Field>
            )}
            {family === "parameterized" && (
              <div className="grid grid-cols-2 gap-2">
                <Field label="Layers">
                  <Input type="number" value={p.layers} onChange={(e) => setParam("layers", e.target.value)} />
                </Field>
                <Field label="Connectivity">
                  <Select value={p.connectivity} onChange={(e) => setParam("connectivity", e.target.value)}>
                    {["linear", "ring", "all"].map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </Select>
                </Field>
              </div>
            )}
            {family === "symmetric" && (
              <Field label="Dicke coefficients c₀…cₙ (JSON)">
                <Input value={p.coefficients} onChange={(e) => setParam("coefficients", e.target.value)} />
              </Field>
            )}
            {family === "custom" && (
              <>
                <Field label="Amplitudes [[re, im], …] (qubit 0 = most significant bit)">
                  <Textarea value={p.amplitudes} onChange={(e) => setParam("amplitudes", e.target.value)} />
                </Field>
                <Checkbox label="Normalise input" checked={p.normalize === "true"} onChange={(v) => setParam("normalize", String(v))} />
              </>
            )}
            {family === "circuit" && (
              <Field label="Circuit JSON" hint="Gates: h x y z s sdg t tdg sx rx ry rz p u cx cy cz swap crx cry crz cp ccx ccz mcz">
                <Textarea className="min-h-40" value={p.circuit} onChange={(e) => setParam("circuit", e.target.value)} />
              </Field>
            )}
            <div className="grid grid-cols-2 gap-2">
              <Field label="Random seed">
                <Input value={seed} onChange={(e) => setSeed(e.target.value.replace(/[^0-9]/g, ""))} />
              </Field>
              <Field label="Name (optional)">
                <Input value={name} onChange={(e) => setName(e.target.value)} />
              </Field>
            </div>
            <Checkbox label="Save to state registry" checked={save} onChange={setSave} />
            <Button className="w-full" onClick={() => gen.mutate()} disabled={gen.isPending}>
              {gen.isPending ? "Generating…" : "Generate state"}
            </Button>
            <ErrorBox error={gen.error} />
          </CardContent>
        </Card>

        <div className="min-w-0 space-y-5">
          {selected ? <StateInspector id={selected} /> : gen.data && !gen.data.id ? <UnsavedPreview s={gen.data} /> : <EmptyState title="No state selected">Generate a state or pick one from the registry below.</EmptyState>}
          <Card>
            <CardHeader>
              <CardTitle>State registry</CardTitle>
              <CardDescription>{states.data ? `${states.data.total} stored state(s)` : ""}</CardDescription>
            </CardHeader>
            <CardContent>
              {states.isLoading ? (
                <Loading />
              ) : states.data?.items.length ? (
                <Table>
                  <thead>
                    <tr>
                      <Th>Name</Th>
                      <Th>Family</Th>
                      <Th>n</Th>
                      <Th>Source</Th>
                      <Th>Seed</Th>
                      <Th>mean S</Th>
                      <Th>GME</Th>
                      <Th />
                    </tr>
                  </thead>
                  <tbody>
                    {states.data.items.slice(0, 60).map((s) => (
                      <tr key={s.id} className={s.id === selected ? "bg-lab-800/60" : "cursor-pointer hover:bg-lab-850"} onClick={() => setSelected(s.id)}>
                        <Td>
                          {s.name} <span className="text-muted">{shortId(s.id)}</span>
                        </Td>
                        <Td>{s.family}</Td>
                        <Td>{s.qubit_count}</Td>
                        <Td>{s.source}</Td>
                        <Td className="font-mono">{s.random_seed ?? "—"}</Td>
                        <Td className="font-mono">{fmt(s.signature_summary?.mean_entropy, 4)}</Td>
                        <Td>{s.signature_summary?.genuinely_multipartite_entangled ? <Badge tone="ok">yes</Badge> : <Badge>no</Badge>}</Td>
                        <Td>
                          <Button
                            size="icon"
                            variant="ghost"
                            aria-label="Delete state"
                            onClick={(e) => {
                              e.stopPropagation();
                              if (confirm(`Delete state ${s.name}? This removes its stored vector.`)) del.mutate(s.id);
                            }}
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </Button>
                        </Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
              ) : (
                <EmptyState title="Registry is empty" />
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

function UnsavedPreview({ s }: { s: QState & { saved?: boolean } }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Unsaved state ({s.qubit_count} qubits)</CardTitle>
        <CardDescription>Not stored — enable “Save to state registry” to analyse it in other workspaces.</CardDescription>
      </CardHeader>
      <CardContent>{s.vector && <Amplitudes vec={s.vector} n={s.qubit_count} />}</CardContent>
    </Card>
  );
}

export function Amplitudes({ vec, n }: { vec: { real: number[]; imag: number[] }; n: number }) {
  const rows = useMemo(
    () =>
      vec.real
        .map((re, i) => ({ i, re, im: vec.imag[i], p: re * re + vec.imag[i] * vec.imag[i] }))
        .filter((r) => r.p > 1e-12)
        .sort((a, b) => b.p - a.p)
        .slice(0, 64),
    [vec],
  );
  return (
    <div className="max-h-80 overflow-y-auto">
      <Table>
        <thead>
          <tr>
            <Th>Basis</Th>
            <Th>Re α</Th>
            <Th>Im α</Th>
            <Th>|α|²</Th>
            <Th className="w-1/3" />
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.i}>
              <Td className="font-mono text-cyan">|{r.i.toString(2).padStart(n, "0")}⟩</Td>
              <Td className="font-mono">{fmt(r.re, 6)}</Td>
              <Td className="font-mono">{fmt(r.im, 6)}</Td>
              <Td className="font-mono">{fmt(r.p, 6)}</Td>
              <Td>
                <div className="h-1.5 rounded bg-gradient-to-r from-cyan to-violet" style={{ width: `${Math.max(1, r.p * 100)}%` }} />
              </Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}

function StateInspector({ id }: { id: string }) {
  const s = useQuery({ queryKey: ["state", id], queryFn: () => api.get<QState>(`/api/states/${id}`) });
  const dm = useQuery({
    queryKey: ["dm", id],
    enabled: !!s.data && s.data.qubit_count <= 6,
    queryFn: () => api.get<{ matrix: { real: number[][]; imag: number[][] }; checks: Record<string, unknown> }>(`/api/states/${id}/density-matrix`),
  });
  const abs = useMemo(() => (dm.data ? dm.data.matrix.real.map((row, i) => row.map((re, j) => Math.hypot(re, dm.data!.matrix.imag[i][j]))) : null), [dm.data]);
  if (s.isLoading) return <Loading label="Loading state" />;
  if (s.error) return <ErrorBox error={s.error} />;
  const st = s.data!;
  return (
    <Card data-testid="state-inspector">
      <CardHeader className="flex-row items-start justify-between">
        <div>
          <CardTitle>
            {st.name} <span className="font-mono text-xs text-muted">{st.id}</span>
          </CardTitle>
          <CardDescription>
            {st.family} · {st.qubit_count} qubits · {st.generation_method} · seed {st.random_seed ?? "none"}
          </CardDescription>
        </div>
        <div className="flex gap-2">
          <Button size="sm" variant="secondary" asChild>
            <Link to={`/explorer?state=${st.id}`}>Analyse</Link>
          </Button>
          <Button size="sm" variant="outline" asChild>
            <Link to={`/classification?state=${st.id}`}>Classify</Link>
          </Button>
        </div>
      </CardHeader>
      <CardContent>
        <Tabs defaultValue="vector">
          <TabsList>
            <TabsTrigger value="vector">State vector</TabsTrigger>
            <TabsTrigger value="density">Density matrix</TabsTrigger>
            <TabsTrigger value="circuit">Circuit</TabsTrigger>
            <TabsTrigger value="validation">Validation & provenance</TabsTrigger>
          </TabsList>
          <TabsContent value="vector">{st.vector ? <Amplitudes vec={st.vector} n={st.qubit_count} /> : <EmptyState title="Vector too large to display (> 12 qubits)" />}</TabsContent>
          <TabsContent value="density">
            {st.qubit_count > 6 ? (
              <EmptyState title="Density-matrix display limited to 6 qubits">Use reduced density matrices in the Entanglement Explorer.</EmptyState>
            ) : dm.isLoading || !abs ? (
              <Loading />
            ) : (
              <div className="grid gap-4 lg:grid-cols-2">
                <div>
                  <MatrixHeatmap matrix={abs} title="|ρ_ij| for ρ = |ψ⟩⟨ψ|" labels={abs.map((_, i) => i.toString(2).padStart(st.qubit_count, "0"))} />
                  <div className="mt-3">
                    <KV rows={Object.entries(dm.data!.checks).map(([k, v]) => [k, fmt(v as number, 10)])} />
                  </div>
                </div>
                <Suspense fallback={<Loading label="Loading 3D plot" />}>
                  <Plot3D z={abs} title="|ρ_ij| surface" />
                </Suspense>
              </div>
            )}
          </TabsContent>
          <TabsContent value="circuit">
            <CircuitDiagram circuit={st.circuit} />
            {st.circuit_metrics && (
              <div className="mt-3">
                <KV
                  rows={[
                    ["depth", st.circuit_metrics.depth],
                    ["gate count", st.circuit_metrics.gate_count],
                    ["entangling gates", st.circuit_metrics.entangling_gate_count],
                    ["gate counts", JSON.stringify(st.circuit_metrics.gate_counts)],
                  ]}
                />
              </div>
            )}
          </TabsContent>
          <TabsContent value="validation">
            <KV
              rows={[
                ["Σ|α|²", fmt(st.validation?.norm_squared as number, 15)],
                ["normalised (tol 1e-9)", fmt(st.validation?.normalized)],
                ["dimension", `${st.validation?.dimension} (= 2^${st.qubit_count}: ${fmt(st.validation?.dimension_ok)})`],
                ["checksum (SHA-256)", st.checksum],
                ["parameters", JSON.stringify(st.generation_parameters).slice(0, 400)],
                ["structure", JSON.stringify(st.structure).slice(0, 400)],
                ["created", st.created_at],
              ]}
            />
          </TabsContent>
        </Tabs>
      </CardContent>
    </Card>
  );
}
