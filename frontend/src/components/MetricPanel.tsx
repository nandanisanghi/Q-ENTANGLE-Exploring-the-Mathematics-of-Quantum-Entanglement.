import type { Metric } from "@/types/api";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { TeX } from "@/components/science";
import { fmt, humanize } from "@/lib/utils";

/** Shows a metric with its definition, formula, assumptions, value, interpretation and limitations. */
export function MetricPanel({ m }: { m: Metric }) {
  const scalar = typeof m.value === "number" || typeof m.value === "boolean";
  return (
    <Card data-testid={`metric-${m.metric}`}>
      <CardHeader className="flex-row items-start justify-between">
        <CardTitle className="capitalize">{humanize(m.metric)}</CardTitle>
        {scalar && <span className="font-mono text-lg font-semibold text-cyan">{fmt(m.value, 10)}</span>}
      </CardHeader>
      <CardContent className="space-y-2 text-xs">
        <p className="text-muted">{m.definition}</p>
        <div className="rounded-md border border-lab-700 bg-lab-950/50 px-3 py-1">
          <TeX tex={m.formula} block />
        </div>
        {!scalar && Array.isArray(m.value) && (
          <div className="font-mono text-[11px] text-ink/80">
            value: [{(m.value as number[]).slice(0, 16).map((v) => fmt(v, 8)).join(", ")}
            {(m.value as number[]).length > 16 ? ", …" : ""}]
          </div>
        )}
        <p className="text-ink/90">{m.interpretation}</p>
        <div className="flex flex-wrap gap-1.5">
          <Badge tone="cyan" className="h-auto max-w-full whitespace-normal break-words">method: {m.method}</Badge>
          <Badge>tolerance {m.tolerance.toExponential(0)}</Badge>
          {m.subsystem && <Badge tone="violet">A = {`{${m.subsystem.join(",")}}`}</Badge>}
        </div>
        {m.assumptions.length > 0 && <p className="text-muted">Assumptions: {m.assumptions.join(" ")}</p>}
        {m.limitations.length > 0 && <p className="text-warn/80">Limitations: {m.limitations.join(" ")}</p>}
      </CardContent>
    </Card>
  );
}
