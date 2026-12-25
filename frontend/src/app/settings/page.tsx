"use client";

import { useEffect, useState } from "react";
import { PauseCircle, PlayCircle } from "lucide-react";
import { apiFetch, setStoredToken } from "@/lib/api";
import type { SystemSettings } from "@/lib/types";

export default function SettingsPage() {
  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    const s = await apiFetch<SystemSettings>("/settings");
    setSettings(s);
  }

  useEffect(() => {
    refresh().catch(() => setError("Please sign in on the Overview page first."));
  }, []);

  async function togglePause() {
    if (!settings) return;
    if (settings.automation_paused) {
      await apiFetch("/settings/automation/resume", { method: "POST" });
    } else {
      await apiFetch("/settings/automation/pause", {
        method: "POST",
        body: JSON.stringify({ reason: "Paused from Settings dashboard" }),
      });
    }
    await refresh();
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-white">Settings &amp; Safety Controls</h1>
          <p className="text-sm text-slate-400">
            Free/open-source model config, Cloudflare R2 storage status, and global automation kill switch.
          </p>
        </div>
        <button
          onClick={() => {
            setStoredToken(null);
            window.location.href = "/";
          }}
          className="btn-secondary text-xs"
        >
          Sign Out
        </button>
      </div>

      {error && <div className="text-xs text-rose-300">{error}</div>}
      {settings && (
        <>
          <div className="card flex flex-wrap items-center justify-between gap-4 p-6">
            <div>
              <h2 className="text-base font-semibold text-white">Global Automation Pause Switch</h2>
              <p className="mt-1 text-xs text-slate-400">
                Status: {settings.automation_paused ? `PAUSED (${settings.automation_paused_reason || "manual"})` : "Active (HITL approvals still mandatory)"}
              </p>
            </div>
            <button onClick={togglePause} className={settings.automation_paused ? "btn-primary" : "btn-secondary"}>
              {settings.automation_paused ? (
                <>
                  <PlayCircle className="h-4 w-4" /> Resume Automation
                </>
              ) : (
                <>
                  <PauseCircle className="h-4 w-4 text-amber-400" /> Pause All Automation
                </>
              )}
            </button>
          </div>

          <div className="card grid gap-4 p-6 sm:grid-cols-2 lg:grid-cols-3">
            {[
              ["Environment", settings.app_env],
              ["LLM Mode (Open-Source)", settings.llm_mode],
              ["Primary Model", settings.llm_model_primary],
              ["Light Model", settings.llm_model_light],
              ["Embedding Mode", settings.embedding_mode],
              ["Embedding Model", `${settings.embedding_model} (${settings.embedding_dim}d)`],
              ["File Storage", settings.storage_backend],
              ["Gmail Mode", settings.gmail_mode],
              ["Browser Submit Mode", settings.browser_submit_mode],
            ].map(([k, v]) => (
              <div key={k} className="rounded-lg border border-slate-800 bg-slate-900/50 p-3.5">
                <div className="text-[11px] uppercase tracking-wider text-slate-500">{k}</div>
                <div className="mt-1 font-mono text-xs text-slate-100">{v}</div>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
