"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Lock, ShieldCheck, XCircle } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { ApprovalRecord } from "@/lib/types";

export default function ApprovalsPage() {
  const [approvals, setApprovals] = useState<ApprovalRecord[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refresh(st = statusFilter) {
    const qs = st ? `?status=${encodeURIComponent(st)}` : "";
    const rows = await apiFetch<ApprovalRecord[]>(`/approvals${qs}`);
    setApprovals(rows);
  }

  useEffect(() => {
    refresh().catch(() => setError("Please sign in on the Overview page first."));
  }, []);

  async function approve(a: ApprovalRecord) {
    setError(null);
    setNotice(null);
    try {
      await apiFetch(`/approvals/${a.id}/approve`, {
        method: "POST",
        body: JSON.stringify({ snapshot_hash: a.snapshot_hash, confirm: true }),
      });
      setNotice(`Approved & executed '${a.title}' (single-use hash verified).`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval failed.");
      await refresh();
    }
  }

  async function reject(a: ApprovalRecord) {
    setError(null);
    setNotice(null);
    try {
      await apiFetch(`/approvals/${a.id}/reject`, {
        method: "POST",
        body: JSON.stringify({ reason: "Rejected from Approval Center" }),
      });
      setNotice(`Rejected '${a.title}' and logged feedback.`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rejection failed.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-semibold text-white">
            <ShieldCheck className="h-6 w-6 text-emerald-400" /> Approval Center
          </h1>
          <p className="text-sm text-slate-400">
            Backend-enforced HITL firewall. Every external action requires an unconsumed, unexpired, SHA-256-matched approval.
          </p>
        </div>
        <select
          className="input-dark w-44"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            refresh(e.target.value);
          }}
        >
          <option value="">All statuses</option>
          <option value="pending">Pending</option>
          <option value="executed">Executed</option>
          <option value="rejected">Rejected</option>
          <option value="invalidated">Invalidated</option>
          <option value="expired">Expired</option>
        </select>
      </div>

      {notice && <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-200">{notice}</div>}
      {error && <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">{error}</div>}

      <div className="space-y-4">
        {approvals.map((a) => (
          <div key={a.id} className="card space-y-4 p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-base font-semibold text-white">{a.title}</h3>
                  <span className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold uppercase ${
                    a.status === "pending"
                      ? "bg-amber-500/15 text-amber-300 border border-amber-500/30"
                      : a.status === "executed"
                      ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                      : "bg-rose-500/15 text-rose-300 border border-rose-500/30"
                  }`}>{a.status}</span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] font-mono text-slate-300">
                    scope: {a.permission_scope}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-400">
                  <strong>Why:</strong> {a.rationale}
                </p>
                <p className="mt-0.5 text-xs text-slate-400">
                  <strong>What happens after approval:</strong> {a.expected_outcome}
                </p>
              </div>
              {a.status === "pending" && (
                <div className="flex gap-2">
                  <button onClick={() => approve(a)} className="btn-primary text-xs">
                    <CheckCircle2 className="h-3.5 w-3.5" /> Approve &amp; Execute
                  </button>
                  <button onClick={() => reject(a)} className="btn-secondary text-xs text-rose-300">
                    <XCircle className="h-3.5 w-3.5" /> Reject
                  </button>
                </div>
              )}
            </div>

            <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3.5 text-xs space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px] text-slate-400">
                <span className="inline-flex items-center gap-1">
                  <Lock className="h-3 w-3 text-sky-400" /> SHA-256: {a.snapshot_hash.slice(0, 24)}…
                </span>
                <span>Expires: {new Date(a.expires_at).toLocaleString()}</span>
              </div>
              <pre className="max-h-56 overflow-auto whitespace-pre-wrap rounded bg-obsidian/70 p-3 font-mono text-[11px] text-slate-200">
                {JSON.stringify(a.action_snapshot, null, 2)}
              </pre>
            </div>
          </div>
        ))}
        {approvals.length === 0 && (
          <div className="card p-10 text-center text-sm text-slate-500">
            No approvals yet. Generate a draft in <strong>Cold Emails</strong> and click <strong>Request Send Approval</strong>.
          </div>
        )}
      </div>
    </div>
  );
}
