import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/services/api";
import type { Experiment } from "@/types/api";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Checkbox, Select, Table, Td, Th } from "@/components/ui";
import { EmptyState, ErrorBox, Loading, Note, SectionTitle, Stat, StatusBadge } from "@/components/science";
import { downloadText, fmt, shortId } from "@/lib/utils";

interface Row {
  group: string;
  benchmark: string;
  quantity: string;
  known_baseline: unknown;
  result: unknown;
  absolute_difference: number | null;
  relative_difference: number | null;
  uncertainty: number;
  status: string;
  baseline_source: string;
  limitations: string;
}
interface Report {
  software_version: string;
  runtime_seconds: number;
  fast_mode: boolean;
  summary: Record<string, number>;
  rows: Row[];
  disclaimers: string[];
  markdown: string;
}

export default function BenchmarksPage() {
  const qc = useQueryClient();
  const [fast, setFast] = useState(true);
  const [selected, setSelected] = useState("");
  const [group, setGroup] = useState("");
  const history = useQuery({ queryKey: ["experiments", "", "benchmark"], queryFn: () => api.get<Experiment[]>("/api/experiments?type=benchmark") });
  const run = useMutation({
    mutationFn: () => api.post<Experiment>("/api/benchmarks/run", { fast }),
    onSuccess: (e) => {
      setSelected(e.id);
      qc.invalidateQueries({ queryKey: ["experiments"] });
    },
  });
  const id = selected || history.data?.[0]?.id || "";
  const exp = useQuery({ queryKey: ["experiment", id], enabled: !!id, queryFn: () => api.get<Experiment>(`/api/experiments/${id}`) });
  const rep = exp.data?.results as Report | undefined;
  const rows = useMemo(() => (rep?.rows ?? []).filter((r) => !group || r.group === group), [rep, group]);
  const groups = useMemo(() => [...new Set((rep?.rows ?? []).map((r) => r.group))], [rep]);

  return (
    <div>
      <SectionTitle
        title="Benchmarks"
        subtitle="Reproduces known analytic and literature values (entropies, tangles, geometric measure, LC-class counts, teleportation fidelities, noise thresholds, preparation costs) and reports the deviation of each computed value from its baseline."
      />
      <Card className="mb-5">
        <CardContent className="flex flex-wrap items-center gap-4 pt-4">
          <Checkbox label="fast mode (smaller n; full mode adds n = 6 states and the n = 7 LC-class count)" checked={fast} onChange={setFast} />
          <Button onClick={() => run.mutate()} disabled={run.isPending}>
            {run.isPending ? "Running benchmark suite…" : "Run benchmark suite"}
          </Button>
          {history.data && history.data.length > 0 && (
            <Select aria-label="Benchmark run" value={id} onChange={(e) => setSelected(e.target.value)} className="w-80">
              {history.data.map((h) => (
                <option key={h.id} value={h.id}>
                  {h.created_at.slice(0, 19).replace("T", " ")} · {shortId(h.id)} · {fmt(h.headline.match)} match / {fmt(h.headline.mismatch)} mismatch
                </option>
              ))}
            </Select>
          )}
        </CardContent>
        <CardContent>
          <ErrorBox error={run.error} />
        </CardContent>
      </Card>

      {!id ? (
        <EmptyState title="No benchmark runs yet">Press “Run benchmark suite”. The fast suite takes a few seconds to a minute.</EmptyState>
      ) : exp.isLoading || !rep ? (
        exp.error ? <ErrorBox error={exp.error} /> : <Loading />
      ) : (
        <div className="space-y-4" data-testid="benchmark-report">
          <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
            <Stat label="Match" value={rep.summary.match ?? 0} accent="ok" />
            <Stat label="Mismatch" value={rep.summary.mismatch ?? 0} accent="violet" />
            <Stat label="No baseline" value={rep.summary.no_baseline ?? 0} accent="warn" />
            <Stat label="Runtime" value={`${fmt(rep.runtime_seconds, 3)} s`} sub="classical simulation time" />
            <Stat label="Mode" value={rep.fast_mode ? "fast" : "full"} sub={`v${rep.software_version}`} />
          </div>
          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <div>
                <CardTitle>Results</CardTitle>
                <CardDescription>Match ⇔ |result − baseline| ≤ stated uncertainty.</CardDescription>
              </div>
              <div className="flex gap-2">
                <Select aria-label="Benchmark group" value={group} onChange={(e) => setGroup(e.target.value)} className="w-44">
                  <option value="">all groups</option>
                  {groups.map((g) => (
                    <option key={g}>{g}</option>
                  ))}
                </Select>
                <Button size="sm" variant="outline" onClick={() => downloadText(`benchmarks_${id}.md`, rep.markdown, "text/markdown")}>
                  Export Markdown
                </Button>
              </div>
            </CardHeader>
            <CardContent>
              <div className="max-h-[560px] overflow-auto">
                <Table>
                  <thead>
                    <tr>
                      <Th>Group</Th>
                      <Th>Benchmark</Th>
                      <Th>Quantity</Th>
                      <Th>Baseline</Th>
                      <Th>Result</Th>
                      <Th>|Δ|</Th>
                      <Th>Tolerance</Th>
                      <Th>Status</Th>
                      <Th>Source</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r, i) => (
                      <tr key={i} title={r.limitations}>
                        <Td>{r.group}</Td>
                        <Td>{r.benchmark}</Td>
                        <Td className="text-muted">{r.quantity}</Td>
                        <Td className="font-mono">{fmt(r.known_baseline, 8)}</Td>
                        <Td className="font-mono">{fmt(r.result, 8)}</Td>
                        <Td className="font-mono">{r.absolute_difference === null ? "—" : fmt(Math.abs(r.absolute_difference), 3)}</Td>
                        <Td className="font-mono">{fmt(r.uncertainty, 3)}</Td>
                        <Td>
                          <StatusBadge status={r.status} />
                        </Td>
                        <Td className="max-w-xs text-[10.5px] text-muted">{r.baseline_source}</Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
              </div>
            </CardContent>
          </Card>
          {rep.disclaimers.map((d) => (
            <Note key={d} tone="warn">
              {d}
            </Note>
          ))}
        </div>
      )}
    </div>
  );
}
