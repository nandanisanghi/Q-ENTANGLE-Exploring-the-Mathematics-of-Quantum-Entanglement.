import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/services/api";
import type { Bipartition, Metric, QState } from "@/types/api";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Field, Table, Tabs, TabsContent, TabsList, TabsTrigger, Td, Th } from "@/components/ui";
import { EmptyState, ErrorBox, JsonView, KV, Loading, MatrixHeatmap, Note, SectionTitle, StatePicker } from "@/components/science";
import { MetricPanel } from "@/components/MetricPanel";
import { cn, fmt } from "@/lib/utils";

interface AnalysisResponse {
  state_id: string;
  num_qubits: number;
  subsystem: number[];
  runtime_seconds: number;
  metrics: Record<string, Metric>;
}
interface BipartitionResponse {
  bipartitions: Bipartition[];
  pairwise: { concurrence: number[][]; mutual_information: number[][]; single_qubit_entropy: number[] };
  heatmap_note: string;
}
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Signature = Record<string, any>;

const tip = { contentStyle: { background: "#0a1022", border: "1px solid #1c2a52", fontSize: 11 }, labelStyle: { color: "#e6ecff" } };

export default function ExplorerPage() {
  const [params, setParams] = useSearchParams();
  const stateId = params.get("state") ?? "";
  const setStateId = (id: string) => setParams(id ? { state: id } : {});
  const st = useQuery({ queryKey: ["state", stateId], enabled: !!stateId, queryFn: () => api.get<QState>(`/api/states/${stateId}`) });
  const n = st.data?.qubit_count ?? 0;
  const [sub, setSub] = useState<number[]>([0]);
  const [subB, setSubB] = useState<number[]>([]);
  useEffect(() => {
    setSub([0]);
    setSubB([]);
  }, [stateId]);

  const analysis = useMutation({
    mutationFn: () => api.post<AnalysisResponse>("/api/analysis/entanglement", { state_id: stateId, subsystem: sub, subsystem_b: subB.length ? subB : null }),
  });
  const bip = useQuery({ queryKey: ["bipartitions", stateId], enabled: !!stateId && n <= 14, queryFn: () => api.post<BipartitionResponse>("/api/analysis/bipartitions", { state_id: stateId }) });
  const sig = useQuery({ queryKey: ["signature", stateId], enabled: !!stateId, queryFn: () => api.get<{ signature: Signature }>(`/api/states/${stateId}/signature`) });

  const toggle = (arr: number[], set: (v: number[]) => void, q: number) => set(arr.includes(q) ? arr.filter((x) => x !== q) : [...arr, q].sort((a, b) => a - b));

  return (
    <div>
      <SectionTitle
        title="Entanglement Explorer"
        subtitle="Bipartite and multipartite entanglement of a stored state. Every number carries its definition, formula, method and tolerance. Qubit 0 is the most significant bit."
      />
      <Card className="mb-5">
        <CardContent className="space-y-4 pt-5">
          <Field label="State" className="max-w-2xl">
            <StatePicker value={stateId} onChange={setStateId} />
          </Field>
          {n > 0 && (
            <div className="flex flex-wrap items-end gap-6">
              <QubitSelector label="Subsystem A" n={n} value={sub} onToggle={(q) => toggle(sub, setSub, q)} tone="cyan" />
              <QubitSelector label="Subsystem B (optional, for mutual information / concurrence)" n={n} value={subB} onToggle={(q) => toggle(subB, setSubB, q)} tone="violet" disabled={sub} />
              <Button onClick={() => analysis.mutate()} disabled={!sub.length || sub.length === n || analysis.isPending}>
                {analysis.isPending ? "Computing…" : "Analyse subsystem"}
              </Button>
            </div>
          )}
        </CardContent>
      </Card>

      {!stateId ? (
        <EmptyState title="Select a state to analyse">States are created in the State Laboratory or by the Discovery Studio.</EmptyState>
      ) : st.isLoading ? (
        <Loading label="Loading state" />
      ) : st.error ? (
        <ErrorBox error={st.error} />
      ) : (
        <Tabs defaultValue="subsystem">
          <TabsList>
            <TabsTrigger value="subsystem">Subsystem metrics</TabsTrigger>
            <TabsTrigger value="bipartitions">All bipartitions</TabsTrigger>
            <TabsTrigger value="pairwise">Pairwise structure</TabsTrigger>
            <TabsTrigger value="signature">Multipartite signature</TabsTrigger>
            <TabsTrigger value="rdm">Reduced density matrix</TabsTrigger>
          </TabsList>

          <TabsContent value="subsystem">
            <ErrorBox error={analysis.error} />
            {analysis.data ? (
              <div>
                <p className="mb-3 text-xs text-muted">
                  A = {`{${analysis.data.subsystem.join(", ")}}`} of {analysis.data.num_qubits} qubits · computed in {fmt(analysis.data.runtime_seconds * 1000, 3)} ms · results stored in the analysis log
                </p>
                <div className="grid gap-4 lg:grid-cols-2">
                  {Object.values(analysis.data.metrics)
                    .filter((m) => m.metric !== "reduced_density_matrix")
                    .map((m) => (
                      <MetricPanel key={m.metric} m={m} />
                    ))}
                </div>
                {analysis.data.metrics.schmidt_decomposition && <SchmidtChart m={analysis.data.metrics.schmidt_decomposition} />}
              </div>
            ) : (
              <EmptyState title="No subsystem analysed yet">Choose qubits for subsystem A and press “Analyse subsystem”.</EmptyState>
            )}
          </TabsContent>

          <TabsContent value="bipartitions">
            {n > 14 ? (
              <EmptyState title="Exhaustive bipartition scan disabled above 14 qubits" />
            ) : bip.isLoading ? (
              <Loading label="Scanning bipartitions" />
            ) : bip.error ? (
              <ErrorBox error={bip.error} />
            ) : (
              bip.data && <BipartitionView data={bip.data} />
            )}
          </TabsContent>

          <TabsContent value="pairwise">
            {bip.data ? (
              <div className="grid gap-5 lg:grid-cols-3">
                <Card>
                  <CardHeader>
                    <CardTitle>Concurrence C(ρ_ij)</CardTitle>
                    <CardDescription>Wootters concurrence of each two-qubit reduced state.</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <MatrixHeatmap matrix={bip.data.pairwise.concurrence} labels={range(n).map(String)} max={1} />
                  </CardContent>
                </Card>
                <Card>
                  <CardHeader>
                    <CardTitle>Mutual information I(i:j)</CardTitle>
                    <CardDescription>S(ρ_i)+S(ρ_j)−S(ρ_ij), bits (max 2).</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <MatrixHeatmap matrix={bip.data.pairwise.mutual_information} labels={range(n).map(String)} max={2} />
                  </CardContent>
                </Card>
                <Card>
                  <CardHeader>
                    <CardTitle>Single-qubit entropy S(ρ_i)</CardTitle>
                  </CardHeader>
                  <CardContent className="h-56">
                    <ResponsiveContainer>
                      <BarChart data={bip.data.pairwise.single_qubit_entropy.map((v, i) => ({ qubit: `q${i}`, S: v }))}>
                        <CartesianGrid stroke="#1c2a52" vertical={false} />
                        <XAxis dataKey="qubit" stroke="#8b98c2" fontSize={11} />
                        <YAxis domain={[0, 1]} stroke="#8b98c2" fontSize={11} />
                        <Tooltip {...tip} />
                        <Bar dataKey="S" fill="#22d3ee" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </CardContent>
                </Card>
                <div className="lg:col-span-3">
                  <Note>{bip.data.heatmap_note}</Note>
                </div>
              </div>
            ) : (
              <Loading />
            )}
          </TabsContent>

          <TabsContent value="signature">{sig.isLoading ? <Loading label="Computing entanglement signature" /> : sig.error ? <ErrorBox error={sig.error} /> : sig.data && <SignatureView s={sig.data.signature} />}</TabsContent>

          <TabsContent value="rdm">
            <RdmView stateId={stateId} n={n} sub={sub} />
          </TabsContent>
        </Tabs>
      )}
    </div>
  );
}

const range = (n: number) => Array.from({ length: n }, (_, i) => i);

function QubitSelector({ label, n, value, onToggle, tone, disabled = [] }: { label: string; n: number; value: number[]; onToggle: (q: number) => void; tone: "cyan" | "violet"; disabled?: number[] }) {
  return (
    <div>
      <div className="mb-1.5 text-[11px] text-muted">{label}</div>
      <div className="flex flex-wrap gap-1">
        {range(n).map((q) => {
          const on = value.includes(q);
          return (
            <button
              key={q}
              type="button"
              aria-pressed={on}
              aria-label={`${label} qubit ${q}`}
              disabled={disabled.includes(q)}
              onClick={() => onToggle(q)}
              className={cn(
                "h-7 w-7 rounded border font-mono text-[11px] transition-colors disabled:opacity-25",
                on ? (tone === "cyan" ? "border-cyan bg-cyan/20 text-cyan" : "border-violet bg-violet/20 text-violet") : "border-lab-600 text-muted hover:border-lab-500",
              )}
            >
              {q}
            </button>
          );
        })}
      </div>
    </div>
  );
}

function SchmidtChart({ m }: { m: Metric }) {
  const data = (m.value as number[]).map((s, i) => ({ i: i + 1, s, p: s * s }));
  return (
    <Card className="mt-4">
      <CardHeader>
        <CardTitle>Schmidt spectrum</CardTitle>
        <CardDescription>Squared Schmidt coefficients s_i² (= eigenvalues of ρ_A).</CardDescription>
      </CardHeader>
      <CardContent className="h-52">
        <ResponsiveContainer>
          <BarChart data={data}>
            <CartesianGrid stroke="#1c2a52" vertical={false} />
            <XAxis dataKey="i" stroke="#8b98c2" fontSize={11} />
            <YAxis stroke="#8b98c2" fontSize={11} />
            <Tooltip {...tip} />
            <Bar dataKey="p" name="s_i²" fill="#a78bfa" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}

function BipartitionView({ data }: { data: BipartitionResponse }) {
  const chart = data.bipartitions.map((b) => ({ cut: `{${b.subsystem.join(",")}}`, entropy: b.entropy, max: b.max_entropy, negativity: b.log_negativity }));
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Entanglement entropy profile</CardTitle>
          <CardDescription>S(ρ_A) for every non-trivial cut |A| ≤ n/2 vs. the maximum min(|A|, n−|A|).</CardDescription>
        </CardHeader>
        <CardContent className="h-64">
          <ResponsiveContainer>
            <BarChart data={chart}>
              <CartesianGrid stroke="#1c2a52" vertical={false} />
              <XAxis dataKey="cut" stroke="#8b98c2" fontSize={10} interval={0} angle={chart.length > 12 ? -45 : 0} height={chart.length > 12 ? 50 : 30} />
              <YAxis stroke="#8b98c2" fontSize={11} />
              <Tooltip {...tip} />
              <Bar dataKey="max" name="max entropy" fill="#1c2a52" radius={[3, 3, 0, 0]} />
              <Bar dataKey="entropy" name="S(ρ_A)" fill="#22d3ee" radius={[3, 3, 0, 0]} />
              <Bar dataKey="negativity" name="log-negativity" fill="#a78bfa" radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="pt-4">
          <div className="max-h-96 overflow-y-auto">
            <Table>
              <thead>
                <tr>
                  <Th>A</Th>
                  <Th>B</Th>
                  <Th>S(ρ_A)</Th>
                  <Th>max</Th>
                  <Th>Schmidt rank</Th>
                  <Th>purity</Th>
                  <Th>linear entropy</Th>
                  <Th>negativity</Th>
                  <Th>log-neg</Th>
                </tr>
              </thead>
              <tbody>
                {data.bipartitions.map((b) => (
                  <tr key={b.subsystem.join(",")}>
                    <Td className="font-mono text-cyan">{`{${b.subsystem.join(",")}}`}</Td>
                    <Td className="font-mono text-muted">{`{${b.complement.join(",")}}`}</Td>
                    <Td className="font-mono">{fmt(b.entropy, 8)}</Td>
                    <Td className="font-mono">{b.max_entropy}</Td>
                    <Td className="font-mono">{b.schmidt_rank}</Td>
                    <Td className="font-mono">{fmt(b.purity, 8)}</Td>
                    <Td className="font-mono">{fmt(b.linear_entropy, 8)}</Td>
                    <Td className="font-mono">{fmt(b.negativity, 8)}</Td>
                    <Td className="font-mono">{fmt(b.log_negativity, 8)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

function SignatureView({ s }: { s: Signature }) {
  const stab = s.stabilizer;
  const geo = s.geometric_measure;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Multipartite structure</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="mb-3 flex flex-wrap gap-1.5">
            {s.genuinely_multipartite_entangled ? <Badge tone="ok">genuinely multipartite entangled</Badge> : <Badge tone="warn">not GME</Badge>}
            {s.is_ame && <Badge tone="violet">AME (absolutely maximally entangled)</Badge>}
            <Badge tone="cyan">k-uniform: k = {s.k_uniformity}</Badge>
            {stab?.is_stabilizer_state && <Badge tone="cyan">stabilizer state</Badge>}
            {s.symmetry?.permutation_symmetric && <Badge>permutation symmetric</Badge>}
          </div>
          <KV
            rows={[
              ["GME criterion", s.gme_method],
              ["product blocks", JSON.stringify(s.product_blocks)],
              ["Schmidt ranks (all cuts)", JSON.stringify(s.schmidt_ranks)],
              ["MPS bond dimensions", JSON.stringify(s.mps_bond_dimensions)],
              ["three-tangle τ₃", s.three_tangle !== undefined ? fmt(s.three_tangle, 10) : "n ≠ 3"],
              ["n-tangle", s.n_tangle !== undefined ? fmt(s.n_tangle, 10) : "—"],
              ["entropy by cut size", Object.entries(s.entropy_by_cut_size ?? {}).map(([k, v]) => `|A|=${k}: mean ${fmt((v as { mean: number }).mean, 5)}`).join(" · ")],
              ["norm deviation", fmt(s.numerical_precision?.norm_deviation)],
            ]}
          />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Symmetry</CardTitle>
          <CardDescription>{s.symmetry?.group_method}</CardDescription>
        </CardHeader>
        <CardContent>
          <KV
            rows={[
              ["permutation symmetric", fmt(s.symmetry?.permutation_symmetric)],
              ["cyclic translation invariant", fmt(s.symmetry?.cyclic_translation_invariant)],
              ["reflection invariant", fmt(s.symmetry?.reflection_invariant)],
              ["|Sym(ψ)| / n!", s.symmetry?.symmetry_group_order !== undefined ? `${s.symmetry.symmetry_group_order} / ${s.symmetry.symmetric_group_order}` : "not computed (n > 7)"],
              ["method", s.symmetry?.method],
            ]}
          />
        </CardContent>
      </Card>
      {stab && (
        <Card>
          <CardHeader>
            <CardTitle>Stabilizer analysis</CardTitle>
            <CardDescription>{stab.method}</CardDescription>
          </CardHeader>
          <CardContent>
            <KV
              rows={[
                ["stabilizer Rényi entropy M₂", fmt(stab.stabilizer_renyi_entropy_M2, 8)],
                ["generators", stab.generators ? stab.generators.join("  ") : "—"],
                ["LC-equivalent graph", stab.lc_equivalent_graph ? JSON.stringify(stab.lc_equivalent_graph.edges) : "—"],
              ]}
            />
          </CardContent>
        </Card>
      )}
      {geo && (
        <Card>
          <CardHeader>
            <CardTitle>Geometric measure of entanglement</CardTitle>
            <CardDescription>{geo.bound}</CardDescription>
          </CardHeader>
          <CardContent>
            <KV
              rows={[
                ["E_G = 1 − max|⟨φ_prod|ψ⟩|²", fmt(geo.value, 10)],
                ["max product overlap", fmt(geo.max_product_overlap, 10)],
                ["method", geo.method],
              ]}
            />
          </CardContent>
        </Card>
      )}
      <Card className="lg:col-span-2">
        <CardHeader>
          <CardTitle>Raw signature (JSON)</CardTitle>
        </CardHeader>
        <CardContent>
          <JsonView data={s} />
        </CardContent>
      </Card>
    </div>
  );
}

function RdmView({ stateId, n, sub }: { stateId: string; n: number; sub: number[] }) {
  const ok = sub.length > 0 && sub.length <= 6;
  const q = useQuery({
    queryKey: ["rdm", stateId, sub.join(",")],
    enabled: ok,
    queryFn: () => api.get<{ matrix: { real: number[][]; imag: number[][] }; checks: Record<string, unknown>; dimension: number }>(`/api/states/${stateId}/density-matrix?subsystem=${sub.join(",")}`),
  });
  const parts = useMemo(() => {
    if (!q.data) return null;
    const re = q.data.matrix.real;
    const im = q.data.matrix.imag;
    return { re, im, abs: re.map((r, i) => r.map((v, j) => Math.hypot(v, im[i][j]))) };
  }, [q.data]);
  if (!ok) return <EmptyState title="Select 1–6 qubits for subsystem A">The reduced density matrix ρ_A = Tr_B |ψ⟩⟨ψ| is shown for subsystem A.</EmptyState>;
  if (q.isLoading || !parts) return q.error ? <ErrorBox error={q.error} /> : <Loading />;
  const labels = parts.abs.map((_, i) => i.toString(2).padStart(sub.length, "0"));
  return (
    <div className="grid gap-4 lg:grid-cols-[auto_auto_1fr]">
      <Card>
        <CardContent className="pt-4">
          <MatrixHeatmap matrix={parts.re} labels={labels} diverging title={`Re ρ_A, A = {${sub.join(",")}} of ${n}`} />
        </CardContent>
      </Card>
      <Card>
        <CardContent className="pt-4">
          <MatrixHeatmap matrix={parts.im} labels={labels} diverging title="Im ρ_A" max={Math.max(1e-12, ...parts.abs.flat())} />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Density-matrix checks</CardTitle>
          <CardDescription>Hermiticity, unit trace and positivity (tolerance 1e-9).</CardDescription>
        </CardHeader>
        <CardContent>
          <KV rows={Object.entries(q.data!.checks).map(([k, v]) => [k, typeof v === "object" ? JSON.stringify(v) : fmt(v as number, 10)])} />
        </CardContent>
      </Card>
    </div>
  );
}
