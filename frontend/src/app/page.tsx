"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  FileText,
  Layers,
  ShieldCheck,
  Sparkles,
  UserCheck,
} from "lucide-react";
import { apiFetch, getStoredToken, setStoredToken } from "@/lib/api";
import type { ActivityLog, OnboardingStatus, Profile, User } from "@/lib/types";

export default function OverviewPage() {
  const [user, setUser] = useState<User | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [status, setStatus] = useState<OnboardingStatus | null>(null);
  const [activity, setActivity] = useState<ActivityLog[]>([]);
  const [email, setEmail] = useState("vedant@local.atom");
  const [password, setPassword] = useState("ChangeMeNow!123");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  async function loadDashboard() {
    try {
      setError(null);
      const [me, prof, st, logs] = await Promise.all([
        apiFetch<User>("/auth/me"),
        apiFetch<Profile>("/profile"),
        apiFetch<OnboardingStatus>("/onboarding/status"),
        apiFetch<ActivityLog[]>("/activity?limit=6"),
      ]);
      setUser(me);
      setProfile(prof);
      setStatus(st);
      setActivity(logs);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (getStoredToken()) {
      loadDashboard();
    } else {
      setLoading(false);
    }
  }, []);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const res = await apiFetch<{ access_token: string; user: User }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setStoredToken(res.access_token);
      await loadDashboard();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    }
  }

  if (loading) {
    return <div className="p-10 text-sm text-slate-400">Initializing ATOM workspace…</div>;
  }

  if (!user) {
    return (
      <div className="mx-auto mt-12 max-w-md">
        <div className="card p-8 shadow-2xl shadow-sky-950/20">
          <div className="mb-6 flex items-center gap-3">
            <img src="/atom-mark.svg" alt="ATOM" className="h-11 w-11" />
            <div>
              <h1 className="text-xl font-semibold text-white">ATOM — Vedant&apos;s PA1</h1>
              <p className="text-xs text-slate-400">Your Personal Autonomous Intelligence.</p>
            </div>
          </div>

          <form onSubmit={handleLogin} className="space-y-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Email</label>
              <input
                type="email"
                className="input-dark"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Password</label>
              <input
                type="password"
                className="input-dark"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </div>
            {error && (
              <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                {error}
              </div>
            )}
            <button type="submit" className="btn-primary w-full">
              Sign in to Command Center
            </button>
          </form>

          <p className="mt-5 text-[11px] leading-relaxed text-slate-500">
            Default local dev owner credentials are configured in <code className="text-slate-300">.env.example</code>.
            No Gmail accounts or real job portals are connected in Phase 1.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full border border-sky-500/25 bg-sky-500/10 px-2.5 py-0.5 text-[11px] font-medium text-sky-300">
            <Sparkles className="h-3 w-3" /> Phase 1 Active
          </div>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
            Welcome back, {profile?.full_name || "Vedant"}
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            {profile?.degree || "Configure your degree"} • {profile?.university || "Configure your university"}
          </p>
        </div>
        <div className="flex gap-2">
          <Link href="/onboarding" className="btn-secondary">
            <UserCheck className="h-4 w-4" /> Edit Profile
          </Link>
          <Link href="/resumes" className="btn-primary">
            <FileText className="h-4 w-4" /> Upload Resume
          </Link>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="card p-5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Profile Completeness</span>
            <UserCheck className="h-4 w-4 text-sky-400" />
          </div>
          <div className="mt-2 text-3xl font-semibold text-white">
            {status?.completeness_score ?? 0}%
          </div>
          <div className="mt-2 h-1.5 w-full rounded-full bg-slate-800">
            <div
              className="h-1.5 rounded-full bg-gradient-to-r from-sky-500 to-emerald-400"
              style={{ width: `${status?.completeness_score ?? 0}%` }}
            />
          </div>
        </div>
        <div className="card p-5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Career Tracks</span>
            <Layers className="h-4 w-4 text-indigo-400" />
          </div>
          <div className="mt-2 text-3xl font-semibold text-white">
            {status?.counts.career_tracks ?? 0}
          </div>
          <p className="mt-1 text-xs text-slate-500">Configurable per role focus</p>
        </div>
        <div className="card p-5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Resume Library</span>
            <FileText className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 text-3xl font-semibold text-white">
            {status?.counts.resumes ?? 0}
          </div>
          <p className="mt-1 text-xs text-slate-500">PDFs indexed for Agent A</p>
        </div>
        <div className="card p-5">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Safety Control</span>
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 text-xl font-semibold text-white">
            {user.automation_paused ? "Paused" : "HITL Ready"}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Verified skills: {status?.counts.skills ?? 0} • Projects: {status?.counts.projects ?? 0}
          </p>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="card p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-white">
              <Activity className="h-4 w-4 text-sky-400" /> Recent Activity Log
            </h2>
            <Link href="/activity" className="text-xs text-sky-400 hover:underline">
              View all
            </Link>
          </div>
          <div className="space-y-2.5">
            {activity.map((entry) => (
              <div
                key={entry.id}
                className="flex items-start justify-between gap-4 rounded-lg border border-slate-800/70 bg-slate-900/50 px-3.5 py-2.5"
              >
                <div>
                  <div className="text-xs font-medium text-slate-200">{entry.summary}</div>
                  <div className="mt-0.5 text-[11px] text-slate-500">
                    {entry.actor_name} • {entry.event_type}
                  </div>
                </div>
                <span className="shrink-0 text-[10px] text-slate-500">
                  {new Date(entry.created_at).toLocaleTimeString()}
                </span>
              </div>
            ))}
            {activity.length === 0 && (
              <p className="text-xs text-slate-500">No activity recorded yet.</p>
            )}
          </div>
        </div>

        <div className="card p-5">
          <h2 className="mb-3 text-sm font-semibold text-white">Missing Profile Details</h2>
          {status && status.missing_fields.length > 0 ? (
            <ul className="space-y-2">
              {status.missing_fields.slice(0, 8).map((field) => (
                <li
                  key={field}
                  className="flex items-center justify-between rounded-lg border border-amber-500/20 bg-amber-500/5 px-3 py-1.5 text-xs text-amber-200"
                >
                  <span>{field.replaceAll("_", " ")}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-emerald-300">All essential profile fields are filled.</p>
          )}
          <Link
            href="/onboarding"
            className="mt-4 inline-flex items-center gap-1 text-xs font-medium text-sky-400 hover:underline"
          >
            Complete career profile <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>
    </div>
  );
}
