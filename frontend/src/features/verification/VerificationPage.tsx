import { Fragment, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/services/api";
import type { Candidate, Check, VerificationResult } from "@/types/api";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Field, Select, Table, Td, Th } from "@/components/ui";
import { EmptyState, ErrorBox, JsonView, Loading, Note, SectionTitle, Stat, StatePicker, StatusBadge } from "@/components/science";
import { humanize, shortId } from "@/lib/utils";

interface Report extends Check {
  id: string;
  run_id: string;
  candidate_id: string | null;
  state_id: string | null;
  experiment_id: string | null;
  created_at: string;
}

const RESULTS = ["verified_analytically", "verified_numerically", "partially_verified", "failed_verification", "not_yet_verified"];

export default function VerificationPage() {
  const qc = useQueryClient();
  const [filter, setFilter] = useState("");
  const [stateId, setStateId] = useState("");
  const summary = useQuery({ queryKey: ["verif-summary"], queryFn: () => api.get<{ checks_by_result: Record<string, number>; runs: number; queue_length: number }>("/api/verification/summary") });
  const queue = useQuery({ queryKey: ["verif-queue"], queryFn: () => api.get<Candidate[]>("/api/verification/queue") });
  const reports = useQuery({ queryKey: ["verif-reports", filter], queryFn: () => api.get<Report[]>(`/api/verification/reports${filter ? `?result=${filter}` : ""}`) });
  const refresh = () => ["verif-summary", "verif-queue", "verif-reports", "cands", "dashboard"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
  const runState = useMutation({ mutationFn: () => api.post<VerificationResult>("/api/verification/run", { state_id: stateId }), onSuccess: refresh });
  const runCand = useMutation({ mutationFn: (id: string) => api.post<VerificationResult>("/api/verification/run", { candidate_id: id }), onSuccess: refresh });
  const runs = useMemo(() => {
    const m = new Map<string, Report[]>();
    for (const r of reports.data ?? []) m.set(r.run_id, [...(m.get(r.run_id) ?? []), r]);
    return [...m.entries()];
  }, [reports.data]);

  const s = summary.data?.checks_by_result ?? {};
  return (
    <div>
      <SectionTitle
        title="Verification Center"
        subtitle="Claims are re-checked by independent code paths: exact SymPy arithmetic, loop-based partial traces, Qiskit circuit simulation and Pauli expectation values, optional QuTiP, and analytic graph-state formulas. Each check states its method, evidence and tolerance."
      />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Verification runs" value={summary.data?.runs ?? "—"} />
        <Stat label="Analytic checks" value={s.verified_analytically ?? 0} accent="ok" />
        <Stat label="Numerical checks" value={s.verified_numerically ?? 0} />
        <Stat label="Partial" value={s.partially_verified ?? 0} accent="warn" />
        <Stat label="Failed" value={s.failed_verification ?? 0} accent="violet" />
        <Stat label="Queue (unverified candidates)" value={summary.data?.queue_length ?? "—"} accent="warn" />
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Verify a stored state</CardTitle>
            <CardDescription>Normalisation, preparation circuit (Qiskit), partial traces, entropies, stabilizer/graph structure, symmetry, GME.</CardDescription>
          </CardHeader>
          <CardContent className="flex items-end gap-2">
            <Field label="State" className="flex-1">
              <StatePicker value={stateId} onChange={setStateId} maxQubits={10} />
            </Field>
            <Button onClick={() => runState.mutate()} disabled={!stateId || runState.isPending}>
              {runState.isPending ? "Verifying…" : "Verify"}
            </Button>
          </CardContent>
          <CardContent>
            <ErrorBox error={runState.error} />
            {runState.data && <ChecksTable checks={runState.data.checks} overall={runState.data.overall} />}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Verification queue</CardTitle>
            <CardDescription>Accepted discovery candidates that have not been verified yet.</CardDescription>
          </CardHeader>
          <CardContent>
            {queue.isLoading ? (
              <Loading />
            ) : queue.data?.length ? (
              <div className="max-h-72 overflow-y-auto">
                <Table>
                  <tbody>
                    {queue.data.map((c) => (
                      <tr key={c.id}>
                        <Td>
                          {c.name ?? shortId(c.id)} <span className="text-muted">job {shortId(c.job_id)}</span>
                        </Td>
                        <Td>
                          <StatusBadge status={c.classification_status} />
                        </Td>
                        <Td className="text-right">
                          <Button size="sm" variant="secondary" onClick={() => runCand.mutate(c.id)} disabled={runCand.isPending}>
                            Verify
                          </Button>
                        </Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
              </div>
            ) : (
              <EmptyState title="Queue is empty">Run a discovery job to produce candidates.</EmptyState>
            )}
            <ErrorBox error={runCand.error} />
            {runCand.data && <ChecksTable checks={runCand.data.checks} overall={runCand.data.overall} />}
          </CardContent>
        </Card>
      </div>

      <Card className="mt-5">
        <CardHeader className="flex-row items-center justify-between">
          <div>
            <CardTitle>Verification reports</CardTitle>
            <CardDescription>Grouped by run. Filter to see failed or unresolved checks.</CardDescription>
          </div>
          <Select aria-label="Filter by result" value={filter} onChange={(e) => setFilter(e.target.value)} className="w-56">
            <option value="">all results</option>
            {RESULTS.map((r) => (
              <option key={r} value={r}>
                {humanize(r)}
              </option>
            ))}
          </Select>
        </CardHeader>
        <CardContent className="space-y-4">
          {reports.isLoading ? (
            <Loading />
          ) : runs.length ? (
            runs.map(([runId, checks]) => (
              <div key={runId} className="rounded-lg border border-lab-700 p-3">
                <div className="mb-2 text-[11px] text-muted">
                  run {shortId(runId)} · {checks[0].state_id ? `state ${shortId(checks[0].state_id)}` : ""} {checks[0].candidate_id ? `candidate ${shortId(checks[0].candidate_id)}` : ""}{" "}
                  {checks[0].experiment_id ? `experiment ${shortId(checks[0].experiment_id)}` : ""} · {checks[0].created_at}
                </div>
                <ChecksTable checks={checks} />
              </div>
            ))
          ) : (
            <EmptyState title={filter ? `No ${humanize(filter)} checks` : "No verification reports yet"} />
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export function ChecksTable({ checks, overall }: { checks: Check[]; overall?: string }) {
  const [open, setOpen] = useState<number | null>(null);
  return (
    <div className="mt-2" data-testid="checks-table">
      {overall && (
        <div className="mb-2 flex items-center gap-2 text-xs">
          overall: <StatusBadge status={overall} />
        </div>
      )}
      <Table>
        <thead>
          <tr>
            <Th>Claim</Th>
            <Th>Method</Th>
            <Th>Tolerance</Th>
            <Th>Result</Th>
          </tr>
        </thead>
        <tbody>
          {checks.map((c, i) => (
            <Fragment key={i}>
              <tr className="cursor-pointer hover:bg-lab-850" onClick={() => setOpen(open === i ? null : i)}>
                <Td className="text-[11px]">{c.claim}</Td>
                <Td className="text-[11px] text-muted">{c.method}</Td>
                <Td className="font-mono text-[11px]">{c.tolerance ?? "exact"}</Td>
                <Td>
                  <StatusBadge status={c.result} />
                </Td>
              </tr>
              {open === i && (
                <tr>
                  <Td colSpan={4}>
                    <div className="space-y-2">
                      <p className="text-[11px] text-muted">Definition: {c.definition}</p>
                      <JsonView data={c.evidence} max={220} />
                      {c.limitations.length > 0 && <Note tone="warn">{c.limitations.join(" ")}</Note>}
                    </div>
                  </Td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </Table>
    </div>
  );
}
