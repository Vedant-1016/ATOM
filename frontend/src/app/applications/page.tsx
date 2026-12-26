"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, FileText, Play, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { ApplicationRecord, JobOpening } from "@/lib/types";

export default function ApplicationsPage() {
  const [jobs, setJobs] = useState<JobOpening[]>([]);
  const [apps, setApps] = useState<ApplicationRecord[]>([]);
  const [selectedJobId, setSelectedJobId] = useState("");
  const [draftValues, setDraftValues] = useState<Record<string, Record<string, string>>>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    const [jRows, aRows] = await Promise.all([
      apiFetch<JobOpening[]>("/jobs?status=active"),
      apiFetch<ApplicationRecord[]>("/applications"),
    ]);
    setJobs(jRows);
    setApps(aRows);
    if (!selectedJobId && jRows.length > 0) setSelectedJobId(jRows[0].id);
  }

  useEffect(() => {
    refresh().catch(() => setError("Please sign in on the Overview page first."));
  }, []);

  async function prepare() {
    if (!selectedJobId) return;
    setError(null);
    setNotice(null);
    try {
      await apiFetch("/applications/prepare", {
        method: "POST",
        body: JSON.stringify({ job_opening_id: selectedJobId }),
      });
      setNotice("Agent F prepared form preview (dry-run mode). Resolve any flagged questions below.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preparation failed.");
    }
  }

  async function saveAnswers(app: ApplicationRecord) {
    const vals = draftValues[app.id] || {};
    const answers = Object.entries(vals).map(([field_key, value]) => ({ field_key, value }));
    if (answers.length === 0) return;
    await apiFetch(`/applications/${app.id}/answers`, {
      method: "PATCH",
      body: JSON.stringify({ answers }),
    });
    setNotice(`Saved confirmed answers for ${app.job_title}.`);
    await refresh();
  }

  async function requestApproval(app: ApplicationRecord) {
    setError(null);
    try {
      await apiFetch(`/applications/${app.id}/request-approval`, { method: "POST" });
      setNotice("Sent exact application snapshot to Approval Center.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cannot request approval yet.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-white">Applications (Agent F)</h1>
        <p className="text-sm text-slate-400">
          Inspect portal forms, resolve unknown questions honestly, handle OTP/CAPTCHA handoffs, and submit only after Approval Center authorization.
        </p>
      </div>

      {notice && <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2 text-xs text-sky-200">{notice}</div>}
      {error && <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">{error}</div>}

      <div className="card flex flex-wrap items-end gap-3 p-5">
        <div className="min-w-[260px] flex-1">
          <label className="mb-1 block text-xs text-slate-400">Active Job Opening</label>
          <select className="input-dark" value={selectedJobId} onChange={(e) => setSelectedJobId(e.target.value)}>
            {jobs.map((j) => (
              <option key={j.id} value={j.id}>{j.company_name} — {j.title}</option>
            ))}
          </select>
        </div>
        <button onClick={prepare} className="btn-primary text-xs">
          <Play className="h-3.5 w-3.5" /> Prepare Application (Dry-Run)
        </button>
      </div>

      <div className="space-y-4">
        {apps.map((app) => (
          <div key={app.id} className="card space-y-4 p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-base font-semibold text-white">{app.job_title}</h3>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-sky-300">
                    {app.lifecycle_status.replaceAll("_", " ")}
                  </span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-slate-400">
                    {app.portal_type}
                  </span>
                </div>
                <p className="mt-1 flex items-center gap-2 text-xs text-slate-400">
                  <span>{app.company_name}</span>
                  <span>•</span>
                  <span className="inline-flex items-center gap-1">
                    <FileText className="h-3 w-3" /> {app.resume_label || "No resume"}
                  </span>
                </p>
              </div>
              <div className="flex gap-2">
                <button onClick={() => saveAnswers(app)} className="btn-secondary text-xs">
                  Save Answers
                </button>
                <button onClick={() => requestApproval(app)} className="btn-primary text-xs">
                  <ShieldCheck className="h-3.5 w-3.5" /> Request Submit Approval
                </button>
              </div>
            </div>

            {app.handoff_required && (
              <div className="flex items-center gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                Manual Handoff Required: {app.handoff_reason}
              </div>
            )}

            <div className="grid gap-3 md:grid-cols-2">
              {app.answers.map((ans) => {
                const current =
                  draftValues[app.id]?.[ans.field_key] ??
                  ans.user_confirmed_value ??
                  ans.proposed_value ??
                  "";
                return (
                  <div key={ans.id} className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
                    <div className="mb-1 flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-200">
                        {ans.field_label} {ans.is_required ? "*" : ""}
                      </span>
                      {ans.needs_user_input ? (
                        <span className="text-[10px] font-semibold uppercase text-amber-300">Needs Input</span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-[10px] text-emerald-400">
                          <CheckCircle2 className="h-3 w-3" /> {ans.value_source}
                        </span>
                      )}
                    </div>
                    <input
                      className="input-dark text-xs"
                      value={current}
                      placeholder={ans.uncertainty_note || "Enter verified value"}
                      onChange={(e) =>
                        setDraftValues({
                          ...draftValues,
                          [app.id]: { ...(draftValues[app.id] || {}), [ans.field_key]: e.target.value },
                        })
                      }
                    />
                  </div>
                );
              })}
            </div>
          </div>
        ))}
        {apps.length === 0 && (
          <div className="card p-10 text-center text-sm text-slate-500">
            No applications prepared yet. Pick an active job above and click <strong>Prepare Application</strong>.
          </div>
        )}
      </div>
    </div>
  );
}
