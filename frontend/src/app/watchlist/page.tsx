"use client";

import { useEffect, useState } from "react";
import { Building2, Plus, RefreshCw, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { DiscoveryRunSummary, JobPreference, WatchlistEntry } from "@/lib/types";

export default function WatchlistPage() {
  const [watchlist, setWatchlist] = useState<WatchlistEntry[]>([]);
  const [prefs, setPrefs] = useState<JobPreference[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [companyForm, setCompanyForm] = useState({
    name: "",
    website_url: "",
    ats_provider: "greenhouse",
    ats_board_token: "",
    priority: "high",
  });
  const [prefForm, setPrefForm] = useState({
    name: "",
    desired_roles: "",
    excluded_keywords: "",
  });

  async function refresh() {
    const [wl, pf] = await Promise.all([
      apiFetch<WatchlistEntry[]>("/watchlist"),
      apiFetch<JobPreference[]>("/preferences"),
    ]);
    setWatchlist(wl);
    setPrefs(pf);
  }

  useEffect(() => {
    refresh().catch(() => setError("Please sign in on the Overview page first."));
  }, []);

  async function addCompany(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiFetch<WatchlistEntry>("/watchlist", {
        method: "POST",
        body: JSON.stringify({
          company: {
            name: companyForm.name,
            website_url: companyForm.website_url || null,
            ats_provider: companyForm.ats_provider,
            ats_board_token: companyForm.ats_board_token || null,
          },
          priority: companyForm.priority,
        }),
      });
      setCompanyForm({
        name: "",
        website_url: "",
        ats_provider: "greenhouse",
        ats_board_token: "",
        priority: "high",
      });
      setNotice("Company added to watchlist (Mode 1: Company-First).");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add company.");
    }
  }

  async function addPreference(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiFetch<JobPreference>("/preferences", {
        method: "POST",
        body: JSON.stringify({
          name: prefForm.name,
          desired_roles: prefForm.desired_roles.split(",").map((x) => x.trim()).filter(Boolean),
          excluded_keywords: prefForm.excluded_keywords.split(",").map((x) => x.trim()).filter(Boolean),
        }),
      });
      setPrefForm({ name: "", desired_roles: "", excluded_keywords: "" });
      setNotice("Role-first preference saved (Mode 2).");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save preference.");
    }
  }

  async function checkNow(id: string) {
    setError(null);
    try {
      const res = await apiFetch<DiscoveryRunSummary>(`/watchlist/${id}/check-now`, {
        method: "POST",
      });
      setNotice(`Check finished: ${res.created_count} new, ${res.duplicate_skipped_count} duplicates skipped.`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Check failed.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-white">Company Watchlist &amp; Role Preferences</h1>
        <p className="text-sm text-slate-400">
          Configure Mode 1 (Company-First) target boards and Mode 2 (Role-First) discovery filters simultaneously.
        </p>
      </div>

      {notice && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-200">
          {notice}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={addCompany} className="card space-y-3 p-5">
          <h2 className="text-sm font-semibold text-white">Add Watchlist Company (Mode 1)</h2>
          <input className="input-dark" placeholder="Company name (e.g. Sample AI Lab)" value={companyForm.name} onChange={(e) => setCompanyForm({ ...companyForm, name: e.target.value })} required />
          <input className="input-dark" placeholder="Website URL (https://...)" value={companyForm.website_url} onChange={(e) => setCompanyForm({ ...companyForm, website_url: e.target.value })} />
          <div className="grid grid-cols-3 gap-2">
            <select className="input-dark" value={companyForm.ats_provider} onChange={(e) => setCompanyForm({ ...companyForm, ats_provider: e.target.value })}>
              <option value="greenhouse">Greenhouse</option>
              <option value="lever">Lever</option>
              <option value="ashby">Ashby</option>
              <option value="custom">Custom HTML</option>
              <option value="none">Manual</option>
            </select>
            <input className="input-dark" placeholder="Board token" value={companyForm.ats_board_token} onChange={(e) => setCompanyForm({ ...companyForm, ats_board_token: e.target.value })} />
            <select className="input-dark" value={companyForm.priority} onChange={(e) => setCompanyForm({ ...companyForm, priority: e.target.value })}>
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>
          </div>
          <button type="submit" className="btn-primary">
            <Plus className="h-4 w-4" /> Monitor Company
          </button>
        </form>

        <form onSubmit={addPreference} className="card space-y-3 p-5">
          <h2 className="text-sm font-semibold text-white">Add Role-First Filter (Mode 2)</h2>
          <input className="input-dark" placeholder="Filter name (e.g. AI & Quant Interns)" value={prefForm.name} onChange={(e) => setPrefForm({ ...prefForm, name: e.target.value })} required />
          <input className="input-dark" placeholder="Desired roles (comma-separated)" value={prefForm.desired_roles} onChange={(e) => setPrefForm({ ...prefForm, desired_roles: e.target.value })} />
          <input className="input-dark" placeholder="Excluded keywords (comma-separated)" value={prefForm.excluded_keywords} onChange={(e) => setPrefForm({ ...prefForm, excluded_keywords: e.target.value })} />
          <button type="submit" className="btn-secondary">
            <Plus className="h-4 w-4" /> Save Preference
          </button>
        </form>
      </div>

      <div className="card p-5 space-y-3">
        <h2 className="text-sm font-semibold text-white">Monitored Companies ({watchlist.length})</h2>
        {watchlist.map((wl) => (
          <div key={wl.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-900/50 px-4 py-3">
            <div className="flex items-center gap-3">
              <Building2 className="h-4 w-4 text-sky-400" />
              <div>
                <div className="text-sm font-medium text-white">{wl.company_name}</div>
                <div className="text-xs text-slate-500">
                  {wl.ats_provider}{wl.ats_board_token ? `:${wl.ats_board_token}` : ""} • priority {wl.priority} • {wl.last_status || "not checked yet"}
                </div>
              </div>
            </div>
            <div className="flex gap-2">
              <button onClick={() => checkNow(wl.id)} className="btn-secondary text-xs">
                <RefreshCw className="h-3.5 w-3.5" /> Check Now
              </button>
              <button
                onClick={async () => {
                  await apiFetch(`/watchlist/${wl.id}`, { method: "DELETE" });
                  await refresh();
                }}
                className="btn-secondary text-xs text-rose-300"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        ))}
        {watchlist.length === 0 && (
          <p className="text-xs text-slate-500">No watchlist companies yet. Add one above to monitor openings.</p>
        )}
      </div>

      <div className="card p-5 space-y-3">
        <h2 className="text-sm font-semibold text-white">Role-First Preferences ({prefs.length})</h2>
        <div className="grid gap-3 md:grid-cols-2">
          {prefs.map((p) => (
            <div key={p.id} className="rounded-lg border border-slate-800 bg-slate-900/50 p-3.5">
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium text-white">{p.name}</span>
                <button
                  onClick={async () => {
                    await apiFetch(`/preferences/${p.id}`, { method: "DELETE" });
                    await refresh();
                  }}
                  className="text-slate-500 hover:text-rose-400"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="mt-1.5 flex flex-wrap gap-1">
                {p.desired_roles.map((r) => (
                  <span key={r} className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">{r}</span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
