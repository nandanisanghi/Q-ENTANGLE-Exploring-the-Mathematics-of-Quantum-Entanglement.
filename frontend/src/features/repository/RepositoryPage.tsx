import { Fragment, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Copy, Download, Trash2 } from "lucide-react";
import { api } from "@/services/api";
import type { Experiment, Job } from "@/types/api";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Select, Table, Tabs, TabsContent, TabsList, TabsTrigger, Td, Th } from "@/components/ui";
import { EmptyState, ErrorBox, JsonView, Loading, Note, SectionTitle, StatusBadge, useStates } from "@/components/science";
import { downloadText, fmt, humanize, shortId } from "@/lib/utils";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;
const TYPES = ["teleportation", "mbqc", "transformation", "noise", "benchmark"];

export default function RepositoryPage() {
  return (
    <div>
      <SectionTitle title="Research Repository" subtitle="Everything produced in the lab: experiments, states and discovery runs. Search, compare, duplicate (re-run with identical configuration), export or delete." />
      <Tabs defaultValue="experiments">
        <TabsList>
          <TabsTrigger value="experiments">Experiments</TabsTrigger>
          <TabsTrigger value="states">States</TabsTrigger>
          <TabsTrigger value="jobs">Discovery runs</TabsTrigger>
        </TabsList>
        <TabsContent value="experiments">
          <ExperimentsTab />
        </TabsContent>
        <TabsContent value="states">
          <StatesTab />
        </TabsContent>
        <TabsContent value="jobs">
          <JobsTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}

function ExperimentsTab() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [open, setOpen] = useState<string | null>(null);
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (type) params.set("type", type);
  const list = useQuery({ queryKey: ["experiments", q, type], queryFn: () => api.get<Experiment[]>(`/api/experiments?${params}`) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["experiments"] });
  const del = useMutation({ mutationFn: (id: string) => api.del(`/api/experiments/${id}`), onSuccess: refresh });
  const dup = useMutation({ mutationFn: (id: string) => api.post<Experiment>(`/api/experiments/${id}/duplicate`), onSuccess: refresh });
  const compare = useMutation({ mutationFn: () => api.post<Any>("/api/experiments/compare", { ids: picked }) });
  const exportAs = async (id: string, format: "json" | "csv" | "markdown") => {
    const body = await api.text(`/api/experiments/${id}/export?format=${format}`);
    const ext = { json: "json", csv: "csv", markdown: "md" }[format];
    downloadText(`experiment_${id}.${ext}`, typeof body === "string" ? body : JSON.stringify(body, null, 2));
  };
  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="flex flex-wrap items-center gap-2 pt-4">
          <Input aria-label="Search experiments" placeholder="Search by name…" value={q} onChange={(e) => setQ(e.target.value)} className="w-64" />
          <Select aria-label="Experiment type" value={type} onChange={(e) => setType(e.target.value)} className="w-48">
            <option value="">all types</option>
            {TYPES.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </Select>
          <div className="flex-1" />
          <Button size="sm" variant="secondary" disabled={picked.length < 2 || compare.isPending} onClick={() => compare.mutate()}>
            Compare selected ({picked.length})
          </Button>
        </CardContent>
      </Card>
      <ErrorBox error={compare.error ?? del.error ?? dup.error} />
      {compare.data && <CompareView data={compare.data} />}
      <Card>
        <CardContent className="pt-4">
          {list.isLoading ? (
            <Loading />
          ) : list.data?.length ? (
            <Table>
              <thead>
                <tr>
                  <Th />
                  <Th>Name</Th>
                  <Th>Type</Th>
                  <Th>Qubits</Th>
                  <Th>Headline</Th>
                  <Th>Verification</Th>
                  <Th>Created</Th>
                  <Th>Actions</Th>
                </tr>
              </thead>
              <tbody>
                {list.data.map((e) => (
                  <Fragment key={e.id}>
                    <tr className="hover:bg-lab-850">
                      <Td>
                        <input
                          type="checkbox"
                          aria-label={`select ${e.name}`}
                          className="accent-cyan"
                          checked={picked.includes(e.id)}
                          onChange={(ev) => setPicked(ev.target.checked ? [...picked, e.id] : picked.filter((x) => x !== e.id))}
                        />
                      </Td>
                      <Td className="cursor-pointer" onClick={() => setOpen(open === e.id ? null : e.id)}>
                        {e.name} <span className="text-muted">{shortId(e.id)}</span>
                      </Td>
                      <Td>{e.experiment_type}</Td>
                      <Td>{e.num_qubits ?? "—"}</Td>
                      <Td className="font-mono text-[11px]">
                        {Object.entries(e.headline)
                          .slice(0, 3)
                          .map(([k, v]) => `${humanize(k)}: ${fmt(v, 5)}`)
                          .join(" · ")}
                      </Td>
                      <Td>
                        <StatusBadge status={e.verification_status} />
                      </Td>
                      <Td className="text-[11px] text-muted">{e.created_at.slice(0, 19).replace("T", " ")}</Td>
                      <Td>
                        <div className="flex gap-1">
                          <Button size="icon" variant="ghost" title="Duplicate (re-run identical configuration)" aria-label="Duplicate" onClick={() => dup.mutate(e.id)}>
                            <Copy className="h-3.5 w-3.5" />
                          </Button>
                          <Button size="icon" variant="ghost" title="Export JSON" aria-label="Export JSON" onClick={() => exportAs(e.id, "json")}>
                            <Download className="h-3.5 w-3.5" />
                          </Button>
                          <Button size="sm" variant="ghost" onClick={() => exportAs(e.id, "csv")}>
                            CSV
                          </Button>
                          {e.experiment_type === "benchmark" && (
                            <Button size="sm" variant="ghost" onClick={() => exportAs(e.id, "markdown")}>
                              MD
                            </Button>
                          )}
                          <Button size="icon" variant="ghost" aria-label="Delete experiment" onClick={() => confirm(`Delete experiment ${e.name}?`) && del.mutate(e.id)}>
                            <Trash2 className="h-3.5 w-3.5" />
                          </Button>
                        </div>
                      </Td>
                    </tr>
                    {open === e.id && (
                      <tr>
                        <Td colSpan={8}>
                          <ExperimentDetail id={e.id} />
                        </Td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </Table>
          ) : (
            <EmptyState title={q || type ? "No experiments match the filter" : "No experiments yet"}>Run teleportation, MBQC, transformation, noise or benchmark experiments to populate the repository.</EmptyState>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function ExperimentDetail({ id }: { id: string }) {
  const q = useQuery({ queryKey: ["experiment", id], queryFn: () => api.get<Experiment>(`/api/experiments/${id}`) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <div className="grid gap-3 lg:grid-cols-2">
      <div>
        <div className="mb-1 text-[11px] text-muted">Configuration</div>
        <JsonView data={q.data!.configuration} />
      </div>
      <div>
        <div className="mb-1 text-[11px] text-muted">Results</div>
        <JsonView data={q.data!.results} />
      </div>
    </div>
  );
}

function CompareView({ data }: { data: Any }) {
  const exps: Experiment[] = data.experiments;
  return (
    <Card data-testid="compare-view">
      <CardHeader>
        <CardTitle>Comparison of {exps.length} experiments</CardTitle>
        <CardDescription>
          {data.identical_configuration_identical_results === true
            ? "Identical configurations reproduced identical headline results."
            : data.identical_configuration_identical_results === false
              ? "Identical configurations but differing results — check seeds."
              : "Configurations differ (see below)."}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <Table>
          <thead>
            <tr>
              <Th>Metric</Th>
              {exps.map((e) => (
                <Th key={e.id}>
                  {e.name} <span className="text-muted">{shortId(e.id)}</span>
                </Th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.metrics.map((row: Any) => (
              <tr key={row.metric}>
                <Td>{humanize(row.metric)}</Td>
                {exps.map((e) => (
                  <Td key={e.id} className="font-mono">
                    {fmt(row[e.id], 8)}
                  </Td>
                ))}
              </tr>
            ))}
          </tbody>
        </Table>
        {data.configuration_differences.length > 0 && (
          <>
            <div className="text-[11px] text-muted">Configuration differences</div>
            <Table>
              <tbody>
                {data.configuration_differences.map((row: Any) => (
                  <tr key={row.parameter}>
                    <Td>{row.parameter}</Td>
                    {exps.map((e) => (
                      <Td key={e.id} className="font-mono text-[11px]">
                        {JSON.stringify(row[e.id])}
                      </Td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </Table>
          </>
        )}
      </CardContent>
    </Card>
  );
}

function StatesTab() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [source, setSource] = useState("");
  const params = `${q ? `&q=${encodeURIComponent(q)}` : ""}${source ? `&source=${source}` : ""}`;
  const states = useStates(params);
  const del = useMutation({ mutationFn: (id: string) => api.del(`/api/states/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["states"] }) });
  return (
    <Card>
      <CardHeader className="flex-row flex-wrap items-center gap-2">
        <Input aria-label="Search states" placeholder="Search name or family…" value={q} onChange={(e) => setQ(e.target.value)} className="w-64" />
        <Select aria-label="State source" value={source} onChange={(e) => setSource(e.target.value)} className="w-44">
          <option value="">all sources</option>
          {["lab", "upload", "discovery"].map((s) => (
            <option key={s}>{s}</option>
          ))}
        </Select>
        <span className="text-xs text-muted">{states.data?.total ?? 0} states</span>
      </CardHeader>
      <CardContent>
        <ErrorBox error={del.error} />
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
                <Th>Method</Th>
                <Th>Seed</Th>
                <Th>Checksum</Th>
                <Th>Created</Th>
                <Th />
              </tr>
            </thead>
            <tbody>
              {states.data.items.map((s) => (
                <tr key={s.id}>
                  <Td>
                    <Link className="text-cyan hover:underline" to={`/explorer?state=${s.id}`}>
                      {s.name}
                    </Link>
                  </Td>
                  <Td>{s.family}</Td>
                  <Td>{s.qubit_count}</Td>
                  <Td>{s.source}</Td>
                  <Td>{s.generation_method}</Td>
                  <Td className="font-mono">{s.random_seed ?? "—"}</Td>
                  <Td className="font-mono text-[10px] text-muted">{s.checksum.slice(0, 12)}</Td>
                  <Td className="text-[11px] text-muted">{s.created_at.slice(0, 19).replace("T", " ")}</Td>
                  <Td>
                    <Button size="icon" variant="ghost" aria-label="Delete state" onClick={() => confirm(`Delete state ${s.name}?`) && del.mutate(s.id)}>
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        ) : (
          <EmptyState title="No states match" />
        )}
      </CardContent>
    </Card>
  );
}

function JobsTab() {
  const jobs = useQuery({ queryKey: ["jobs"], queryFn: () => api.get<Job[]>("/api/discovery") });
  return (
    <Card>
      <CardContent className="pt-4">
        {jobs.isLoading ? (
          <Loading />
        ) : jobs.data?.length ? (
          <Table>
            <thead>
              <tr>
                <Th>Job</Th>
                <Th>Configuration</Th>
                <Th>Accepted / rejected</Th>
                <Th>Status</Th>
                <Th>Created</Th>
              </tr>
            </thead>
            <tbody>
              {jobs.data.map((j) => (
                <tr key={j.id}>
                  <Td>
                    {j.name} <span className="text-muted">{shortId(j.id)}</span>
                  </Td>
                  <Td className="max-w-md font-mono text-[10.5px] text-muted">{JSON.stringify(j.configuration)}</Td>
                  <Td className="font-mono">
                    {j.accepted_count ?? 0} / {j.rejected_count ?? 0}
                  </Td>
                  <Td>
                    <StatusBadge status={j.status} />
                  </Td>
                  <Td className="text-[11px] text-muted">{j.created_at.slice(0, 19).replace("T", " ")}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        ) : (
          <EmptyState title="No discovery runs yet" />
        )}
        <div className="mt-3">
          <Note>
            Open a run in the <Link className="text-cyan underline" to="/discovery">Discovery Studio</Link> to inspect candidates, re-rank, attach literature references and export.
          </Note>
        </div>
      </CardContent>
    </Card>
  );
}
