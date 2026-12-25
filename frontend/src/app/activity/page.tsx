"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import type { ActivityLog } from "@/lib/types";

export default function ActivityPage() {
  const [logs, setLogs] = useState<ActivityLog[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<ActivityLog[]>("/activity?limit=100")
      .then(setLogs)
      .catch(() => setError("Please sign in on the Overview page first."));
  }, []);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold text-white">Activity Log</h1>
        <p className="text-sm text-slate-400">
          Chronological, append-only audit trail of every user, agent, system, and executor action.
        </p>
      </div>
      {error && <div className="text-xs text-rose-300">{error}</div>}
      <div className="card divide-y divide-slate-800/80">
        {logs.map((entry) => (
          <div key={entry.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5">
            <div>
              <div className="text-sm text-slate-100">{entry.summary}</div>
              <div className="mt-0.5 text-xs text-slate-500">
                <span className="uppercase text-sky-400">{entry.actor_type}</span> • {entry.actor_name} • {entry.event_type}
              </div>
            </div>
            <div className="text-xs text-slate-500">{new Date(entry.created_at).toLocaleString()}</div>
          </div>
        ))}
        {logs.length === 0 && !error && (
          <div className="p-8 text-center text-sm text-slate-500">No events recorded yet.</div>
        )}
      </div>
    </div>
  );
}
