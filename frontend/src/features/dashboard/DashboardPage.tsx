import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/services/api";
import type { Experiment, Job } from "@/types/api";
import { Card, CardContent, CardDescription, CardHeader, CardTitle, Table, Td, Th } from "@/components/ui";
import { EmptyState, ErrorBox, Loading, SectionTitle, Stat, StatusBadge } from "@/components/science";
import { fmt, humanize, shortId } from "@/lib/utils";

interface Dashboard {
  total_states: number;
  analyzed_states: number;
  candidates_total: number;
  verified_candidates: number;
  unverified_candidates: number;
  rejected_candidates: number;
  experiment_count: number;
  experiments_by_type: Record<string, number>;
  verification_checks: Record<string, number>;
  family_distribution: { family: string; count: number }[];
  classification_distribution: { status: string; count: number }[];
  entanglement_by_family: { family: string; mean_entropy: number; states: number }[];
  recent_experiments: Experiment[];
  recent_jobs: Job[];
  discovery_activity: { date: string; candidates: number }[];
}

const PALETTE = ["#22d3ee", "#a78bfa", "#34d399", "#fbbf24", "#f87171", "#60a5fa", "#f472b6", "#94a3b8"];
const tip = { contentStyle: { background: "#0a1022", border: "1px solid #1c2a52", fontSize: 11 }, labelStyle: { color: "#e6ecff" } };

export default function DashboardPage() {
  const q = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<Dashboard>("/api/dashboard"), refetchInterval: 10000 });
  if (q.isLoading) return <Loading label="Loading research data" />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  const empty = d.total_states === 0 && d.experiment_count === 0;
  return (
    <div>
      <SectionTitle
        title="Research Dashboard"
        subtitle="Live statistics computed from the experiment database. Nothing on this page is pre-filled: empty panels mean no data has been produced yet."
      />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Generated states" value={d.total_states} />
        <Stat label="Analyzed states" value={d.analyzed_states} accent="violet" />
        <Stat label="Verified candidates" value={d.verified_candidates} accent="ok" sub="numerically or analytically" />
        <Stat label="Unverified candidates" value={d.unverified_candidates} accent="warn" />
        <Stat label="Rejected candidates" value={d.rejected_candidates} accent="violet" />
        <Stat label="Experiments" value={d.experiment_count} />
      </div>

      {empty ? (
        <div className="mt-6">
          <EmptyState title="No research data yet">
            Start in the <Link className="text-cyan underline" to="/states">State Laboratory</Link> to generate and analyse a state, or launch a search in the{" "}
            <Link className="text-cyan underline" to="/discovery">Discovery Studio</Link>.
          </EmptyState>
        </div>
      ) : (
        <>
          <div className="mt-6 grid gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle>State-family distribution</CardTitle>
                <CardDescription>Stored states per family (lab, uploads and discovery candidates).</CardDescription>
              </CardHeader>
              <CardContent className="h-64">
                {d.family_distribution.length ? (
                  <ResponsiveContainer>
                    <BarChart data={d.family_distribution}>
                      <CartesianGrid stroke="#1c2a52" vertical={false} />
                      <XAxis dataKey="family" stroke="#8b98c2" fontSize={11} />
                      <YAxis stroke="#8b98c2" fontSize={11} allowDecimals={false} />
                      <Tooltip {...tip} />
                      <Bar dataKey="count" fill="#22d3ee" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <EmptyState title="No states" />
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Candidate classification</CardTitle>
                <CardDescription>Accepted discovery candidates vs. the reference catalogue.</CardDescription>
              </CardHeader>
              <CardContent className="h-64">
                {d.classification_distribution.length ? (
                  <ResponsiveContainer>
                    <PieChart>
                      <Pie data={d.classification_distribution} dataKey="count" nameKey="status" innerRadius={45} outerRadius={80} paddingAngle={2}>
                        {d.classification_distribution.map((_, i) => (
                          <Cell key={i} fill={PALETTE[i % PALETTE.length]} />
                        ))}
                      </Pie>
                      <Tooltip {...tip} formatter={(v, n) => [v, humanize(String(n))]} />
                    </PieChart>
                  </ResponsiveContainer>
                ) : (
                  <EmptyState title="No candidates yet" />
                )}
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Entanglement summary by family</CardTitle>
                <CardDescription>Mean bipartite entanglement entropy (ebits) averaged over all cuts and stored states.</CardDescription>
              </CardHeader>
              <CardContent className="h-56">
                {d.entanglement_by_family.length ? (
                  <ResponsiveContainer>
                    <BarChart data={d.entanglement_by_family} layout="vertical">
                      <CartesianGrid stroke="#1c2a52" horizontal={false} />
                      <XAxis type="number" stroke="#8b98c2" fontSize={11} />
                      <YAxis type="category" dataKey="family" stroke="#8b98c2" fontSize={11} width={110} />
                      <Tooltip {...tip} />
                      <Bar dataKey="mean_entropy" fill="#a78bfa" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <EmptyState title="No analysed states" />
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Discovery activity</CardTitle>
                <CardDescription>Candidates evaluated per day.</CardDescription>
              </CardHeader>
              <CardContent className="h-56">
                {d.discovery_activity.length ? (
                  <ResponsiveContainer>
                    <BarChart data={d.discovery_activity}>
                      <CartesianGrid stroke="#1c2a52" vertical={false} />
                      <XAxis dataKey="date" stroke="#8b98c2" fontSize={11} />
                      <YAxis stroke="#8b98c2" fontSize={11} allowDecimals={false} />
                      <Tooltip {...tip} />
                      <Bar dataKey="candidates" fill="#34d399" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <EmptyState title="No discovery jobs run yet" />
                )}
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Recent experiments</CardTitle>
              </CardHeader>
              <CardContent>
                {d.recent_experiments.length ? (
                  <Table>
                    <thead>
                      <tr>
                        <Th>Name</Th>
                        <Th>Type</Th>
                        <Th>Headline</Th>
                        <Th>Verification</Th>
                      </tr>
                    </thead>
                    <tbody>
                      {d.recent_experiments.map((e) => (
                        <tr key={e.id}>
                          <Td>{e.name}</Td>
                          <Td>{e.experiment_type}</Td>
                          <Td className="font-mono">
                            {Object.entries(e.headline)
                              .slice(0, 2)
                              .map(([k, v]) => `${humanize(k)}: ${fmt(v, 5)}`)
                              .join(" · ")}
                          </Td>
                          <Td>
                            <StatusBadge status={e.verification_status} />
                          </Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                ) : (
                  <EmptyState title="No experiments yet" />
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Recent discovery jobs</CardTitle>
              </CardHeader>
              <CardContent>
                {d.recent_jobs.length ? (
                  <Table>
                    <thead>
                      <tr>
                        <Th>Job</Th>
                        <Th>Qubits</Th>
                        <Th>Strategies</Th>
                        <Th>Accepted / rejected</Th>
                        <Th>Status</Th>
                      </tr>
                    </thead>
                    <tbody>
                      {d.recent_jobs.map((j) => (
                        <tr key={j.id}>
                          <Td>
                            {j.name} <span className="text-muted">{shortId(j.id)}</span>
                          </Td>
                          <Td>{j.configuration.num_qubits}</Td>
                          <Td>{(j.configuration.strategies ?? []).join(", ")}</Td>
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
                ) : (
                  <EmptyState title="No discovery jobs yet" />
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
