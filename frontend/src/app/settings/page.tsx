"use client";

import { useEffect, useState } from "react";
import { Mail, PauseCircle, PlayCircle, Unplug } from "lucide-react";
import { apiFetch, setStoredToken } from "@/lib/api";
import type { GmailStatus, SystemSettings } from "@/lib/types";

export default function SettingsPage() {
  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [gmail, setGmail] = useState<GmailStatus | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    const [s, g] = await Promise.all([
      apiFetch<SystemSettings>("/settings"),
      apiFetch<GmailStatus>("/settings/gmail/status"),
    ]);
    setSettings(s);
    setGmail(g);
  }

  useEffect(() => {
    refresh().catch(() => setError("Please sign in on the Overview page first."));
  }, []);

  async function connectGmail() {
    setError(null);
    setNotice(null);
    try {
      const res = await apiFetch<{ authorization_url: string }>("/settings/gmail/connect", {
        method: "POST",
      });
      if (gmail?.gmail_mode === "mock") {
        setNotice(
          "Gmail is in mock mode (no real Google OAuth configured). Add GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and set GMAIL_MODE=sandbox on Vercel to link a real Gmail account."
        );
      } else {
        window.location.href = res.authorization_url;
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start Gmail OAuth.");
    }
  }

  async function disconnectGmail() {
    setError(null);
    setNotice(null);
    await apiFetch("/settings/gmail/disconnect", { method: "POST" });
    setNotice("Disconnected Gmail OAuth credentials.");
    await refresh();
  }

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

      {notice && (
        <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2 text-xs text-sky-200">
          {notice}
        </div>
      )}
      {error && <div className="text-xs text-rose-300">{error}</div>}
      {settings && (
        <>
          <div className="card flex flex-wrap items-center justify-between gap-4 p-6">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <Mail className="h-4 w-4 text-sky-400" />
                <h2 className="text-base font-semibold text-white">Gmail OAuth Connection</h2>
                <span
                  className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${
                    gmail?.connected && gmail.gmail_mode !== "mock"
                      ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                      : gmail?.gmail_mode === "mock"
                      ? "border-amber-500/30 bg-amber-500/10 text-amber-200"
                      : "border-rose-500/30 bg-rose-500/10 text-rose-200"
                  }`}
                >
                  {gmail?.connected && gmail.gmail_mode !== "mock"
                    ? "Connected"
                    : gmail?.gmail_mode === "mock"
                    ? "Mock Mode (Not Real Gmail)"
                    : "Not Connected"}
                </span>
              </div>
              <p className="text-xs text-slate-400">
                {gmail?.connected
                  ? `Account: ${gmail.account_email} • Mode: ${gmail.gmail_mode} • Scopes: ${gmail.scopes.length}`
                  : `No Gmail account linked (current mode: ${gmail?.gmail_mode ?? settings.gmail_mode}). Real emails are NOT sent until OAuth is connected and mode is sandbox/live.`}
              </p>
              {gmail?.expires_at && (
                <p className="text-[11px] text-slate-500">
                  Token expires: {new Date(gmail.expires_at).toLocaleString()}
                </p>
              )}
            </div>
            <div className="flex gap-2">
              {gmail?.connected ? (
                <button onClick={disconnectGmail} className="btn-secondary text-xs text-rose-300">
                  <Unplug className="h-3.5 w-3.5" /> Disconnect
                </button>
              ) : (
                <button onClick={connectGmail} className="btn-primary text-xs">
                  <Mail className="h-3.5 w-3.5" /> Connect Gmail OAuth
                </button>
              )}
            </div>
          </div>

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
