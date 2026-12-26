"use client";

import { useEffect, useState } from "react";
import { BarChart3, Bell, Brain, RefreshCw, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface FunnelStage {
  stage: string;
  count: number;
}

interface LearnedPref {
  id: string;
  preference_type: string;
  key: string;
  value: { signal?: string; note?: string };
  confidence: number;
  evidence_count: number;
  status: string;
}

interface NotificationItem {
  id: string;
  title: string;
  body: string;
  is_read: boolean;
  created_at: string;
}

export default function AnalyticsPage() {
  const [kpis, setKpis] = useState<Record<string, number>>({});
  const [funnel, setFunnel] = useState<FunnelStage[]>([]);
  const [prefs, setPrefs] = useState<LearnedPref[]>([]);
  const [notifs, setNotifs] = useState<NotificationItem[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    const [ov, fn, lp, nt] = await Promise.all([
      apiFetch<Record<string, number>>("/analytics/overview"),
      apiFetch<{ funnel: FunnelStage[] }>("/analytics/funnel"),
      apiFetch<LearnedPref[]>("/learned-preferences"),
      apiFetch<NotificationItem[]>("/notifications"),
    ]);
    setKpis(ov);
    setFunnel(fn.funnel);
    setPrefs(lp);
    setNotifs(nt);
  }

  useEffect(() => {
    refresh().catch(() => setError("Please sign in on the Overview page first."));
  }, []);

  const maxCount = Math.max(1, ...funnel.map((f) => f.count));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-semibold text-white">
            <BarChart3 className="h-6 w-6 text-sky-400" /> Analytics, Learning &amp; Notifications
          </h1>
          <p className="text-sm text-slate-400">
            Live funnel metrics, Agent G reply sync, Agent H reviewable preferences, and notification digests.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={async () => {
              const s = await apiFetch<{ threads_synced: number }>("/emails/sync", { method: "POST" });
              setNotice(`Synced ${s.threads_synced} email thread(s).`);
              await refresh();
            }}
            className="btn-secondary text-xs"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Sync Replies (Agent G)
          </button>
          <button
            onClick={async () => {
              const r = await apiFetch<{ updated_count: number }>("/learned-preferences/run", { method: "POST" });
              setNotice(`Agent H processed feedback into ${r.updated_count} suggestion(s).`);
              await refresh();
            }}
            className="btn-secondary text-xs"
          >
            <Brain className="h-3.5 w-3.5 text-indigo-400" /> Run Learning (Agent H)
          </button>
          <button
            onClick={async () => {
              await apiFetch("/notifications/daily-summary", { method: "POST" });
              setNotice("Generated daily career summary notification.");
              await refresh();
            }}
            className="btn-primary text-xs"
          >
            <Bell className="h-3.5 w-3.5" /> Generate Daily Digest
          </button>
        </div>
      </div>

      {notice && <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2 text-xs text-sky-200">{notice}</div>}
      {error && <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">{error}</div>}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          ["Total Discovered", kpis.total_jobs_discovered],
          ["Relevant Openings", kpis.relevant_openings],
          ["Shortlisted", kpis.shortlisted_opportunities],
          ["Emails Drafted", kpis.emails_drafted],
          ["Pending Approvals", kpis.pending_approvals],
          ["Applications Submitted", kpis.applications_submitted],
          ["Recruiter Responses", kpis.recruiter_responses],
          ["Upcoming Follow-ups", kpis.upcoming_follow_ups],
        ].map(([label, val]) => (
          <div key={String(label)} className="card p-4">
            <div className="text-xs text-slate-400">{label}</div>
            <div className="mt-1 text-2xl font-semibold text-white">{val ?? 0}</div>
          </div>
        ))}
      </div>

      <div className="card p-6 space-y-3">
        <h2 className="text-sm font-semibold text-white">Recruitment Funnel</h2>
        {funnel.map((stage) => (
          <div key={stage.stage} className="space-y-1">
            <div className="flex justify-between text-xs text-slate-300">
              <span>{stage.stage}</span>
              <span className="font-mono">{stage.count}</span>
            </div>
            <div className="h-2 w-full rounded-full bg-slate-800">
              <div
                className="h-2 rounded-full bg-gradient-to-r from-sky-500 via-indigo-500 to-emerald-400"
                style={{ width: `${Math.round((stage.count / maxCount) * 100)}%` }}
              />
            </div>
          </div>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Learned Preferences (Agent H)</h2>
          <p className="text-xs text-slate-500">Review, activate, disable, or delete suggestions. Verified profile facts are never modified.</p>
          {prefs.map((p) => (
            <div key={p.id} className="flex items-start justify-between gap-3 rounded-lg border border-slate-800 bg-slate-900/50 p-3 text-xs">
              <div>
                <div className="font-medium text-white">{p.key} ({p.status})</div>
                <p className="mt-0.5 text-slate-400">{p.value.note}</p>
              </div>
              <div className="flex gap-1.5">
                <button
                  onClick={async () => {
                    await apiFetch(`/learned-preferences/${p.id}`, {
                      method: "PATCH",
                      body: JSON.stringify({ status: p.status === "active" ? "disabled" : "active" }),
                    });
                    await refresh();
                  }}
                  className="btn-secondary px-2 py-1 text-[10px]"
                >
                  {p.status === "active" ? "Disable" : "Activate"}
                </button>
                <button
                  onClick={async () => {
                    await apiFetch(`/learned-preferences/${p.id}`, { method: "DELETE" });
                    await refresh();
                  }}
                  className="text-slate-500 hover:text-rose-400"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
          {prefs.length === 0 && <p className="text-xs text-slate-500">No suggestions yet.</p>}
        </div>

        <div className="card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Notifications ({notifs.length})</h2>
            <button
              onClick={async () => {
                await apiFetch("/notifications/read-all", { method: "POST" });
                await refresh();
              }}
              className="text-xs text-sky-400 hover:underline"
            >
              Mark all read
            </button>
          </div>
          {notifs.map((n) => (
            <div key={n.id} className="rounded-lg border border-slate-800 bg-slate-900/50 p-3 text-xs">
              <div className="flex justify-between">
                <span className={n.is_read ? "text-slate-400" : "font-semibold text-white"}>{n.title}</span>
                <span className="text-[10px] text-slate-500">{new Date(n.created_at).toLocaleTimeString()}</span>
              </div>
              <p className="mt-1 text-slate-400">{n.body}</p>
            </div>
          ))}
          {notifs.length === 0 && <p className="text-xs text-slate-500">No notifications yet.</p>}
        </div>
      </div>
    </div>
  );
}
