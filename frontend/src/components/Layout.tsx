import { NavLink, Outlet } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Atom,
  BookOpen,
  FlaskConical,
  Gauge,
  GitCompare,
  LayoutDashboard,
  Network,
  Radar,
  Settings,
  ShieldCheck,
  Sparkles,
  Waves,
} from "lucide-react";
import { api } from "@/services/api";
import { cn } from "@/lib/utils";

export const NAV = [
  { to: "/", label: "Research Dashboard", icon: LayoutDashboard },
  { to: "/states", label: "State Laboratory", icon: Atom },
  { to: "/explorer", label: "Entanglement Explorer", icon: Network },
  { to: "/discovery", label: "Discovery Studio", icon: Sparkles },
  { to: "/classification", label: "State Classification", icon: GitCompare },
  { to: "/experiments", label: "Computational Experiments", icon: FlaskConical },
  { to: "/noise", label: "Noise Laboratory", icon: Waves },
  { to: "/verification", label: "Verification Center", icon: ShieldCheck },
  { to: "/repository", label: "Research Repository", icon: BookOpen },
  { to: "/benchmarks", label: "Benchmarks", icon: Gauge },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Layout() {
  const health = useQuery({ queryKey: ["health"], queryFn: () => api.get<{ status: string; version: string }>("/api/health"), refetchInterval: 15000, retry: 0 });
  return (
    <div className="flex h-full">
      <aside className="flex w-60 shrink-0 flex-col border-r border-lab-800 bg-lab-950/80">
        <div className="flex items-center gap-2 px-5 py-5">
          <Radar className="h-6 w-6 text-cyan" />
          <div>
            <div className="text-sm font-bold tracking-[0.18em] text-ink">Q-ENTANGLE</div>
            <div className="text-[10px] uppercase tracking-wider text-muted">Multipartite lab</div>
          </div>
        </div>
        <nav className="flex-1 space-y-0.5 overflow-y-auto px-3" aria-label="Main navigation">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-2.5 rounded-md px-3 py-2 text-[13px] transition-colors",
                  isActive ? "bg-lab-800 text-cyan shadow-[inset_2px_0_0_0_#22d3ee]" : "text-muted hover:bg-lab-900 hover:text-ink",
                )
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-lab-800 px-5 py-3 text-[10px] text-muted">
          <div className="flex items-center gap-1.5">
            <span className={cn("h-2 w-2 rounded-full", health.data?.status === "ok" ? "bg-ok" : health.isError ? "bg-bad" : "bg-warn")} />
            backend {health.data?.status === "ok" ? `online · v${health.data.version}` : health.isError ? "unreachable" : "connecting"}
          </div>
          <div className="mt-1">Classical simulation only · no quantum hardware</div>
        </div>
      </aside>
      <main className="min-w-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-[1400px] px-8 py-7">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
