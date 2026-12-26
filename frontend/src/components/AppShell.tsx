"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  Briefcase,
  Building2,
  FileText,
  LayoutDashboard,
  Mail,
  PauseCircle,
  Send,
  Settings,
  ShieldCheck,
  UserCheck,
} from "lucide-react";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard, live: true },
  { href: "/opportunities", label: "Opportunities", icon: Briefcase, live: true },
  { href: "/watchlist", label: "Company Watchlist", icon: Building2, live: true },
  { href: "/resumes", label: "Resume Library", icon: FileText, live: true },
  { href: "/emails", label: "Cold Emails", icon: Mail, live: true },
  { href: "/applications", label: "Applications", icon: Send, live: true },
  { href: "/approvals", label: "Approval Center", icon: ShieldCheck, live: true },
  { href: "/activity", label: "Activity Log", icon: Activity, live: true },
  { href: "/analytics", label: "Analytics", icon: BarChart3, phase: 8 },
  { href: "/onboarding", label: "Career Profile", icon: UserCheck, live: true },
  { href: "/settings", label: "Settings", icon: Settings, live: true },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  return (
    <div className="flex min-h-screen bg-obsidian text-slate-100">
      <aside className="hidden w-64 shrink-0 flex-col border-r border-slate-800/80 bg-surface/90 lg:flex">
        <div className="flex items-center gap-3 border-b border-slate-800/80 px-5 py-5">
          <img src="/atom-mark.svg" alt="ATOM logo" className="h-9 w-9" />
          <div>
            <div className="text-base font-semibold tracking-wide text-white">ATOM</div>
            <div className="text-[11px] font-medium text-sky-400">Vedant&apos;s PA1</div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center justify-between rounded-lg px-3 py-2 text-sm transition ${
                  active
                    ? "bg-sky-500/15 font-medium text-sky-300 ring-1 ring-sky-500/30"
                    : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-100"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4" />
                  {item.label}
                </span>
                {item.phase && (
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-500">
                    P{item.phase}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-slate-800/80 p-4 text-xs text-slate-400">
          <div className="flex items-center gap-2 font-medium text-emerald-400">
            <PauseCircle className="h-3.5 w-3.5" />
            Human-in-the-Loop Active
          </div>
          <p className="mt-1 text-[11px] leading-relaxed text-slate-500">
            Your Personal Autonomous Intelligence. No email or application leaves ATOM without explicit approval.
          </p>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-slate-800/80 bg-surface/60 px-6 py-3 backdrop-blur">
          <div className="flex items-center gap-3 lg:hidden">
            <img src="/atom-mark.svg" alt="ATOM" className="h-7 w-7" />
            <span className="font-semibold text-white">ATOM</span>
          </div>
          <div className="hidden text-xs text-slate-400 lg:block">
            <span className="text-slate-200 font-medium">Phase 2 Active</span>{" "}
            <span className="text-slate-600">•</span> Discovery &amp; Watchlist{" "}
            <span className="text-slate-600">•</span> Open-Source Stack
          </div>
          <div className="flex items-center gap-2">
            <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-medium text-emerald-300">
              HITL Guarded
            </span>
          </div>
        </header>
        <main className="mx-auto w-full max-w-7xl flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}
