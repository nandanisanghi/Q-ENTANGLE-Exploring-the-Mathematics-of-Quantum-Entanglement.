import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { api } from "@/services/api";
import type { Meta } from "@/types/api";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Checkbox, Field, Table, Tabs, TabsContent, TabsList, TabsTrigger, Td, Th } from "@/components/ui";
import { EmptyState, ErrorBox, JsonView, KV, Note, SectionTitle, StatePicker, StatusBadge } from "@/components/science";
import { fmt, humanize } from "@/lib/utils";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;

interface Relation {
  relation: string;
  status: string;
  summary: string;
  evidence: Any[];
}
interface EquivalenceResponse {
  num_qubits: number;
  relations: Record<string, Relation>;
  overall_status: string;
  overall_relation: string;
  limitations: string[];
  state_a: { name: string };
  state_b: { name: string };
}
interface ClassifyResponse {
  verdict: string;
  novelty_status: string;
  novelty_note: string;
  nearest_signature_distance: number | null;
  slocc_class: Any;
  comparisons: { reference: string; name: string; status: string; relation: string; summary: string; slocc: string; signature_distance: number }[];
  approximate_matches: Any[];
  catalogue_size_for_n: number;
}

const STATUS_HELP: [string, string][] = [
  ["proven_equivalent", "An exact discrete certificate (identity, qubit permutation, GF(2) local-Clifford solution) was found and checked, or a complete invariant matches (2-qubit Schmidt spectrum, 3-qubit SLOCC class)."],
  ["proven_inequivalent", "An invariant of the relation differs by more than separation_factor × tolerance, or an exact decision procedure returned “no”."],
  ["numerically_consistent", "Local unitaries found by numerical optimisation reproduce the target within tolerance. Not a proof."],
  ["potentially_equivalent", "All computed invariants agree but no certificate was found; inconclusive."],
  ["unknown", "Outside the implemented scope (no test decides this relation for these states)."],
];

export default function ClassificationPage() {
  const [params] = useSearchParams();
  const [stateId, setStateId] = useState(params.get("state") ?? "");
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const [perm, setPerm] = useState(true);
  const [lu, setLu] = useState(true);
  const meta = useQuery({ queryKey: ["meta"], queryFn: () => api.get<Meta>("/api/meta") });
  const classify = useMutation({ mutationFn: () => api.post<ClassifyResponse>("/api/analysis/classify", { state_id: stateId }) });
  const eq = useMutation({ mutationFn: () => api.post<EquivalenceResponse>("/api/analysis/equivalence", { state_a: a, state_b: b, allow_permutations: perm, lu_optimization: lu }) });

  return (
    <div>
      <SectionTitle
        title="State Classification"
        subtitle="Equivalence tests (equality, LU, LU up to qubit permutation, SLOCC, local Clifford) and classification against a cited reference catalogue. Each verdict uses the strict status vocabulary below."
      />
      <div className="mb-5 grid gap-2 md:grid-cols-5">
        {STATUS_HELP.map(([s, h]) => (
          <div key={s} className="rounded-lg border border-lab-700 bg-lab-900/50 p-2.5">
            <StatusBadge status={s} />
            <p className="mt-1.5 text-[10.5px] leading-snug text-muted">{h}</p>
          </div>
        ))}
      </div>
      <Tabs defaultValue="classify">
        <TabsList>
          <TabsTrigger value="classify">Classify against catalogue</TabsTrigger>
          <TabsTrigger value="equivalence">Compare two states</TabsTrigger>
          <TabsTrigger value="catalogue">Reference catalogue</TabsTrigger>
        </TabsList>

        <TabsContent value="classify">
          <Card>
            <CardContent className="flex flex-wrap items-end gap-3 pt-5">
              <Field label="State" className="min-w-80 flex-1">
                <StatePicker value={stateId} onChange={setStateId} maxQubits={10} />
              </Field>
              <Button onClick={() => classify.mutate()} disabled={!stateId || classify.isPending}>
                {classify.isPending ? "Classifying…" : "Classify"}
              </Button>
            </CardContent>
          </Card>
          <div className="mt-4">
            <ErrorBox error={classify.error} />
            {classify.data ? <ClassifyView r={classify.data} /> : !classify.error && <EmptyState title="Select a state and press Classify" />}
          </div>
        </TabsContent>

        <TabsContent value="equivalence">
          <Card>
            <CardContent className="grid gap-3 pt-5 md:grid-cols-2">
              <Field label="State A">
                <StatePicker label="State A" value={a} onChange={setA} maxQubits={10} />
              </Field>
              <Field label="State B">
                <StatePicker label="State B" value={b} onChange={setB} maxQubits={10} />
              </Field>
              <div className="flex flex-wrap items-center gap-4 md:col-span-2">
                <Checkbox label="allow qubit permutations" checked={perm} onChange={setPerm} />
                <Checkbox label="run LU optimisation (search for local unitaries)" checked={lu} onChange={setLu} />
                <Button onClick={() => eq.mutate()} disabled={!a || !b || eq.isPending}>
                  {eq.isPending ? "Testing…" : "Test equivalence"}
                </Button>
              </div>
            </CardContent>
          </Card>
          <div className="mt-4">
            <ErrorBox error={eq.error} />
            {eq.data ? <EquivalenceView r={eq.data} /> : !eq.error && <EmptyState title="Choose two stored states with the same number of qubits" />}
          </div>
        </TabsContent>

        <TabsContent value="catalogue">
          <Card>
            <CardContent className="pt-4">
              <Table>
                <thead>
                  <tr>
                    <Th>Key</Th>
                    <Th>Name</Th>
                    <Th>Family</Th>
                    <Th>Qubits</Th>
                    <Th>Description</Th>
                    <Th>References</Th>
                  </tr>
                </thead>
                <tbody>
                  {(meta.data?.catalogue ?? []).map((e) => (
                    <tr key={e.key}>
                      <Td className="font-mono text-cyan">{e.key}</Td>
                      <Td>{e.name}</Td>
                      <Td>{e.family}</Td>
                      <Td className="font-mono">
                        {e.min_qubits}
                        {e.max_qubits === e.min_qubits ? "" : `–${e.max_qubits ?? "n"}`}
                      </Td>
                      <Td className="max-w-md text-muted">{e.description}</Td>
                      <Td className="max-w-sm text-[11px] text-muted">{e.references.map((r) => r.citation).join("; ")}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}

function ClassifyView({ r }: { r: ClassifyResponse }) {
  return (
    <div className="space-y-4" data-testid="classify-result">
      <Card>
        <CardHeader>
          <CardTitle>{r.verdict}</CardTitle>
          <CardDescription>
            Compared against {r.catalogue_size_for_n} catalogue entries with this qubit count.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-wrap gap-2">
            <StatusBadge status={r.novelty_status} />
            {r.slocc_class && <Badge tone="cyan">SLOCC class: {r.slocc_class.class ?? r.slocc_class.status ?? "—"}</Badge>}
          </div>
          <Note tone={r.novelty_status === "potentially_unexplored_candidate" ? "warn" : "neutral"}>{r.novelty_note}</Note>
          <KV
            rows={[
              ["nearest signature distance", fmt(r.nearest_signature_distance, 6)],
              ["SLOCC method", r.slocc_class?.method ?? "—"],
            ]}
          />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Comparison with each reference state</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <thead>
              <tr>
                <Th>Reference</Th>
                <Th>Status</Th>
                <Th>Strongest relation</Th>
                <Th>SLOCC</Th>
                <Th>Signature distance</Th>
                <Th>Evidence summary</Th>
              </tr>
            </thead>
            <tbody>
              {r.comparisons.map((c) => (
                <tr key={c.reference}>
                  <Td>{c.name}</Td>
                  <Td>
                    <StatusBadge status={c.status} />
                  </Td>
                  <Td>{humanize(c.relation)}</Td>
                  <Td>
                    <StatusBadge status={c.slocc} />
                  </Td>
                  <Td className="font-mono">{fmt(c.signature_distance, 5)}</Td>
                  <Td className="max-w-md text-[11px] text-muted">{c.summary}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </CardContent>
      </Card>
      {r.approximate_matches.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Approximate matches (heuristic)</CardTitle>
            <CardDescription>LU-optimised fidelity ≥ 0.999 with a reference state — not a proof of equivalence.</CardDescription>
          </CardHeader>
          <CardContent>
            <JsonView data={r.approximate_matches} />
          </CardContent>
        </Card>
      )}
    </div>
  );
}

function EquivalenceView({ r }: { r: EquivalenceResponse }) {
  return (
    <div className="space-y-4" data-testid="equivalence-result">
      <Card>
        <CardHeader>
          <CardTitle>
            {r.state_a.name} vs {r.state_b.name}
          </CardTitle>
          <CardDescription>Overall: strongest established relation “{humanize(r.overall_relation)}”.</CardDescription>
        </CardHeader>
        <CardContent>
          <StatusBadge status={r.overall_status} />
        </CardContent>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        {Object.values(r.relations).map((rel) => (
          <Card key={rel.relation}>
            <CardHeader className="flex-row items-start justify-between">
              <CardTitle className="uppercase">{humanize(rel.relation)}</CardTitle>
              <StatusBadge status={rel.status} />
            </CardHeader>
            <CardContent className="space-y-2">
              <p className="text-xs text-ink/90">{rel.summary}</p>
              <details>
                <summary className="cursor-pointer text-[11px] text-muted">Evidence ({rel.evidence.length})</summary>
                <JsonView data={rel.evidence} />
              </details>
            </CardContent>
          </Card>
        ))}
      </div>
      <Note>Limitations: {r.limitations.join(" ")}</Note>
    </div>
  );
}
