"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, FileText, Trash2, Upload } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { Resume } from "@/lib/types";

export default function ResumesPage() {
  const [resumes, setResumes] = useState<Resume[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [label, setLabel] = useState("");
  const [keywords, setKeywords] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    const data = await apiFetch<Resume[]>("/resumes");
    setResumes(data);
  }

  useEffect(() => {
    refresh().catch(() => setError("Please sign in on the Overview page first."));
  }, []);

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!file || !label.trim()) return;
    setError(null);
    setNotice(null);
    const fd = new FormData();
    fd.append("file", file);
    fd.append("label", label);
    fd.append("role_keywords", keywords);
    try {
      await apiFetch<Resume>("/resumes/upload", { method: "POST", body: fd });
      setLabel("");
      setKeywords("");
      setFile(null);
      setNotice("Resume uploaded, validated, parsed & embedded by Agent A. Review suggestions below before merging.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    }
  }

  async function applyParsed(r: Resume) {
    setError(null);
    const res = await apiFetch<{ applied_fields: string[]; skills_added: string[] }>(
      `/resumes/${r.id}/apply-parsed`,
      {
        method: "POST",
        body: JSON.stringify({
          confirm_apply: true,
          apply_graduation_date: Boolean(r.parsed_structured.graduation_date),
          apply_gpa: Boolean(r.parsed_structured.gpa),
          apply_github_url: Boolean(r.parsed_structured.github_url),
          apply_linkedin_url: Boolean(r.parsed_structured.linkedin_url),
          apply_skills: (r.parsed_structured.skills || []).map((s) => s.name),
        }),
      }
    );
    setNotice(`Merged fields: ${res.applied_fields.join(", ") || "none"} | Skills added: ${res.skills_added.join(", ") || "none"}`);
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-white">Resume Library</h1>
        <p className="text-sm text-slate-400">
          Upload multiple role-specific PDF resumes. Agent A parses &amp; flags missing details—nothing updates your verified profile until you confirm.
        </p>
      </div>

      {notice && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-200">{notice}</div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">{error}</div>
      )}

      <form onSubmit={handleUpload} className="card grid gap-4 p-6 md:grid-cols-4">
        <div className="md:col-span-1">
          <label className="mb-1 block text-xs text-slate-400">Label</label>
          <input className="input-dark" placeholder="e.g. AI Research CV" value={label} onChange={(e) => setLabel(e.target.value)} required />
        </div>
        <div className="md:col-span-1">
          <label className="mb-1 block text-xs text-slate-400">Role Keywords</label>
          <input className="input-dark" placeholder="PyTorch, LLM, Research" value={keywords} onChange={(e) => setKeywords(e.target.value)} />
        </div>
        <div className="md:col-span-1">
          <label className="mb-1 block text-xs text-slate-400">PDF File</label>
          <input
            type="file"
            accept="application/pdf,.pdf"
            className="block w-full text-xs text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-800 file:px-3 file:py-2 file:text-xs file:font-medium file:text-slate-200"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
            required
          />
        </div>
        <div className="flex items-end">
          <button type="submit" className="btn-primary w-full">
            <Upload className="h-4 w-4" /> Upload &amp; Analyze
          </button>
        </div>
      </form>

      <div className="space-y-4">
        {resumes.map((r) => (
          <div key={r.id} className="card p-5">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="flex items-start gap-3">
                <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 p-2.5 text-sky-300">
                  <FileText className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="text-base font-semibold text-white">{r.label}</h3>
                  <p className="text-xs text-slate-400">
                    {r.original_filename} • {(r.file_size_bytes / 1024).toFixed(1)} KB • Storage: {r.storage_backend} • Embed: {r.embedding_dim || "—"}d
                  </p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {(r.parsed_structured.skills || []).map((s) => (
                      <span key={s.name} className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-200">{s.name}</span>
                    ))}
                  </div>
                </div>
              </div>
              <div className="flex gap-2">
                <button onClick={() => applyParsed(r)} className="btn-secondary text-xs">
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" /> Confirm &amp; Merge
                </button>
                <button
                  onClick={async () => {
                    await apiFetch(`/resumes/${r.id}`, { method: "DELETE" });
                    await refresh();
                  }}
                  className="btn-secondary text-xs text-rose-300 hover:border-rose-500/40"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            {r.missing_fields.length > 0 && (
              <div className="mt-4 flex flex-wrap items-center gap-2 rounded-lg border border-amber-500/20 bg-amber-500/5 px-3 py-2 text-xs text-amber-200">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                <span>Missing details flagged by Agent A: {r.missing_fields.join(", ")}</span>
              </div>
            )}
          </div>
        ))}
        {resumes.length === 0 && (
          <div className="card p-10 text-center text-sm text-slate-500">
            No resumes uploaded yet. Upload your first PDF above to run Agent A extraction and 768-dim indexing.
          </div>
        )}
      </div>
    </div>
  );
}
