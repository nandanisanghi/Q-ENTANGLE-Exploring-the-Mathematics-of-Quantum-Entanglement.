import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function fmt(v: unknown, digits = 6): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "number") {
    if (!Number.isFinite(v)) return String(v);
    if (Number.isInteger(v)) return String(v);
    const a = Math.abs(v);
    if (a !== 0 && (a < 1e-4 || a >= 1e6)) return v.toExponential(3);
    return Number(v.toPrecision(digits)).toString();
  }
  if (typeof v === "boolean") return v ? "yes" : "no";
  return String(v);
}

export function shortId(id?: string | null) {
  return id ? id.slice(0, 8) : "—";
}

export function downloadText(filename: string, body: string, mime = "text/plain") {
  const blob = new Blob([body], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function parseIntList(s: string): number[] {
  return s
    .split(/[,\s]+/)
    .filter(Boolean)
    .map((x) => Number.parseInt(x, 10))
    .filter((x) => Number.isFinite(x));
}

export function humanize(s?: string | null) {
  return (s ?? "").replace(/_/g, " ");
}
