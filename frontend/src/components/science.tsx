/* Shared scientific display components. */
import * as React from "react";
import katex from "katex";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, CircleDashed, HelpCircle, Loader2, XCircle } from "lucide-react";
import { api, ApiError } from "@/services/api";
import type { QState } from "@/types/api";
import { Badge, Card, CardContent, Select } from "@/components/ui";
import { cn, fmt, humanize } from "@/lib/utils";

export function TeX({ tex, block = false, className }: { tex: string; block?: boolean; className?: string }) {
  const html = React.useMemo(() => {
    try {
      return katex.renderToString(tex, { displayMode: block, throwOnError: false, strict: "ignore" });
    } catch {
      return tex;
    }
  }, [tex, block]);
  return <span className={cn(block && "block overflow-x-auto py-1", className)} dangerouslySetInnerHTML={{ __html: html }} />;
}

const STATUS_TONE: Record<string, "ok" | "warn" | "bad" | "cyan" | "violet" | "neutral"> = {
  proven_equivalent: "ok",
  proven_inequivalent: "violet",
  numerically_consistent: "cyan",
  potentially_equivalent: "warn",
  unknown: "neutral",
  verified_analytically: "ok",
  verified_numerically: "cyan",
  partially_verified: "warn",
  failed_verification: "bad",
  not_yet_verified: "neutral",
  completed: "ok",
  running: "cyan",
  queued: "neutral",
  failed: "bad",
  cancelled: "warn",
  timeout: "warn",
  interrupted: "warn",
  known: "neutral",
  approximately_known: "warn",
  potentially_unexplored_candidate: "violet",
  unresolved: "warn",
  rejected: "bad",
  match: "ok",
  mismatch: "bad",
  no_baseline: "neutral",
};

export function StatusBadge({ status, className }: { status?: string | null; className?: string }) {
  const s = status ?? "unknown";
  const tone = STATUS_TONE[s] ?? "neutral";
  const Icon =
    tone === "ok" ? CheckCircle2 : tone === "bad" ? XCircle : tone === "warn" ? AlertTriangle : s === "running" ? Loader2 : s === "unknown" ? HelpCircle : CircleDashed;
  return (
    <Badge tone={tone} className={className}>
      <Icon className={cn("h-3 w-3", s === "running" && "animate-spin")} />
      {humanize(s)}
    </Badge>
  );
}

export function EmptyState({ title, children, icon }: { title: string; children?: React.ReactNode; icon?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-lab-700 px-6 py-10 text-center" data-testid="empty-state">
      {icon}
      <p className="text-sm font-medium text-ink">{title}</p>
      {children && <div className="max-w-md text-xs text-muted">{children}</div>}
    </div>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  const e = error as ApiError;
  return (
    <div role="alert" className="rounded-lg border border-bad/40 bg-bad/10 px-4 py-3 text-xs text-bad">
      <div className="font-semibold">{e.code ? humanize(e.code) : "error"}{e.status ? ` (${e.status})` : ""}</div>
      <div className="mt-1 text-bad/90">{e.message ?? String(error)}</div>
      {e.details != null && (
        <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap font-mono text-[10px] text-bad/70">{JSON.stringify(e.details, null, 1)}</pre>
      )}
    </div>
  );
}

export function Loading({ label = "Computing" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 text-xs text-muted">
      <Loader2 className="h-4 w-4 animate-spin text-cyan" />
      {label}…
    </div>
  );
}

export function Stat({ label, value, sub, accent = "cyan" }: { label: string; value: React.ReactNode; sub?: React.ReactNode; accent?: "cyan" | "violet" | "ok" | "warn" }) {
  const color = { cyan: "text-cyan", violet: "text-violet", ok: "text-ok", warn: "text-warn" }[accent];
  return (
    <Card>
      <CardContent className="pt-4">
        <div className="text-[11px] font-medium uppercase tracking-wider text-muted">{label}</div>
        <div className={cn("mt-1 font-mono text-2xl font-semibold", color)}>{value}</div>
        {sub && <div className="mt-1 text-[11px] text-muted">{sub}</div>}
      </CardContent>
    </Card>
  );
}

export function KV({ rows }: { rows: [string, React.ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[minmax(110px,auto)_1fr] gap-x-4 gap-y-1.5 text-xs">
      {rows.map(([k, v]) => (
        <React.Fragment key={k}>
          <dt className="text-muted">{k}</dt>
          <dd className="font-mono text-ink/90 break-all">{v}</dd>
        </React.Fragment>
      ))}
    </dl>
  );
}

export function JsonView({ data, max = 320 }: { data: unknown; max?: number }) {
  return (
    <pre className="overflow-auto rounded-md border border-lab-700 bg-lab-950/70 p-3 font-mono text-[10.5px] leading-relaxed text-ink/80" style={{ maxHeight: max }}>
      {JSON.stringify(data, null, 2)}
    </pre>
  );
}

/** Heatmap for real matrices (or |z| of complex ones). */
export function MatrixHeatmap({
  matrix,
  labels,
  max,
  diverging = false,
  size = 28,
  title,
}: {
  matrix: number[][];
  labels?: string[];
  max?: number;
  diverging?: boolean;
  size?: number;
  title?: string;
}) {
  const m = max ?? Math.max(1e-12, ...matrix.flat().map((v) => Math.abs(v)));
  const color = (v: number) => {
    const t = Math.min(1, Math.abs(v) / m);
    if (diverging && v < 0) return `rgba(167,139,250,${0.08 + 0.92 * t})`;
    return `rgba(34,211,238,${0.06 + 0.94 * t})`;
  };
  const cell = Math.max(10, Math.min(size, Math.floor(420 / Math.max(1, matrix.length))));
  return (
    <div className="inline-block">
      {title && <div className="mb-1 text-[11px] text-muted">{title}</div>}
      <div className="flex">
        {labels && (
          <div className="mr-1 flex flex-col">
            {labels.map((l) => (
              <div key={l} className="flex items-center justify-end pr-1 font-mono text-[9px] text-muted" style={{ height: cell }}>
                {l}
              </div>
            ))}
          </div>
        )}
        <div className="grid" style={{ gridTemplateColumns: `repeat(${matrix[0]?.length ?? 0}, ${cell}px)` }}>
          {matrix.flatMap((row, i) =>
            row.map((v, j) => (
              <div key={`${i}-${j}`} title={`[${i},${j}] = ${fmt(v)}`} className="border border-lab-950/60" style={{ width: cell, height: cell, background: color(v) }} />
            )),
          )}
        </div>
      </div>
    </div>
  );
}

export function useStates(params = "") {
  return useQuery({ queryKey: ["states", params], queryFn: () => api.get<{ total: number; items: QState[] }>(`/api/states?limit=300${params}`) });
}

export function StatePicker({
  value,
  onChange,
  maxQubits,
  minQubits,
  label = "State",
  allowEmpty,
}: {
  value: string;
  onChange: (id: string) => void;
  maxQubits?: number;
  minQubits?: number;
  label?: string;
  allowEmpty?: boolean;
}) {
  const q = useStates();
  const items = (q.data?.items ?? []).filter((s) => (maxQubits ? s.qubit_count <= maxQubits : true) && (minQubits ? s.qubit_count >= minQubits : true));
  return (
    <Select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{q.isLoading ? "Loading states…" : items.length ? (allowEmpty ? "— none —" : "Select a stored state…") : "No stored states — generate one in the State Laboratory"}</option>
      {items.map((s) => (
        <option key={s.id} value={s.id}>
          {s.name} · {s.family} · {s.qubit_count}q · {s.id.slice(0, 6)}
        </option>
      ))}
    </Select>
  );
}

export function SectionTitle({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: React.ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-ink">{title}</h1>
        {subtitle && <p className="mt-1 max-w-3xl text-xs text-muted">{subtitle}</p>}
      </div>
      {actions}
    </div>
  );
}

export function Note({ children, tone = "neutral" }: { children: React.ReactNode; tone?: "neutral" | "warn" }) {
  return (
    <div className={cn("rounded-md border px-3 py-2 text-[11px] leading-relaxed", tone === "warn" ? "border-warn/30 bg-warn/5 text-warn/90" : "border-lab-700 bg-lab-850/60 text-muted")}>
      {children}
    </div>
  );
}
