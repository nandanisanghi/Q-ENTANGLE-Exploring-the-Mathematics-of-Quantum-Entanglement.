import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Download, Square, Trash2 } from "lucide-react";
import { api } from "@/services/api";
import type { Candidate, Job, Meta, VerificationResult } from "@/types/api";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Checkbox, Field, Input, Progress, Select, Table, Td, Textarea, Th } from "@/components/ui";
import { EmptyState, ErrorBox, JsonView, KV, Loading, Note, SectionTitle, StatusBadge } from "@/components/science";
import { downloadText, fmt, humanize, shortId } from "@/lib/utils";

const STRATEGY_INFO: Record<string, string> = {
  circuit: "Random brickwork circuits (seeded), entangling gates from {cx, cz, crx, cry}.",
  graph: "Graph states over random / structured graphs; LC-orbit dedupe.",
  hypergraph: "Hypergraph states with random 3-edges (non-stabilizer).",
  symmetry: "Permutation-symmetric superpositions of Dicke states.",
  optimization: "Variational ansatz optimised for a target objective (L-BFGS-B + BFGS polish, or evolutionary).",
};

export default function DiscoveryPage() {
  const qc = useQueryClient();
  const meta = useQuery({ queryKey: ["meta"], queryFn: () => api.get<Meta>("/api/meta") });
  const jobs = useQuery({ queryKey: ["jobs"], queryFn: () => api.get<Job[]>("/api/discovery"), refetchInterval: (q) => ((q.state.data ?? []).some((j) => j.status === "running" || j.status === "queued") ? 1500 : false) });
  const [jobId, setJobId] = useState<string>("");
  const [cfg, setCfg] = useState({ name: "discovery run", num_qubits: 4, budget: 12, seed: 1234, max_depth: 6, max_preparation_depth: "", require_gme: true });
  const [strategies, setStrategies] = useState<string[]>(["graph", "circuit"]);
  const [objective, setObjective] = useState("k_uniform");
  const [optMethod, setOptMethod] = useState("lbfgs");
  const [objK, setObjK] = useState("2");
  const [objTargets, setObjTargets] = useState('{"1": 1.0, "2": 2.0}');
  const [noiseP, setNoiseP] = useState("0.05");

  useEffect(() => {
    if (!jobId && jobs.data?.length) setJobId(jobs.data[0].id);
  }, [jobs.data, jobId]);

  const start = useMutation({
    mutationFn: () =>
      api.post<Job>("/api/discovery/start", {
        name: cfg.name,
        num_qubits: cfg.num_qubits,
        strategies,
        budget: cfg.budget,
        seed: cfg.seed,
        max_depth: cfg.max_depth,
        max_preparation_depth: cfg.max_preparation_depth ? Number(cfg.max_preparation_depth) : null,
        require_gme: cfg.require_gme,
        noise_probe: { channel: "depolarizing", p: Number(noiseP) },
        strategy_options: strategies.includes("optimization") ? { optimization: { method: optMethod, objective: buildObjective(objective, objK, objTargets) } } : undefined,
      }),
    onSuccess: (j) => {
      setJobId(j.id);
      qc.invalidateQueries({ queryKey: ["jobs"] });
    },
  });

  return (
    <div>
      <SectionTitle
        title="Discovery Studio"
        subtitle="Search for multipartite states with distinctive entanglement structure. Every candidate is validated, deduplicated against earlier candidates and classified against the reference catalogue. Matching nothing in the catalogue means only “potentially unexplored candidate” — never a novelty claim."
      />
      <div className="grid gap-5 xl:grid-cols-[360px_1fr]">
        <Card>
          <CardHeader>
            <CardTitle>Search configuration</CardTitle>
            <CardDescription>Runs as a background job; can be stopped at any time.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <Field label="Run name">
              <Input value={cfg.name} onChange={(e) => setCfg({ ...cfg, name: e.target.value })} />
            </Field>
            <div className="grid grid-cols-2 gap-2">
              <Field label="Qubits" hint={`2 – ${meta.data?.limits.max_discovery_qubits ?? 8}`}>
                <Input type="number" aria-label="Qubits" min={2} max={meta.data?.limits.max_discovery_qubits ?? 8} value={cfg.num_qubits} onChange={(e) => setCfg({ ...cfg, num_qubits: Number(e.target.value) })} />
              </Field>
              <Field label="Candidate budget">
                <Input type="number" aria-label="Candidate budget" min={1} max={500} value={cfg.budget} onChange={(e) => setCfg({ ...cfg, budget: Number(e.target.value) })} />
              </Field>
              <Field label="Seed">
                <Input type="number" value={cfg.seed} onChange={(e) => setCfg({ ...cfg, seed: Number(e.target.value) })} />
              </Field>
              <Field label="Max circuit depth">
                <Input type="number" value={cfg.max_depth} onChange={(e) => setCfg({ ...cfg, max_depth: Number(e.target.value) })} />
              </Field>
              <Field label="Max preparation depth" hint="blank = no limit">
                <Input value={cfg.max_preparation_depth} onChange={(e) => setCfg({ ...cfg, max_preparation_depth: e.target.value.replace(/\D/g, "") })} />
              </Field>
              <Field label="Robustness probe p" hint="depolarizing">
                <Input value={noiseP} onChange={(e) => setNoiseP(e.target.value)} />
              </Field>
            </div>
            <div>
              <div className="mb-1.5 text-xs font-medium text-ink/90">Strategies</div>
              <div className="space-y-1.5">
                {(meta.data?.discovery_strategies ?? Object.keys(STRATEGY_INFO)).map((s) => (
                  <div key={s}>
                    <Checkbox label={s} checked={strategies.includes(s)} onChange={(v) => setStrategies(v ? [...strategies, s] : strategies.filter((x) => x !== s))} />
                    <p className="ml-6 text-[10.5px] text-muted">{STRATEGY_INFO[s]}</p>
                  </div>
                ))}
              </div>
            </div>
            {strategies.includes("optimization") && (
              <div className="grid grid-cols-2 gap-2">
                <Field label="Objective">
                  <Select value={objective} onChange={(e) => setObjective(e.target.value)}>
                    {["k_uniform", "max_entanglement", "entropy_profile", "schmidt_ranks"].map((o) => (
                      <option key={o}>{o}</option>
                    ))}
                  </Select>
                </Field>
                <Field label="Optimiser">
                  <Select value={optMethod} onChange={(e) => setOptMethod(e.target.value)}>
                    <option value="lbfgs">L-BFGS-B</option>
                    <option value="evolutionary">evolutionary</option>
                  </Select>
                </Field>
              </div>
            )}
            {strategies.includes("optimization") && objective === "k_uniform" && (
              <Field label="k (target uniformity)" hint="every k-qubit marginal maximally mixed; k ≤ n/2">
                <Input value={objK} onChange={(e) => setObjK(e.target.value.replace(/\D/g, ""))} />
              </Field>
            )}
            {strategies.includes("optimization") && (objective === "entropy_profile" || objective === "schmidt_ranks") && (
              <Field label={objective === "entropy_profile" ? "Target mean entropy per cut size (JSON {size: ebits})" : "Target Schmidt rank per cut size (JSON {size: rank})"}>
                <Input value={objTargets} onChange={(e) => setObjTargets(e.target.value)} />
              </Field>
            )}
            <Checkbox label="Reject states that are not genuinely multipartite entangled" checked={cfg.require_gme} onChange={(v) => setCfg({ ...cfg, require_gme: v })} />
            <Button className="w-full" onClick={() => start.mutate()} disabled={!strategies.length || start.isPending}>
              {start.isPending ? "Starting…" : "Start discovery"}
            </Button>
            <ErrorBox error={start.error} />
          </CardContent>
        </Card>

        <div className="min-w-0 space-y-5">
          <Card>
            <CardHeader>
              <CardTitle>Discovery jobs</CardTitle>
            </CardHeader>
            <CardContent>
              {jobs.isLoading ? (
                <Loading />
              ) : jobs.data?.length ? (
                <div className="max-h-56 overflow-y-auto">
                  <Table>
                    <thead>
                      <tr>
                        <Th>Job</Th>
                        <Th>n</Th>
                        <Th>Strategies</Th>
                        <Th>Progress</Th>
                        <Th>Accepted / rejected</Th>
                        <Th>Status</Th>
                      </tr>
                    </thead>
                    <tbody>
                      {jobs.data.map((j) => (
                        <tr key={j.id} onClick={() => setJobId(j.id)} className={j.id === jobId ? "bg-lab-800/60" : "cursor-pointer hover:bg-lab-850"}>
                          <Td>
                            {j.name} <span className="text-muted">{shortId(j.id)}</span>
                          </Td>
                          <Td>{j.configuration.num_qubits}</Td>
                          <Td>{(j.configuration.strategies ?? []).join(", ")}</Td>
                          <Td className="w-32">
                            <Progress value={j.progress * 100} />
                          </Td>
                          <Td className="font-mono">
                            {j.accepted_count ?? 0} / {j.rejected_count ?? 0}
                          </Td>
                          <Td>
                            <StatusBadge status={j.status} />
                          </Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                </div>
              ) : (
                <EmptyState title="No discovery jobs yet">Configure a search and press “Start discovery”.</EmptyState>
              )}
            </CardContent>
          </Card>
          {jobId && <JobView jobId={jobId} onDeleted={() => setJobId("")} />}
        </div>
      </div>
    </div>
  );
}

function buildObjective(type: string, k: string, targets: string): Record<string, unknown> {
  if (type === "k_uniform") return { type, k: Number(k) };
  if (type === "entropy_profile" || type === "schmidt_ranks") {
    let parsed: unknown;
    try {
      parsed = JSON.parse(targets);
    } catch {
      throw new Error("objective targets must be valid JSON, e.g. {\"1\": 1, \"2\": 2}");
    }
    return { type, targets: parsed };
  }
  return { type };
}

function JobView({ jobId, onDeleted }: { jobId: string; onDeleted: () => void }) {
  const qc = useQueryClient();
  const job = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => api.get<Job>(`/api/discovery/${jobId}`),
    refetchInterval: (q) => (q.state.data && ["running", "queued"].includes(q.state.data.status) ? 1000 : false),
  });
  const running = job.data ? ["running", "queued"].includes(job.data.status) : false;
  const cands = useQuery({ queryKey: ["cands", jobId], queryFn: () => api.get<Candidate[]>(`/api/discovery/${jobId}/candidates`), refetchInterval: running ? 2000 : false });
  // When the job leaves the running state, final scores (diversity, weighted score) have just been
  // written: refetch candidates and the job list so the table never shows the pre-finalisation snapshot.
  const prevRunning = useRef(running);
  useEffect(() => {
    if (prevRunning.current && !running) {
      qc.invalidateQueries({ queryKey: ["cands", jobId] });
      qc.invalidateQueries({ queryKey: ["jobs"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    }
    prevRunning.current = running;
  }, [running, jobId, qc]);
  const [weights, setWeights] = useState<Record<string, number> | null>(null);
  const [showRejected, setShowRejected] = useState(true);
  const [selected, setSelected] = useState<string | null>(null);
  useEffect(() => {
    if (job.data?.summary?.weights && !weights) setWeights(job.data.summary.weights);
  }, [job.data, weights]);
  useEffect(() => {
    setWeights(null);
    setSelected(null);
  }, [jobId]);

  const stop = useMutation({ mutationFn: () => api.post<Job>(`/api/discovery/${jobId}/stop`), onSuccess: () => qc.invalidateQueries({ queryKey: ["job", jobId] }) });
  const del = useMutation({
    mutationFn: () => api.del(`/api/discovery/${jobId}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["jobs"] });
      onDeleted();
    },
  });
  const rerank = useMutation({
    mutationFn: () => api.post<Candidate[]>(`/api/discovery/${jobId}/rerank`, { weights }),
    onSuccess: (data) => qc.setQueryData(["cands", jobId], data),
  });
  const exportAs = async (format: "json" | "csv") => {
    const body = await api.text(`/api/discovery/${jobId}/export?format=${format}`);
    downloadText(`discovery_${jobId}.${format}`, typeof body === "string" ? body : JSON.stringify(body, null, 2), format === "json" ? "application/json" : "text/csv");
  };

  if (job.isLoading) return <Loading />;
  if (job.error) return <ErrorBox error={job.error} />;
  const j = job.data!;
  const defs: Record<string, string> = j.summary?.score_definitions ?? {};
  const list = (cands.data ?? []).filter((c) => showRejected || c.accepted);
  return (
    <>
      <Card data-testid="job-view">
        <CardHeader className="flex-row items-start justify-between">
          <div>
            <CardTitle>
              {j.name} <span className="font-mono text-xs text-muted">{j.id}</span>
            </CardTitle>
            <CardDescription>{j.message ?? ""}</CardDescription>
          </div>
          <div className="flex gap-2">
            {running && (
              <Button size="sm" variant="destructive" onClick={() => stop.mutate()}>
                <Square className="h-3.5 w-3.5" /> Stop
              </Button>
            )}
            <Button size="sm" variant="outline" onClick={() => exportAs("json")} disabled={running}>
              <Download className="h-3.5 w-3.5" /> JSON
            </Button>
            <Button size="sm" variant="outline" onClick={() => exportAs("csv")} disabled={running}>
              <Download className="h-3.5 w-3.5" /> CSV
            </Button>
            {!running && (
              <Button size="sm" variant="ghost" aria-label="Delete job" onClick={() => confirm("Delete this discovery job and its candidates?") && del.mutate()}>
                <Trash2 className="h-3.5 w-3.5" />
              </Button>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex items-center gap-3">
            <Progress value={j.progress * 100} className="flex-1" />
            <span className="font-mono text-xs text-muted">{fmt(j.progress * 100, 3)}%</span>
            <StatusBadge status={j.status} />
          </div>
          {j.error_message && <ErrorBox error={{ message: j.error_message, code: j.status }} />}
          <ErrorBox error={stop.error ?? del.error} />
          <KV
            rows={[
              ["configuration", JSON.stringify(j.configuration)],
              ["runtime", j.summary?.runtime_seconds !== undefined ? `${fmt(j.summary.runtime_seconds, 4)} s` : "—"],
            ]}
          />
        </CardContent>
      </Card>

      {weights && (
        <Card>
          <CardHeader>
            <CardTitle>Multi-objective ranking</CardTitle>
            <CardDescription>Weighted score = Σ wᵢ·scoreᵢ / Σ wᵢ. Adjust weights and re-rank; every component score is exposed below.</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              {Object.entries(weights).map(([k, v]) => (
                <div key={k} title={defs[k]}>
                  <div className="flex justify-between text-[11px]">
                    <span className="text-ink/90">{humanize(k)}</span>
                    <span className="font-mono text-cyan">{v.toFixed(2)}</span>
                  </div>
                  <input aria-label={`weight ${k}`} type="range" min={0} max={3} step={0.1} value={v} onChange={(e) => setWeights({ ...weights, [k]: Number(e.target.value) })} className="w-full accent-cyan" />
                  <p className="text-[10px] leading-snug text-muted">{defs[k]}</p>
                </div>
              ))}
            </div>
            <div className="mt-3 flex gap-2">
              <Button size="sm" onClick={() => rerank.mutate()} disabled={rerank.isPending || running}>
                Re-rank candidates
              </Button>
              <ErrorBox error={rerank.error} />
            </div>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader className="flex-row items-center justify-between">
          <div>
            <CardTitle>Candidates</CardTitle>
            <CardDescription>Accepted candidates first (by weighted score); rejected candidates keep their rejection reason.</CardDescription>
          </div>
          <Checkbox label="show rejected" checked={showRejected} onChange={setShowRejected} />
        </CardHeader>
        <CardContent>
          {cands.isLoading ? (
            <Loading />
          ) : list.length ? (
            <div className="max-h-[480px] overflow-auto">
              <Table>
                <thead>
                  <tr>
                    <Th>#</Th>
                    <Th>Strategy</Th>
                    <Th>Candidate</Th>
                    <Th>Score</Th>
                    {Object.keys(weights ?? {}).map((k) => (
                      <Th key={k} title={defs[k]}>
                        {humanize(k)}
                      </Th>
                    ))}
                    <Th>k</Th>
                    <Th>Classification</Th>
                    <Th>Verification</Th>
                  </tr>
                </thead>
                <tbody>
                  {list.map((c) => (
                    <tr key={c.id} onClick={() => setSelected(c.id)} className={c.id === selected ? "bg-lab-800/60" : "cursor-pointer hover:bg-lab-850"}>
                      <Td className="font-mono">{c.index}</Td>
                      <Td>{c.strategy}</Td>
                      <Td>{c.accepted ? c.name ?? shortId(c.id) : <span className="text-bad/90">rejected: {c.rejection_reason}</span>}</Td>
                      <Td className="font-mono text-cyan">{fmt(c.weighted_score, 4)}</Td>
                      {Object.keys(weights ?? {}).map((k) => (
                        <Td key={k} className="font-mono">
                          {fmt(c.scores?.[k], 3)}
                        </Td>
                      ))}
                      <Td className="font-mono">{c.k_uniformity ?? "—"}</Td>
                      <Td>{c.accepted && <StatusBadge status={c.classification_status} />}</Td>
                      <Td>{c.accepted && <StatusBadge status={c.verification_status} />}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </div>
          ) : (
            <EmptyState title={running ? "Waiting for the first candidate" : "No candidates"} />
          )}
        </CardContent>
      </Card>
      {selected && <CandidateDetail id={selected} />}
    </>
  );
}

export function CandidateDetail({ id }: { id: string }) {
  const qc = useQueryClient();
  const c = useQuery({ queryKey: ["candidate", id], queryFn: () => api.get<Candidate>(`/api/candidates/${id}`) });
  const [ref, setRef] = useState({ citation: "", identifier: "", notes: "", reviewer: "", relevance: "related" });
  const [nov, setNov] = useState({ status: "under_review", mathematical_assessment: "", literature_scope: "", reviewer: "" });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["candidate", id] });
    qc.invalidateQueries({ queryKey: ["cands"] });
  };
  const addRef = useMutation({ mutationFn: () => api.post(`/api/candidates/${id}/references`, { ...ref, identifier: ref.identifier || null, notes: ref.notes || null, reviewer: ref.reviewer || null }), onSuccess: () => { setRef({ ...ref, citation: "", identifier: "", notes: "" }); refresh(); } });
  const setNovelty = useMutation({ mutationFn: () => api.post(`/api/candidates/${id}/novelty`, { status: nov.status, mathematical_assessment: nov.mathematical_assessment || null, literature_scope: nov.literature_scope || null, reviewer: nov.reviewer || null }), onSuccess: refresh });
  const verify = useMutation({ mutationFn: () => api.post<VerificationResult>("/api/verification/run", { candidate_id: id }), onSuccess: refresh });
  if (c.isLoading) return <Loading />;
  if (c.error) return <ErrorBox error={c.error} />;
  const d = c.data!;
  const meta = d.metadata ?? {};
  return (
    <Card data-testid="candidate-detail">
      <CardHeader className="flex-row items-start justify-between">
        <div>
          <CardTitle>
            Candidate #{d.index} · {d.name ?? shortId(d.id)}
          </CardTitle>
          <CardDescription>{d.verdict ?? d.rejection_reason}</CardDescription>
        </div>
        <div className="flex gap-2">
          {d.state_id && (
            <Button size="sm" variant="secondary" asChild>
              <Link to={`/explorer?state=${d.state_id}`}>Analyse state</Link>
            </Button>
          )}
          {d.accepted && (
            <Button size="sm" onClick={() => verify.mutate()} disabled={verify.isPending}>
              {verify.isPending ? "Verifying…" : "Run independent verification"}
            </Button>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <ErrorBox error={verify.error} />
        {verify.data && (
          <Note>
            Verification run {shortId(verify.data.run_id)}: overall <b>{humanize(verify.data.overall)}</b> — {Object.entries(verify.data.counts).map(([k, v]) => `${v} ${humanize(k)}`).join(", ")}. Details in the Verification Center.
          </Note>
        )}
        <div className="flex flex-wrap gap-1.5">
          <StatusBadge status={d.classification_status} />
          <StatusBadge status={d.verification_status} />
          {d.novelty_assessment?.status && <Badge tone="violet">researcher status: {humanize(d.novelty_assessment.status)}</Badge>}
        </div>
        <Note tone="warn">
          Q-ENTANGLE never claims novelty. “Potentially unexplored candidate” means only that the state matched none of the {meta.classification?.catalogue_size_for_n ?? "catalogue"} reference states for this qubit count under the implemented equivalence tests. A literature review is
          required before any stronger statement.
        </Note>
        <div className="grid gap-4 lg:grid-cols-2">
          <div>
            <h4 className="mb-2 text-xs font-semibold text-ink">Literature references</h4>
            {d.references?.length ? (
              <ul className="space-y-1.5 text-xs">
                {d.references.map((r) => (
                  <li key={r.id} className="rounded border border-lab-700 px-2 py-1.5">
                    <div className="text-ink/90">{r.citation}</div>
                    <div className="text-muted">
                      {r.identifier} · {humanize(r.relevance)} {r.reviewer && `· ${r.reviewer}`} {r.notes && `· ${r.notes}`}
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-muted">No references recorded.</p>
            )}
            <div className="mt-2 grid grid-cols-2 gap-2">
              <Input placeholder="Citation" value={ref.citation} onChange={(e) => setRef({ ...ref, citation: e.target.value })} className="col-span-2" />
              <Input placeholder="DOI / arXiv id" value={ref.identifier} onChange={(e) => setRef({ ...ref, identifier: e.target.value })} />
              <Select value={ref.relevance} onChange={(e) => setRef({ ...ref, relevance: e.target.value })}>
                {["related", "same_state", "same_family", "different", "inconclusive"].map((r) => (
                  <option key={r}>{r}</option>
                ))}
              </Select>
              <Input placeholder="Reviewer" value={ref.reviewer} onChange={(e) => setRef({ ...ref, reviewer: e.target.value })} />
              <Input placeholder="Notes" value={ref.notes} onChange={(e) => setRef({ ...ref, notes: e.target.value })} />
            </div>
            <Button size="sm" variant="secondary" className="mt-2" onClick={() => addRef.mutate()} disabled={ref.citation.length < 3 || addRef.isPending}>
              Add reference
            </Button>
            <ErrorBox error={addRef.error} />
          </div>
          <div>
            <h4 className="mb-2 text-xs font-semibold text-ink">Researcher assessment</h4>
            <div className="space-y-2">
              <Select value={nov.status} onChange={(e) => setNov({ ...nov, status: e.target.value })}>
                {["potentially_unexplored_candidate", "under_review", "known_in_literature", "researcher_assessed_novel_candidate"].map((s) => (
                  <option key={s} value={s}>
                    {humanize(s)}
                  </option>
                ))}
              </Select>
              <Textarea placeholder="Mathematical assessment (required for 'researcher assessed novel candidate')" value={nov.mathematical_assessment} onChange={(e) => setNov({ ...nov, mathematical_assessment: e.target.value })} />
              <Input placeholder="Literature scope searched" value={nov.literature_scope} onChange={(e) => setNov({ ...nov, literature_scope: e.target.value })} />
              <Input placeholder="Reviewer" value={nov.reviewer} onChange={(e) => setNov({ ...nov, reviewer: e.target.value })} />
              <Button size="sm" variant="secondary" onClick={() => setNovelty.mutate()} disabled={setNovelty.isPending}>
                Save assessment
              </Button>
              <ErrorBox error={setNovelty.error} />
            </div>
          </div>
        </div>
        <details>
          <summary className="cursor-pointer text-xs text-muted">Full candidate record (signature, classification evidence, preparation, robustness)</summary>
          <div className="mt-2">
            <JsonView data={{ metadata: meta, ranking_metrics: d.ranking_metrics, novelty_assessment: d.novelty_assessment }} max={500} />
          </div>
        </details>
      </CardContent>
    </Card>
  );
}
