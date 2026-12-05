import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/services/api";
import type { Experiment, VerificationResult } from "@/types/api";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Checkbox, Field, Input, Select, Table, Tabs, TabsContent, TabsList, TabsTrigger, Td, Textarea, Th } from "@/components/ui";
import { EmptyState, ErrorBox, JsonView, KV, Note, SectionTitle, StatePicker, StatusBadge, TeX, useStates } from "@/components/science";
import { fmt, humanize, parseIntList, shortId } from "@/lib/utils";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;
const tip = { contentStyle: { background: "#0a1022", border: "1px solid #1c2a52", fontSize: 11 }, labelStyle: { color: "#e6ecff" } };
const CHANNELS = ["depolarizing", "bit_flip", "phase_flip", "bit_phase_flip", "amplitude_damping", "phase_damping"];

export default function ExperimentsPage() {
  return (
    <div>
      <SectionTitle
        title="Computational Experiments"
        subtitle="Quantum-information tasks run on stored states by exact classical simulation. Results are saved with configuration, seed and software version, and can be independently verified. No result here implies quantum speedup."
      />
      <Tabs defaultValue="teleportation">
        <TabsList>
          <TabsTrigger value="teleportation">Teleportation</TabsTrigger>
          <TabsTrigger value="mbqc">Measurement-based computation</TabsTrigger>
          <TabsTrigger value="transformation">State transformation</TabsTrigger>
        </TabsList>
        <TabsContent value="teleportation">
          <TeleportationTab />
        </TabsContent>
        <TabsContent value="mbqc">
          <MbqcTab />
        </TabsContent>
        <TabsContent value="transformation">
          <TransformationTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}

function useRun<T>(path: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: T) => api.post<Experiment>(path, body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["experiments"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

function NoiseFields({ value, onChange }: { value: { on: boolean; channel: string; p: string }; onChange: (v: { on: boolean; channel: string; p: string }) => void }) {
  return (
    <div className="space-y-2 rounded-md border border-lab-700 p-2.5">
      <Checkbox label="apply local noise to the resource" checked={value.on} onChange={(on) => onChange({ ...value, on })} />
      {value.on && (
        <div className="grid grid-cols-2 gap-2">
          <Field label="Channel">
            <Select value={value.channel} onChange={(e) => onChange({ ...value, channel: e.target.value })}>
              {CHANNELS.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </Select>
          </Field>
          <Field label="Strength p">
            <Input value={value.p} onChange={(e) => onChange({ ...value, p: e.target.value })} />
          </Field>
        </div>
      )}
    </div>
  );
}

function TeleportationTab() {
  const [stateId, setStateId] = useState("");
  const states = useStates();
  const n = states.data?.items.find((s) => s.id === stateId)?.qubit_count ?? 0;
  const [sender, setSender] = useState(0);
  const [receiver, setReceiver] = useState(1);
  const [shots, setShots] = useState("0");
  const [seed, setSeed] = useState("1234");
  const [noise, setNoise] = useState({ on: false, channel: "depolarizing", p: "0.05" });
  const run = useRun<Any>("/api/experiments/teleportation");
  return (
    <div className="grid gap-5 xl:grid-cols-[360px_1fr]">
      <Card>
        <CardHeader>
          <CardTitle>Assisted teleportation</CardTitle>
          <CardDescription>The sender performs a Bell measurement with an unknown input qubit; assistants measure in X/Y/Z bases; the receiver applies the optimal correction.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <Field label="Resource state">
            <StatePicker value={stateId} onChange={setStateId} minQubits={2} maxQubits={7} />
          </Field>
          {n > 0 && (
            <div className="grid grid-cols-2 gap-2">
              <Field label="Sender qubit">
                <Select aria-label="Sender qubit" value={sender} onChange={(e) => setSender(Number(e.target.value))}>
                  {Array.from({ length: n }, (_, i) => (
                    <option key={i} value={i}>
                      {i}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Receiver qubit">
                <Select aria-label="Receiver qubit" value={receiver} onChange={(e) => setReceiver(Number(e.target.value))}>
                  {Array.from({ length: n }, (_, i) => (
                    <option key={i} value={i}>
                      {i}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Shots (0 = exact)" hint="sampled outcome statistics">
                <Input value={shots} onChange={(e) => setShots(e.target.value.replace(/\D/g, ""))} />
              </Field>
              <Field label="Seed">
                <Input value={seed} onChange={(e) => setSeed(e.target.value.replace(/\D/g, ""))} />
              </Field>
            </div>
          )}
          <NoiseFields value={noise} onChange={setNoise} />
          <Button
            className="w-full"
            disabled={!stateId || sender === receiver || run.isPending}
            onClick={() => run.mutate({ state_id: stateId, sender, receiver, shots: Number(shots || 0), seed: seed ? Number(seed) : null, noise: noise.on ? { channel: noise.channel, p: Number(noise.p) } : null })}
          >
            {run.isPending ? "Simulating…" : "Run teleportation"}
          </Button>
          {sender === receiver && n > 0 && <p className="text-[11px] text-warn">Sender and receiver must differ.</p>}
          <ErrorBox error={run.error} />
        </CardContent>
      </Card>
      <div className="min-w-0">{run.data ? <TeleportationResult e={run.data} /> : <EmptyState title="No teleportation run yet">Classical limit for an unentangled channel: F = 2/3.</EmptyState>}</div>
    </div>
  );
}

function TeleportationResult({ e }: { e: Experiment }) {
  const r = e.results as Any;
  return (
    <div className="space-y-4" data-testid="experiment-result">
      <ExperimentHeader e={e} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Average fidelity</CardTitle>
            <CardDescription>
              <TeX tex={"\\bar F = \\frac{1}{6}\\sum_{\\psi\\in\\text{2-design}} \\sum_m p_m \\langle\\psi|\\rho_m|\\psi\\rangle"} />
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="font-mono text-3xl text-cyan">{fmt(r.average_fidelity, 8)}</div>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {r.beats_classical_limit ? <Badge tone="ok">exceeds classical limit 2/3</Badge> : <Badge tone="warn">does not exceed classical limit 2/3</Badge>}
              {r.bell_reference_same_noise && <Badge>Bell pair, same noise: {fmt(r.bell_reference_same_noise.average_fidelity, 6)}</Badge>}
            </div>
            <div className="mt-3">
              <KV
                rows={[
                  ["analytic prediction (ideal)", fmt(r.analytic_prediction_ideal, 10)],
                  ["avg. fully entangled fraction", fmt(r.average_fully_entangled_fraction_ideal, 10)],
                  ["assistants / bases", `${JSON.stringify(r.assistants)} / ${JSON.stringify(r.assistant_bases)}`],
                  ["shots", r.shot_estimate ? `${r.shot_estimate.shots_per_input} per input (estimate ${fmt(r.shot_estimate.mean, 6)} ± ${fmt(r.shot_estimate.standard_error, 3)})` : "exact (no sampling)"],
                ]}
              />
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Fidelity per input state</CardTitle>
          </CardHeader>
          <CardContent className="h-56">
            <ResponsiveContainer>
              <BarChart data={r.per_input}>
                <CartesianGrid stroke="#1c2a52" vertical={false} />
                <XAxis dataKey="input" stroke="#8b98c2" fontSize={11} />
                <YAxis domain={[0, 1]} stroke="#8b98c2" fontSize={11} />
                <Tooltip {...tip} />
                <ReferenceLine y={2 / 3} stroke="#fbbf24" strokeDasharray="4 3" label={{ value: "2/3", fill: "#fbbf24", fontSize: 10 }} />
                <Bar dataKey="fidelity" fill="#22d3ee" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Resources</CardTitle>
        </CardHeader>
        <CardContent>
          <KV rows={Object.entries(r.resources ?? {}).map(([k, v]) => [humanize(k), fmt(v)])} />
          <div className="mt-3 space-y-1">
            {(r.notes ?? []).map((n: string) => (
              <Note key={n}>{n}</Note>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

function MbqcTab() {
  const [mode, setMode] = useState<"angles" | "unitary">("angles");
  const [angles, setAngles] = useState("0.3, 0.7, 1.1");
  const [unitary, setUnitary] = useState("[[[0.7071067811865476,0],[0.7071067811865476,0]],[[0.7071067811865476,0],[-0.7071067811865476,0]]]");
  const [noise, setNoise] = useState({ on: false, channel: "depolarizing", p: "0.02" });
  const run = useRun<Any>("/api/experiments/mbqc");
  const submit = () => {
    const body: Any = { noise: noise.on ? { channel: noise.channel, p: Number(noise.p) } : null };
    if (mode === "angles") body.angles = angles.split(/[,\s]+/).filter(Boolean).map(Number);
    else body.target_unitary = JSON.parse(unitary);
    run.mutate(body);
  };
  return (
    <div className="grid gap-5 xl:grid-cols-[360px_1fr]">
      <Card>
        <CardHeader>
          <CardTitle>1D cluster-state computation</CardTitle>
          <CardDescription>
            Each measurement in the XY-plane at angle φ implements <TeX tex={"J(\\varphi)=H\\,P(-\\varphi)"} />. Byproducts are tracked and angles adapted by feed-forward; every outcome branch is simulated exactly.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <Field label="Specify">
            <Select value={mode} onChange={(e) => setMode(e.target.value as "angles" | "unitary")}>
              <option value="angles">measurement angles</option>
              <option value="unitary">target single-qubit unitary (decomposed into Euler angles)</option>
            </Select>
          </Field>
          {mode === "angles" ? (
            <Field label="Angles φ₁ … φₖ (radians, ≤ 10)">
              <Input aria-label="Measurement angles" value={angles} onChange={(e) => setAngles(e.target.value)} />
            </Field>
          ) : (
            <Field label="U as [[[re,im],[re,im]],[[re,im],[re,im]]]">
              <Textarea value={unitary} onChange={(e) => setUnitary(e.target.value)} />
            </Field>
          )}
          <NoiseFields value={noise} onChange={setNoise} />
          <Button className="w-full" onClick={submit} disabled={run.isPending}>
            {run.isPending ? "Simulating…" : "Run MBQC pattern"}
          </Button>
          <ErrorBox error={run.error} />
        </CardContent>
      </Card>
      <div className="min-w-0">
        {run.data ? (
          <MbqcResult e={run.data} />
        ) : (
          <EmptyState title="No MBQC run yet">The output is compared with the target unitary applied directly to the input, on every measurement branch.</EmptyState>
        )}
      </div>
    </div>
  );
}

function MbqcResult({ e }: { e: Experiment }) {
  const r = e.results as Any;
  return (
    <div className="space-y-4" data-testid="experiment-result">
      <ExperimentHeader e={e} />
      <Card>
        <CardHeader>
          <CardTitle>{r.pattern}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-wrap gap-2">
            {r.all_branches_correct ? <Badge tone="ok">all {r.branches.length} branches reproduce the target</Badge> : <Badge tone="warn">some branches deviate</Badge>}
            <Badge tone="cyan">average fidelity {fmt(r.average_output_fidelity, 8)}</Badge>
            <Badge>min branch fidelity {fmt(r.minimum_branch_fidelity, 8)}</Badge>
          </div>
          <KV rows={Object.entries(r.resources ?? {}).map(([k, v]) => [humanize(k), fmt(v)])} />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Branches</CardTitle>
          <CardDescription>Measurement record, probability, adapted angles and final Pauli byproduct.</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="max-h-80 overflow-y-auto">
            <Table>
              <thead>
                <tr>
                  <Th>Outcomes</Th>
                  <Th>Probability</Th>
                  <Th>Adapted angles</Th>
                  <Th>Byproduct</Th>
                  <Th>Fidelity</Th>
                </tr>
              </thead>
              <tbody>
                {r.branches.map((b: Any) => (
                  <tr key={b.outcomes}>
                    <Td className="font-mono text-cyan">{b.outcomes}</Td>
                    <Td className="font-mono">{fmt(b.probability, 6)}</Td>
                    <Td className="font-mono">{b.adapted_angles.map((a: number) => fmt(a, 4)).join(", ")}</Td>
                    <Td className="font-mono">{JSON.stringify(b.final_byproduct)}</Td>
                    <Td className="font-mono">{fmt(b.fidelity, 10)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </div>
        </CardContent>
      </Card>
      {(r.limitations ?? []).map((l: string) => (
        <Note key={l}>{l}</Note>
      ))}
    </div>
  );
}

const SAMPLE_OPS = '[{"op": "lc", "vertex": 1}, {"op": "measure_y", "vertex": 2}]';

function TransformationTab() {
  const [kind, setKind] = useState("majorization");
  const [src, setSrc] = useState("");
  const [tgt, setTgt] = useState("");
  const [cut, setCut] = useState("0");
  const [n, setN] = useState("4");
  const [edges, setEdges] = useState("[[0,1],[1,2],[2,3]]");
  const [ops, setOps] = useState(SAMPLE_OPS);
  const [circuit, setCircuit] = useState("");
  const run = useRun<Any>("/api/experiments/transformation");
  const submit = () => {
    const body: Any = { kind };
    if (kind === "majorization" || kind === "slocc") Object.assign(body, { source_state_id: src, target_state_id: tgt });
    if (kind === "majorization") body.cut = parseIntList(cut);
    if (kind === "graph") Object.assign(body, { num_qubits: Number(n), edges: JSON.parse(edges), ops: JSON.parse(ops) });
    if (kind === "preparation") Object.assign(body, { target_state_id: tgt, circuit: circuit.trim() ? JSON.parse(circuit) : null });
    run.mutate(body);
  };
  const desc: Record<string, string> = {
    majorization: "Bipartite LOCC convertibility across a cut (Nielsen's majorization criterion) and Vidal's optimal success probability.",
    slocc: "Necessary conditions for SLOCC convertibility: Schmidt ranks may not increase on any cut; for 3 qubits the Dür–Vidal–Cirac classes decide.",
    graph: "Local complementation and Pauli measurements on graph states; every branch is verified against the predicted graph state.",
    preparation: "Check a preparation circuit against a stored target, and report generic transpiled cost (upper bound).",
  };
  return (
    <div className="grid gap-5 xl:grid-cols-[380px_1fr]">
      <Card>
        <CardHeader>
          <CardTitle>State transformation</CardTitle>
          <CardDescription>{desc[kind]}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <Field label="Task">
            <Select aria-label="Transformation task" value={kind} onChange={(e) => setKind(e.target.value)}>
              {Object.keys(desc).map((k) => (
                <option key={k} value={k}>
                  {k}
                </option>
              ))}
            </Select>
          </Field>
          {(kind === "majorization" || kind === "slocc") && (
            <Field label="Source state">
              <StatePicker label="Source state" value={src} onChange={setSrc} maxQubits={10} />
            </Field>
          )}
          {kind !== "graph" && (
            <Field label="Target state">
              <StatePicker label="Target state" value={tgt} onChange={setTgt} maxQubits={10} />
            </Field>
          )}
          {kind === "majorization" && (
            <Field label="Cut (qubits of party A)">
              <Input value={cut} onChange={(e) => setCut(e.target.value)} />
            </Field>
          )}
          {kind === "graph" && (
            <>
              <Field label="Number of vertices">
                <Input value={n} onChange={(e) => setN(e.target.value.replace(/\D/g, ""))} />
              </Field>
              <Field label="Edges (JSON)">
                <Input value={edges} onChange={(e) => setEdges(e.target.value)} />
              </Field>
              <Field label="Operations (JSON)" hint='op ∈ {"lc", "measure_z", "measure_y"}; vertices keep their original labels'>
                <Textarea value={ops} onChange={(e) => setOps(e.target.value)} />
              </Field>
            </>
          )}
          {kind === "preparation" && (
            <Field label="Candidate circuit JSON (optional)" hint="blank: report generic preparation cost only">
              <Textarea value={circuit} onChange={(e) => setCircuit(e.target.value)} />
            </Field>
          )}
          <Button className="w-full" onClick={submit} disabled={run.isPending || ((kind === "majorization" || kind === "slocc") && (!src || !tgt)) || (kind === "preparation" && !tgt)}>
            {run.isPending ? "Computing…" : "Run"}
          </Button>
          <ErrorBox error={run.error} />
        </CardContent>
      </Card>
      <div className="min-w-0">
        {run.data ? (
          <div className="space-y-4" data-testid="experiment-result">
            <ExperimentHeader e={run.data} />
            <TransformationResult r={(run.data.results as Any).result} kind={(run.data.results as Any).kind} />
          </div>
        ) : (
          <EmptyState title="No transformation computed yet" />
        )}
      </div>
    </div>
  );
}

function TransformationResult({ r, kind }: { r: Any; kind: string }) {
  if (kind === "graph") {
    return (
      <Card>
        <CardHeader>
          <CardTitle>{r.all_branches_verified ? "All branches verified" : "Verification failed on some branch"}</CardTitle>
          <CardDescription>
            Initial edges {JSON.stringify(r.initial_edges)} → final edges {JSON.stringify(r.final_edges)} on vertices {JSON.stringify(r.final_vertices)}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <KV
            rows={[
              ["minimum branch fidelity", fmt(r.minimum_branch_fidelity, 12)],
              ["success probability", fmt(r.success_probability)],
              ["classical bits", fmt(r.classical_bits)],
            ]}
          />
          <Table>
            <thead>
              <tr>
                <Th>Step</Th>
                <Th>Vertex</Th>
                <Th>Detail</Th>
              </tr>
            </thead>
            <tbody>
              {r.steps.map((s: Any, i: number) => (
                <tr key={i}>
                  <Td>{s.op}</Td>
                  <Td className="font-mono">{s.vertex}</Td>
                  <Td className="font-mono text-[11px]">
                    {s.op === "lc"
                      ? `fidelity with predicted τ(G): ${fmt(s.fidelity_with_predicted, 12)}`
                      : `${s.branches.map((b: Any) => `m=${b.outcome}: p=${fmt(b.probability, 4)}, F=${fmt(b.fidelity_with_predicted, 10)}`).join(" | ")} → ${JSON.stringify(s.resulting_edges)}`}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
          {(r.notes ?? []).map((n: string) => (
            <Note key={n}>{n}</Note>
          ))}
        </CardContent>
      </Card>
    );
  }
  const scalars = Object.entries(r).filter(([, v]) => typeof v !== "object" || v === null);
  return (
    <Card>
      <CardHeader>
        <CardTitle>{humanize(kind)} result</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <KV rows={scalars.map(([k, v]) => [humanize(k), fmt(v, 10)])} />
        <JsonView data={Object.fromEntries(Object.entries(r).filter(([, v]) => typeof v === "object" && v !== null))} />
      </CardContent>
    </Card>
  );
}

export function ExperimentHeader({ e }: { e: Experiment }) {
  const qc = useQueryClient();
  const verify = useMutation({
    mutationFn: () => api.post<VerificationResult>("/api/verification/run", { experiment_id: e.id }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["experiments"] }),
  });
  return (
    <Card>
      <CardContent className="flex flex-wrap items-center justify-between gap-3 pt-4">
        <div className="text-xs">
          <div className="font-medium text-ink">
            {e.name} <span className="font-mono text-muted">{shortId(e.id)}</span>
          </div>
          <div className="text-muted">
            saved · {fmt(e.runtime * 1000, 4)} ms · v{e.software_version} · seed {e.random_seed ?? "none"}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status={verify.data?.overall ?? e.verification_status} />
          <Button size="sm" variant="secondary" onClick={() => verify.mutate()} disabled={verify.isPending}>
            {verify.isPending ? "Verifying…" : "Verify independently"}
          </Button>
        </div>
      </CardContent>
      {(verify.data || verify.error) && (
        <CardContent>
          <ErrorBox error={verify.error} />
          {verify.data && (
            <Table>
              <tbody>
                {verify.data.checks.map((c, i) => (
                  <tr key={i}>
                    <Td className="text-[11px]">{c.claim}</Td>
                    <Td className="text-[11px] text-muted">{c.method}</Td>
                    <Td>
                      <StatusBadge status={c.result} />
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </CardContent>
      )}
    </Card>
  );
}
