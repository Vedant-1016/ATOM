"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, ExternalLink, RefreshCw, Search, ShieldAlert } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { DiscoveryRunSummary, JobOpening } from "@/lib/types";

export default function OpportunitiesPage() {
  const [jobs, setJobs] = useState<JobOpening[]>([]);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [running, setRunning] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refresh(q = query, st = statusFilter) {
    const params = new URLSearchParams();
    if (q.trim()) params.set("q", q.trim());
    if (st) params.set("status", st);
    const data = await apiFetch<JobOpening[]>(`/jobs?${params.toString()}`);
    setJobs(data);
  }

  useEffect(() => {
    refresh().catch(() => setError("Please sign in on the Overview page first."));
  }, []);

  async function runDiscovery(mode: "company_first" | "role_first" | "both") {
    setRunning(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiFetch<DiscoveryRunSummary>("/discovery/run", {
        method: "POST",
        body: JSON.stringify({ mode }),
      });
      setNotice(
        `Discovery (${res.mode}, ${res.discovery_source_mode}): ${res.created_count} new, ${res.duplicate_skipped_count} duplicates skipped, ${res.expired_count} expired, ${res.injection_flagged_count} injection flags.`
      );
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Discovery run failed.");
    } finally {
      setRunning(false);
    }
  }

  async function verifyJob(id: string) {
    setError(null);
    try {
      const res = await apiFetch<{ status: string; reason: string }>(`/jobs/${id}/verify-active`, {
        method: "POST",
      });
      setNotice(`Liveness check: ${res.status} — ${res.reason}`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Opportunities</h1>
          <p className="text-sm text-slate-400">
            Deduplicated openings discovered via Agent B with active-link checks and prompt-injection flagging.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button disabled={running} onClick={() => runDiscovery("company_first")} className="btn-secondary text-xs">
            Company-First
          </button>
          <button disabled={running} onClick={() => runDiscovery("role_first")} className="btn-secondary text-xs">
            Role-First
          </button>
          <button disabled={running} onClick={() => runDiscovery("both")} className="btn-primary text-xs">
            <RefreshCw className={`h-3.5 w-3.5 ${running ? "animate-spin" : ""}`} /> Run Both Modes
          </button>
        </div>
      </div>

      {notice && (
        <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2 text-xs text-sky-200">
          {notice}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">
          {error}
        </div>
      )}

      <div className="card flex flex-wrap gap-3 p-4">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            className="input-dark pl-9"
            placeholder="Search company, title, or skills…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && refresh(query, statusFilter)}
          />
        </div>
        <select
          className="input-dark w-40"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            refresh(query, e.target.value);
          }}
        >
          <option value="">All statuses</option>
          <option value="active">Active</option>
          <option value="expired">Expired</option>
          <option value="closed">Closed</option>
          <option value="unreachable">Unreachable</option>
        </select>
        <button onClick={() => refresh(query, statusFilter)} className="btn-secondary text-xs">
          Filter
        </button>
      </div>

      <div className="space-y-4">
        {jobs.map((job) => (
          <div key={job.id} className="card p-5">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-base font-semibold text-white">{job.title}</h3>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-medium uppercase ${
                      job.status === "active"
                        ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                        : job.status === "expired" || job.status === "closed"
                        ? "bg-rose-500/15 text-rose-300 border border-rose-500/30"
                        : "bg-amber-500/15 text-amber-300 border border-amber-500/30"
                    }`}
                  >
                    {job.status}
                  </span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-slate-400">
                    {job.source_type}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-400">
                  {job.company_name} • {job.location_raw || "Location unspecified"} • {job.work_mode || "unspecified"}
                  {job.compensation_raw ? ` • ${job.compensation_raw}` : ""}
                </p>
              </div>
              <div className="flex gap-2">
                <button onClick={() => verifyJob(job.id)} className="btn-secondary text-xs">
                  Verify Active
                </button>
                <a
                  href={job.apply_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-primary text-xs"
                >
                  Apply Link <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </div>
            </div>

            {job.description_clean && (
              <p className="mt-3 line-clamp-2 text-xs leading-relaxed text-slate-400">
                {job.description_clean}
              </p>
            )}

            <div className="mt-3 flex flex-wrap gap-1.5">
              {job.required_skills.map((skill) => (
                <span key={skill} className="rounded bg-sky-500/10 px-2 py-0.5 text-[11px] text-sky-300 border border-sky-500/20">
                  {skill}
                </span>
              ))}
            </div>

            {job.raw_injection_flag && (
              <div className="mt-3 flex items-center gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                <ShieldAlert className="h-4 w-4 shrink-0" />
                Prompt-injection pattern detected in untrusted JD content. Isolated by PromptGuard; cannot alter ATOM approvals.
              </div>
            )}

            {job.status === "expired" && (
              <div className="mt-3 flex items-center gap-2 rounded-lg border border-amber-500/20 bg-amber-500/5 px-3 py-1.5 text-xs text-amber-200">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                Deadline passed — excluded from active outreach.
              </div>
            )}
          </div>
        ))}
        {jobs.length === 0 && (
          <div className="card p-10 text-center text-sm text-slate-500">
            No openings discovered yet. Click <strong>Run Both Modes</strong> above to execute Agent B (uses safe fixture openings in dev mode).
          </div>
        )}
      </div>
    </div>
  );
}
