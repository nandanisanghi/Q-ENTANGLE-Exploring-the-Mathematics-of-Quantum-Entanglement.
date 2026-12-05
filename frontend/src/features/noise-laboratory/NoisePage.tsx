import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/services/api";
import type { Experiment, Meta } from "@/types/api";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Checkbox, Field, Input, Select, Table, Td, Th } from "@/components/ui";
import { EmptyState, ErrorBox, KV, Note, SectionTitle, StatePicker, useStates } from "@/components/science";
import { fmt, humanize, parseIntList } from "@/lib/utils";
import { ExperimentHeader } from "@/features/experiments/ExperimentsPage";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;
const tip = { contentStyle: { background: "#0a1022", border: "1px solid #1c2a52", fontSize: 11 }, labelStyle: { color: "#e6ecff" } };

export default function NoisePage() {
  const qc = useQueryClient();
  const meta = useQuery({ queryKey: ["meta"], queryFn: () => api.get<Meta>("/api/meta") });
  const states = useStates();
  const [stateId, setStateId] = useState("");
  const n = states.data?.items.find((s) => s.id === stateId)?.qubit_count ?? 0;
  const [channel, setChannel] = useState("depolarizing");
  const [pMin, setPMin] = useState("0");
  const [pMax, setPMax] = useState("0.5");
  const [steps, setSteps] = useState("11");
  const [qubits, setQubits] = useState("");
  const [cut, setCut] = useState("");
  const [tele, setTele] = useState(false);
  const [pair, setPair] = useState("0, 1");
  const run = useMutation({
    mutationFn: () =>
      api.post<Experiment>("/api/noise/analyze", {
        state_id: stateId,
        channel,
        p_min: Number(pMin),
        p_max: Number(pMax),
        steps: Number(steps),
        qubits: qubits.trim() ? parseIntList(qubits) : null,
        cut: cut.trim() ? parseIntList(cut) : null,
        teleport_pair: tele ? parseIntList(pair).slice(0, 2) : null,
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["experiments"] }),
  });

  return (
    <div>
      <SectionTitle
        title="Noise Laboratory"
        subtitle="Sweep a local noise channel (applied independently to each chosen qubit) and track how fidelity, purity, entanglement and a GME witness degrade. Idealised i.i.d. channel models — not a model of any specific device."
      />
      <div className="grid gap-5 xl:grid-cols-[360px_1fr]">
        <Card>
          <CardHeader>
            <CardTitle>Noise sweep</CardTitle>
            <CardDescription>{meta.data?.noise_channels[channel]}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <Field label="State" hint={`density-matrix simulation, ≤ ${meta.data?.limits.max_qubits_density ?? 8} qubits`}>
              <StatePicker value={stateId} onChange={setStateId} maxQubits={meta.data?.limits.max_qubits_density ?? 8} />
            </Field>
            <Field label="Channel">
              <Select aria-label="Channel" value={channel} onChange={(e) => setChannel(e.target.value)}>
                {Object.keys(meta.data?.noise_channels ?? { depolarizing: "" }).map((c) => (
                  <option key={c} value={c}>
                    {humanize(c)}
                  </option>
                ))}
              </Select>
            </Field>
            <div className="grid grid-cols-3 gap-2">
              <Field label="p min">
                <Input value={pMin} onChange={(e) => setPMin(e.target.value)} />
              </Field>
              <Field label="p max">
                <Input value={pMax} onChange={(e) => setPMax(e.target.value)} />
              </Field>
              <Field label="steps">
                <Input value={steps} onChange={(e) => setSteps(e.target.value.replace(/\D/g, ""))} />
              </Field>
            </div>
            <Field label="Noisy qubits" hint="blank = all qubits">
              <Input value={qubits} placeholder={n ? `0 … ${n - 1}` : ""} onChange={(e) => setQubits(e.target.value)} />
            </Field>
            <Field label="Cut for entropy / negativity (subsystem A)" hint="blank = qubit 0">
              <Input value={cut} onChange={(e) => setCut(e.target.value)} />
            </Field>
            <Checkbox label="also track two-party teleportation fidelity" checked={tele} onChange={setTele} />
            {tele && (
              <Field label="Teleportation pair (sender, receiver)">
                <Input value={pair} onChange={(e) => setPair(e.target.value)} />
              </Field>
            )}
            <Button className="w-full" onClick={() => run.mutate()} disabled={!stateId || run.isPending}>
              {run.isPending ? "Simulating…" : "Run sweep"}
            </Button>
            <ErrorBox error={run.error} />
          </CardContent>
        </Card>
        <div className="min-w-0">{run.data ? <NoiseResult e={run.data} /> : <EmptyState title="No sweep run yet">Choose a state and a channel. Results are stored as experiments.</EmptyState>}</div>
      </div>
    </div>
  );
}

export function NoiseResult({ e }: { e: Experiment }) {
  const r = e.results as Any;
  const rows: Any[] = r.results ?? [];
  const lostGme = rows.find((x) => !x.gme_witnessed);
  const lostNpt = rows.find((x) => !x.npt_all_cuts);
  const hasTele = rows.some((x) => x.teleportation_fidelity !== undefined);
  return (
    <div className="space-y-4" data-testid="noise-result">
      <ExperimentHeader e={e} />
      <Card>
        <CardHeader>
          <CardTitle>Robustness summary</CardTitle>
          <CardDescription>{r.channel_definition}</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="mb-3 flex flex-wrap gap-2">
            <Badge tone="cyan">noisy qubits {JSON.stringify(r.qubits)}</Badge>
            <Badge>cut A = {JSON.stringify(r.cut)}</Badge>
            <Badge tone={lostGme ? "warn" : "ok"}>{lostGme ? `GME witness lost at p ≈ ${fmt(lostGme.p, 4)}` : "GME witnessed over the whole sweep"}</Badge>
            <Badge tone={lostNpt ? "warn" : "ok"}>{lostNpt ? `NPT on all cuts lost at p ≈ ${fmt(lostNpt.p, 4)}` : "NPT on all cuts over the whole sweep"}</Badge>
          </div>
          <KV rows={[["GME fidelity-witness threshold α", `${fmt(r.gme_witness_alpha, 6)} (F > α ⇒ genuine multipartite entanglement)`]]} />
        </CardContent>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Fidelity and purity</CardTitle>
          </CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer>
              <LineChart data={rows}>
                <CartesianGrid stroke="#1c2a52" />
                <XAxis dataKey="p" stroke="#8b98c2" fontSize={11} tickFormatter={(v) => fmt(v, 2)} />
                <YAxis domain={[0, 1]} stroke="#8b98c2" fontSize={11} />
                <Tooltip {...tip} formatter={(v) => fmt(v as number, 6)} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <ReferenceLine y={r.gme_witness_alpha} stroke="#fbbf24" strokeDasharray="4 3" label={{ value: "GME α", fill: "#fbbf24", fontSize: 10 }} />
                <Line type="monotone" dataKey="fidelity" stroke="#22d3ee" dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="purity" stroke="#a78bfa" dot={false} strokeWidth={2} />
                {hasTele && <Line type="monotone" dataKey="teleportation_fidelity" name="teleportation F" stroke="#34d399" dot={false} strokeWidth={2} />}
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Entanglement measures</CardTitle>
          </CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer>
              <LineChart data={rows}>
                <CartesianGrid stroke="#1c2a52" />
                <XAxis dataKey="p" stroke="#8b98c2" fontSize={11} tickFormatter={(v) => fmt(v, 2)} />
                <YAxis stroke="#8b98c2" fontSize={11} />
                <Tooltip {...tip} formatter={(v) => fmt(v as number, 6)} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey="log_negativity" name="log-negativity (cut)" stroke="#22d3ee" dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="min_negativity_all_cuts" name="min negativity (all cuts)" stroke="#f472b6" dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="entropy_A" name="S(ρ_A)" stroke="#a78bfa" dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="global_entropy" name="S(ρ)" stroke="#fbbf24" dot={false} strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardContent className="pt-4">
          <div className="max-h-72 overflow-y-auto">
            <Table>
              <thead>
                <tr>
                  {["p", "fidelity", "purity", "entropy_A", "global_entropy", "negativity", "log_negativity", "min_negativity_all_cuts", "npt_all_cuts", "gme_witnessed", ...(hasTele ? ["teleportation_fidelity"] : [])].map((k) => (
                    <Th key={k}>{humanize(k)}</Th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((x, i) => (
                  <tr key={i}>
                    {["p", "fidelity", "purity", "entropy_A", "global_entropy", "negativity", "log_negativity", "min_negativity_all_cuts", "npt_all_cuts", "gme_witnessed", ...(hasTele ? ["teleportation_fidelity"] : [])].map((k) => (
                      <Td key={k} className="font-mono">
                        {fmt(x[k], 6)}
                      </Td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </Table>
          </div>
        </CardContent>
      </Card>
      {(r.notes ?? []).map((n: string) => (
        <Note key={n}>{n}</Note>
      ))}
    </div>
  );
}
