"use client";

import { useEffect, useState } from "react";
import { Plus, Trash2, CheckCircle2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { CareerTrack, Experience, Profile, Project, Skill } from "@/lib/types";

export default function OnboardingPage() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [tracks, setTracks] = useState<CareerTrack[]>([]);
  const [skills, setSkills] = useState<Skill[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [experiences, setExperiences] = useState<Experience[]>([]);
  const [notice, setNotice] = useState<string | null>(null);

  const [newSkill, setNewSkill] = useState({ name: "", category: "ml" });
  const [newProject, setNewProject] = useState({ title: "", summary: "", tech_stack: "" });
  const [newExp, setNewExp] = useState({ organization: "", title: "", exp_type: "research", highlight: "" });

  async function refresh() {
    const [p, t, s, pr, ex] = await Promise.all([
      apiFetch<Profile>("/profile"),
      apiFetch<CareerTrack[]>("/career-tracks"),
      apiFetch<Skill[]>("/skills"),
      apiFetch<Project[]>("/projects"),
      apiFetch<Experience[]>("/experiences"),
    ]);
    setProfile(p);
    setTracks(t);
    setSkills(s);
    setProjects(pr);
    setExperiences(ex);
  }

  useEffect(() => {
    refresh().catch(() => setNotice("Please sign in on the Overview page first."));
  }, []);

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault();
    if (!profile) return;
    await apiFetch<Profile>("/profile", {
      method: "PATCH",
      body: JSON.stringify({
        full_name: profile.full_name,
        degree: profile.degree,
        university: profile.university,
        graduation_date: profile.graduation_date,
        gpa: profile.gpa,
        location: profile.location,
        work_authorization: profile.work_authorization,
        bio: profile.bio,
        links: profile.links,
      }),
    });
    setNotice("Profile saved. Version incremented and logged to Activity Log.");
    await refresh();
  }

  async function addSkill(e: React.FormEvent) {
    e.preventDefault();
    if (!newSkill.name.trim()) return;
    await apiFetch("/skills", { method: "POST", body: JSON.stringify(newSkill) });
    setNewSkill({ name: "", category: "ml" });
    await refresh();
  }

  async function addProject(e: React.FormEvent) {
    e.preventDefault();
    if (!newProject.title.trim()) return;
    await apiFetch("/projects", {
      method: "POST",
      body: JSON.stringify({
        title: newProject.title,
        summary: newProject.summary,
        tech_stack: newProject.tech_stack.split(",").map((x) => x.trim()).filter(Boolean),
      }),
    });
    setNewProject({ title: "", summary: "", tech_stack: "" });
    await refresh();
  }

  async function addExperience(e: React.FormEvent) {
    e.preventDefault();
    if (!newExp.organization.trim()) return;
    await apiFetch("/experiences", {
      method: "POST",
      body: JSON.stringify({
        organization: newExp.organization,
        title: newExp.title,
        exp_type: newExp.exp_type,
        highlights: newExp.highlight ? [newExp.highlight] : [],
      }),
    });
    setNewExp({ organization: "", title: "", exp_type: "research", highlight: "" });
    await refresh();
  }

  if (!profile) {
    return <div className="p-6 text-sm text-slate-400">{notice || "Loading profile…"}</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-white">Career Profile & Onboarding</h1>
          <p className="text-sm text-slate-400">
            All details are editable. ATOM never invents qualifications or overwrites verified facts automatically.
          </p>
        </div>
        <button
          onClick={async () => {
            await apiFetch("/onboarding/complete", { method: "POST" });
            setNotice("Onboarding marked complete.");
          }}
          className="btn-secondary"
        >
          <CheckCircle2 className="h-4 w-4 text-emerald-400" /> Mark Onboarding Complete
        </button>
      </div>

      {notice && (
        <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2 text-xs text-sky-200">
          {notice}
        </div>
      )}

      <form onSubmit={saveProfile} className="card space-y-4 p-6">
        <h2 className="text-sm font-semibold text-white">Core Academic & Contact Profile</h2>
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-slate-400">Full Name</label>
            <input className="input-dark" value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">University</label>
            <input className="input-dark" value={profile.university || ""} onChange={(e) => setProfile({ ...profile, university: e.target.value })} />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Degree</label>
            <input className="input-dark" value={profile.degree || ""} onChange={(e) => setProfile({ ...profile, degree: e.target.value })} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs text-slate-400">Graduation Date</label>
              <input className="input-dark" placeholder="e.g. 2027" value={profile.graduation_date || ""} onChange={(e) => setProfile({ ...profile, graduation_date: e.target.value })} />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">GPA / CPI</label>
              <input className="input-dark" placeholder="e.g. 8.9/10" value={profile.gpa || ""} onChange={(e) => setProfile({ ...profile, gpa: e.target.value })} />
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">GitHub URL</label>
            <input className="input-dark" value={profile.links?.github || ""} onChange={(e) => setProfile({ ...profile, links: { ...profile.links, github: e.target.value } })} />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">LinkedIn URL</label>
            <input className="input-dark" value={profile.links?.linkedin || ""} onChange={(e) => setProfile({ ...profile, links: { ...profile.links, linkedin: e.target.value } })} />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Personal Website</label>
            <input className="input-dark" value={profile.links?.website || ""} onChange={(e) => setProfile({ ...profile, links: { ...profile.links, website: e.target.value } })} />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Location</label>
            <input className="input-dark" value={profile.location || ""} onChange={(e) => setProfile({ ...profile, location: e.target.value })} />
          </div>
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-400">Professional Biography</label>
          <textarea className="input-dark min-h-[80px]" value={profile.bio || ""} onChange={(e) => setProfile({ ...profile, bio: e.target.value })} />
        </div>
        <button type="submit" className="btn-primary">Save Verified Profile (v{profile.version})</button>
      </form>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Career Tracks ({tracks.length})</h2>
          {tracks.map((t) => (
            <div key={t.id} className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium text-white">{t.name}</span>
                <span className="text-[11px] text-sky-400">Priority {t.priority}</span>
              </div>
              <p className="mt-1 text-xs text-slate-400">{t.description}</p>
            </div>
          ))}
        </div>

        <div className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Verified Skills ({skills.length})</h2>
          <div className="flex flex-wrap gap-2">
            {skills.map((s) => (
              <span key={s.id} className="inline-flex items-center gap-1.5 rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs text-slate-200">
                {s.name}
                <button
                  onClick={async () => {
                    await apiFetch(`/skills/${s.id}`, { method: "DELETE" });
                    await refresh();
                  }}
                  className="text-slate-500 hover:text-rose-400"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </span>
            ))}
          </div>
          <form onSubmit={addSkill} className="flex gap-2 pt-2">
            <input className="input-dark" placeholder="Add skill (e.g. CUDA)" value={newSkill.name} onChange={(e) => setNewSkill({ ...newSkill, name: e.target.value })} />
            <select className="input-dark w-32" value={newSkill.category} onChange={(e) => setNewSkill({ ...newSkill, category: e.target.value })}>
              <option value="language">language</option>
              <option value="ml">ml</option>
              <option value="math">math</option>
              <option value="finance">finance</option>
              <option value="tool">tool</option>
            </select>
            <button className="btn-secondary shrink-0" type="submit"><Plus className="h-4 w-4" /></button>
          </form>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Projects ({projects.length})</h2>
          {projects.map((p) => (
            <div key={p.id} className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
              <div className="flex justify-between">
                <span className="text-sm font-medium text-white">{p.title}</span>
                <button onClick={async () => { await apiFetch(`/projects/${p.id}`, { method: "DELETE" }); await refresh(); }} className="text-slate-500 hover:text-rose-400"><Trash2 className="h-3.5 w-3.5" /></button>
              </div>
              <p className="mt-1 text-xs text-slate-400">{p.summary}</p>
            </div>
          ))}
          <form onSubmit={addProject} className="space-y-2 pt-2">
            <input className="input-dark" placeholder="Project title" value={newProject.title} onChange={(e) => setNewProject({ ...newProject, title: e.target.value })} />
            <textarea className="input-dark" placeholder="Factual summary & impact" value={newProject.summary} onChange={(e) => setNewProject({ ...newProject, summary: e.target.value })} />
            <input className="input-dark" placeholder="Tech stack (comma-separated)" value={newProject.tech_stack} onChange={(e) => setNewProject({ ...newProject, tech_stack: e.target.value })} />
            <button className="btn-secondary" type="submit"><Plus className="h-4 w-4" /> Add Project</button>
          </form>
        </div>

        <div className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Experiences & Research ({experiences.length})</h2>
          {experiences.map((ex) => (
            <div key={ex.id} className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
              <div className="flex justify-between">
                <span className="text-sm font-medium text-white">{ex.title} @ {ex.organization}</span>
                <button onClick={async () => { await apiFetch(`/experiences/${ex.id}`, { method: "DELETE" }); await refresh(); }} className="text-slate-500 hover:text-rose-400"><Trash2 className="h-3.5 w-3.5" /></button>
              </div>
              <div className="mt-0.5 text-[11px] uppercase text-sky-400">{ex.exp_type}</div>
            </div>
          ))}
          <form onSubmit={addExperience} className="space-y-2 pt-2">
            <input className="input-dark" placeholder="Organization" value={newExp.organization} onChange={(e) => setNewExp({ ...newExp, organization: e.target.value })} />
            <input className="input-dark" placeholder="Title / Role" value={newExp.title} onChange={(e) => setNewExp({ ...newExp, title: e.target.value })} />
            <select className="input-dark" value={newExp.exp_type} onChange={(e) => setNewExp({ ...newExp, exp_type: e.target.value })}>
              <option value="research">research</option>
              <option value="internship">internship</option>
              <option value="hackathon">hackathon</option>
              <option value="leadership">leadership</option>
              <option value="extracurricular">extracurricular</option>
            </select>
            <input className="input-dark" placeholder="Key factual highlight" value={newExp.highlight} onChange={(e) => setNewExp({ ...newExp, highlight: e.target.value })} />
            <button className="btn-secondary" type="submit"><Plus className="h-4 w-4" /> Add Experience</button>
          </form>
        </div>
      </div>
    </div>
  );
}
