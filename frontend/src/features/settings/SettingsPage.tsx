import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/services/api";
import type { Meta } from "@/types/api";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Field, Input, Select, Table, Td, Th } from "@/components/ui";
import { ErrorBox, KV, Loading, Note, SectionTitle } from "@/components/science";
import { fmt, humanize } from "@/lib/utils";

type Settings = Record<string, string | number>;

const HELP: Record<string, string> = {
  max_qubits_statevector: "Largest state vector accepted (memory 16·2ⁿ bytes).",
  max_qubits_density: "Largest density matrix accepted (memory 16·4ⁿ bytes) — noise, teleportation.",
  memory_budget_mb: "Requests whose estimated memory exceeds this are rejected (HTTP 413).",
  tolerance: "Numerical tolerance for checks (normalisation, rank, positivity).",
  job_timeout_seconds: "Discovery jobs are stopped after this wall-clock time.",
  worker_threads: "Background worker threads (applies after restart).",
  storage_dir: "Directory for compressed state arrays (applies after restart).",
  theme: "UI theme.",
  default_seed: "Default random seed shown in forms.",
  default_noise_channel: "Default noise channel.",
  default_noise_strength: "Default noise strength.",
  default_discovery_budget: "Default candidate budget for discovery.",
};

export default function SettingsPage() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["settings"], queryFn: () => api.get<{ settings: Settings; editable: string[] }>("/api/settings") });
  const meta = useQuery({ queryKey: ["meta"], queryFn: () => api.get<Meta>("/api/meta") });
  const [draft, setDraft] = useState<Settings>({});
  useEffect(() => {
    if (q.data) setDraft(q.data.settings);
  }, [q.data]);
  const save = useMutation({
    mutationFn: () => {
      const body: Settings = {};
      for (const k of q.data!.editable) {
        if (String(draft[k]) !== String(q.data!.settings[k])) {
          const orig = q.data!.settings[k];
          body[k] = typeof orig === "number" ? Number(draft[k]) : draft[k];
        }
      }
      return api.put<{ settings: Settings }>("/api/settings", body);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      qc.invalidateQueries({ queryKey: ["meta"] });
    },
  });

  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const s = q.data!;
  const readOnly = Object.keys(s.settings).filter((k) => !s.editable.includes(k));
  return (
    <div>
      <SectionTitle title="Settings" subtitle="Resource limits and numerical defaults. Changes are stored in the database and take effect immediately unless noted." />
      <div className="grid gap-5 xl:grid-cols-[1fr_420px]">
        <Card>
          <CardHeader>
            <CardTitle>Editable settings</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid gap-3 md:grid-cols-2">
              {s.editable.map((k) => (
                <Field key={k} label={humanize(k)} hint={HELP[k]}>
                  {k === "default_noise_channel" ? (
                    <Select aria-label={k} value={String(draft[k] ?? "")} onChange={(e) => setDraft({ ...draft, [k]: e.target.value })}>
                      {Object.keys(meta.data?.noise_channels ?? { [String(draft[k])]: "" }).map((c) => (
                        <option key={c}>{c}</option>
                      ))}
                    </Select>
                  ) : k === "theme" ? (
                    <Select aria-label={k} value={String(draft[k] ?? "dark")} onChange={(e) => setDraft({ ...draft, [k]: e.target.value })}>
                      <option value="dark">dark</option>
                    </Select>
                  ) : (
                    <Input aria-label={k} value={String(draft[k] ?? "")} onChange={(e) => setDraft({ ...draft, [k]: e.target.value })} />
                  )}
                </Field>
              ))}
            </div>
            <div className="mt-4 flex items-center gap-3">
              <Button onClick={() => save.mutate()} disabled={save.isPending}>
                {save.isPending ? "Saving…" : "Save settings"}
              </Button>
              <Button variant="ghost" onClick={() => setDraft(s.settings)}>
                Reset
              </Button>
              {save.isSuccess && <span className="text-xs text-ok">Saved.</span>}
            </div>
            <div className="mt-3">
              <ErrorBox error={save.error} />
            </div>
          </CardContent>
        </Card>
        <div className="space-y-5">
          <Card>
            <CardHeader>
              <CardTitle>Environment</CardTitle>
            </CardHeader>
            <CardContent>
              <KV
                rows={[
                  ...readOnly.map((k) => [humanize(k), fmt(s.settings[k])] as [string, string]),
                  ["software version", meta.data?.version ?? "—"],
                  ["Qiskit", fmt(meta.data?.independent_libraries.qiskit ?? "not installed")],
                  ["QuTiP", fmt(meta.data?.independent_libraries.qutip ?? "not installed")],
                  ["quimb", fmt(meta.data?.independent_libraries.quimb)],
                ]}
              />
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Memory estimates</CardTitle>
              <CardDescription>Dense complex128 storage of one object; working memory is a small multiple of this.</CardDescription>
            </CardHeader>
            <CardContent>
              <Table>
                <thead>
                  <tr>
                    <Th>Qubits</Th>
                    <Th>Representation</Th>
                    <Th>Estimated MB</Th>
                  </tr>
                </thead>
                <tbody>
                  {(meta.data?.memory_estimates ?? []).map((m) => (
                    <tr key={`${m.representation}-${m.qubits}`}>
                      <Td className="font-mono">{m.qubits}</Td>
                      <Td>{m.representation}</Td>
                      <Td className="font-mono">{fmt(m.estimated_mb, 4)}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </CardContent>
          </Card>
          <Note>All computation is classical simulation on this machine. No quantum hardware is contacted.</Note>
        </div>
      </div>
    </div>
  );
}
