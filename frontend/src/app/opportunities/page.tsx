"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ExternalLink,
  FileText,
  RefreshCw,
  Search,
  ShieldAlert,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { DiscoveryRunSummary, JobMatch, JobOpening } from "@/lib/types";

export default function OpportunitiesPage() {
  const [jobs, setJobs] = useState<JobOpening[]>([]);
  const [matchesByJob, setMatchesByJob] = useState<Record<string, JobMatch>>({});
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [running, setRunning] = useState(false);
  const [evaluating, setEvaluating] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refresh(q = query, st = statusFilter) {
    const params = new URLSearchParams();
    if (q.trim()) params.set("q", q.trim());
    if (st) params.set("status", st);
    const [jobRows, matchRows] = await Promise.all([
      apiFetch<JobOpening[]>(`/jobs?${params.toString()}`),
      apiFetch<JobMatch[]>("/matches"),
    ]);
    setJobs(jobRows);
    const map: Record<string, JobMatch> = {};
    for (const m of matchRows) {
      if (!map[m.job_opening_id] || m.overall_score > map[m.job_opening_id].overall_score) {
        map[m.job_opening_id] = m;
      }
    }
    setMatchesByJob(map);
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
        `Discovery (${res.mode}): ${res.created_count} new, ${res.duplicate_skipped_count} duplicates skipped, ${res.expired_count} expired, ${res.injection_flagged_count} injection flags.`
      );
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Discovery run failed.");
    } finally {
      setRunning(false);
    }
  }

  async function evaluateAll() {
    setEvaluating(true);
    setError(null);
    try {
      const rows = await apiFetch<JobMatch[]>("/matching/evaluate-all", { method: "POST" });
      setNotice(`Agent C evaluated ${rows.length} active opportunities against your verified profile & resumes.`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evaluation failed.");
    } finally {
      setEvaluating(false);
    }
  }

  async function overrideMatch(matchId: string, override_status: "shortlist" | "skip") {
    await apiFetch(`/matches/${matchId}/override`, {
      method: "PATCH",
      body: JSON.stringify({ override_status }),
    });
    setNotice(`Decision overridden to '${override_status}' and logged as feedback for Agent H.`);
    await refresh();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Opportunities</h1>
          <p className="text-sm text-slate-400">
            Agent B discovery paired with Agent C explainable matching, eligibility gates, and resume recommendations.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button disabled={running} onClick={() => runDiscovery("both")} className="btn-secondary text-xs">
            <RefreshCw className={`h-3.5 w-3.5 ${running ? "animate-spin" : ""}`} /> Discover
          </button>
          <button disabled={evaluating} onClick={evaluateAll} className="btn-primary text-xs">
            <Sparkles className={`h-3.5 w-3.5 ${evaluating ? "animate-pulse" : ""}`} /> Evaluate Matches (Agent C)
          </button>
        </div>
      </div>

      {notice && (
        <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2 text-xs text-sky-200">{notice}</div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">{error}</div>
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
        <button onClick={() => refresh(query, statusFilter)} className="btn-secondary text-xs">Filter</button>
      </div>

      <div className="space-y-4">
        {jobs.map((job) => {
          const match = matchesByJob[job.id];
          const effectiveAction = match?.user_override_status || match?.recommended_action;
          return (
            <div key={job.id} className="card p-5 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-semibold text-white">{job.title}</h3>
                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium uppercase ${
                      job.status === "active"
                        ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                        : "bg-rose-500/15 text-rose-300 border border-rose-500/30"
                    }`}>{job.status}</span>
                    {match && (
                      <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                        match.overall_score >= 65
                          ? "bg-sky-500/20 text-sky-200 border border-sky-500/40"
                          : "bg-slate-800 text-slate-300"
                      }`}>
                        Match {Math.round(match.overall_score)}/100
                      </span>
                    )}
                    {effectiveAction && (
                      <span className="rounded bg-indigo-500/15 border border-indigo-500/30 px-2 py-0.5 text-[10px] uppercase text-indigo-200">
                        {effectiveAction}
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    {job.company_name} • {job.location_raw || "Unspecified"} • {job.work_mode || "unspecified"}
                    {job.compensation_raw ? ` • ${job.compensation_raw}` : ""}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {match && (
                    <>
                      <button onClick={() => overrideMatch(match.id, "shortlist")} className="btn-secondary text-xs" title="Shortlist & log feedback">
                        <ThumbsUp className="h-3.5 w-3.5 text-emerald-400" />
                      </button>
                      <button onClick={() => overrideMatch(match.id, "skip")} className="btn-secondary text-xs" title="Skip & log feedback">
                        <ThumbsDown className="h-3.5 w-3.5 text-rose-400" />
                      </button>
                    </>
                  )}
                  <a href={job.apply_url} target="_blank" rel="noopener noreferrer" className="btn-primary text-xs">
                    Apply Link <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                </div>
              </div>

              {match && (
                <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3.5 text-xs space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-slate-300">
                    <span className="inline-flex items-center gap-1.5">
                      <FileText className="h-3.5 w-3.5 text-sky-400" />
                      Recommended Resume: <strong className="text-white">{match.recommended_resume_label || "Upload a resume"}</strong>
                    </span>
                    <span className="text-[11px] text-slate-500">Confidence: {Math.round(match.confidence * 100)}%</span>
                  </div>
                  {match.match_reasons.length > 0 && (
                    <div className="text-slate-300">Why it matches: {match.match_reasons.join(" ")}</div>
                  )}
                  {match.missing_skills.length > 0 && (
                    <div className="text-amber-300">Missing skills: {match.missing_skills.join(", ")}</div>
                  )}
                  {match.eligibility_concerns.length > 0 && (
                    <div className="text-rose-300">Eligibility concerns: {match.eligibility_concerns.join(" ")}</div>
                  )}
                  {match.uncertainty_notes && (
                    <div className="text-slate-400 italic">Uncertainty: {match.uncertainty_notes}</div>
                  )}
                </div>
              )}

              <div className="flex flex-wrap gap-1.5">
                {job.required_skills.map((skill) => (
                  <span key={skill} className="rounded bg-sky-500/10 px-2 py-0.5 text-[11px] text-sky-300 border border-sky-500/20">{skill}</span>
                ))}
              </div>

              {job.raw_injection_flag && (
                <div className="flex items-center gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                  <ShieldAlert className="h-4 w-4 shrink-0" />
                  Prompt-injection pattern detected in untrusted JD content. Routed to manual review.
                </div>
              )}
              {job.status === "expired" && (
                <div className="flex items-center gap-2 rounded-lg border border-amber-500/20 bg-amber-500/5 px-3 py-1.5 text-xs text-amber-200">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                  Deadline passed — excluded from active outreach.
                </div>
              )}
            </div>
          );
        })}
        {jobs.length === 0 && (
          <div className="card p-10 text-center text-sm text-slate-500">
            No openings yet. Click <strong>Discover</strong> then <strong>Evaluate Matches (Agent C)</strong>.
          </div>
        )}
      </div>
    </div>
  );
}
