"use client";

import { useEffect, useState } from "react";
import { Mail, Save, Search, ShieldCheck, Sparkles, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { Company, EmailDraft, RecruiterContact } from "@/lib/types";

const EMAIL_TYPES = [
  "internship",
  "research_internship",
  "ai_ml",
  "quant",
  "recruiter",
  "hiring_manager",
  "follow_up",
];

export default function EmailsPage() {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [contacts, setContacts] = useState<RecruiterContact[]>([]);
  const [drafts, setDrafts] = useState<EmailDraft[]>([]);
  const [selectedCompanyId, setSelectedCompanyId] = useState("");
  const [emailType, setEmailType] = useState("research_internship");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    const [comps, cons, drs] = await Promise.all([
      apiFetch<Company[]>("/companies"),
      apiFetch<RecruiterContact[]>("/contacts"),
      apiFetch<EmailDraft[]>("/emails/drafts"),
    ]);
    setCompanies(comps);
    setContacts(cons);
    setDrafts(drs);
    if (!selectedCompanyId && comps.length > 0) setSelectedCompanyId(comps[0].id);
  }

  useEffect(() => {
    refresh().catch(() => setError("Please sign in on the Overview page first."));
  }, []);

  async function researchCompany() {
    if (!selectedCompanyId) return;
    setError(null);
    setNotice(null);
    try {
      const rep = await apiFetch<{ contacts_added: number; contacts_updated: number }>(
        `/companies/${selectedCompanyId}/research`,
        { method: "POST" }
      );
      setNotice(`Agent D researched company: ${rep.contacts_added} new, ${rep.contacts_updated} updated contacts.`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Research failed.");
    }
  }

  async function generateDraft(contact: RecruiterContact) {
    setError(null);
    setNotice(null);
    try {
      await apiFetch<EmailDraft>("/emails/drafts/generate", {
        method: "POST",
        body: JSON.stringify({
          company_id: contact.company_id,
          recipient_contact_id: contact.id,
          email_type: emailType,
        }),
      });
      setNotice(`Agent E generated a local draft for ${contact.email}. Sending requires Phase 6 Approval Center.`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Draft generation blocked.");
    }
  }

  async function saveDraftEdit(d: EmailDraft) {
    await apiFetch(`/emails/drafts/${d.id}`, {
      method: "PATCH",
      body: JSON.stringify({ subject: d.subject, body_text: d.body_text }),
    });
    setNotice(`Saved draft v${d.version + 1}. Any prior pending approval is automatically invalidated.`);
    await refresh();
  }

  async function saveToGmail(d: EmailDraft) {
    setError(null);
    try {
      const updated = await apiFetch<EmailDraft>(`/emails/drafts/${d.id}/save-to-gmail`, {
        method: "POST",
      });
      setNotice(`Saved to Gmail Drafts (${updated.status}).`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gmail draft creation failed.");
    }
  }

  async function requestApproval(d: EmailDraft) {
    setError(null);
    try {
      await apiFetch(`/emails/drafts/${d.id}/request-approval`, { method: "POST" });
      setNotice("Sent to Approval Center with locked SHA-256 snapshot hash. Review & approve there.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to request approval.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Cold Emails &amp; Verified Contacts</h1>
          <p className="text-sm text-slate-400">
            Agent D verifies published contacts with source evidence. Agent E prepares factual drafts only—never sends automatically.
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
          <ShieldCheck className="h-3.5 w-3.5" /> Draft-Only Mode (No Auto-Send)
        </span>
      </div>

      {notice && <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-4 py-2 text-xs text-sky-200">{notice}</div>}
      {error && <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-200">{error}</div>}

      <div className="card flex flex-wrap items-end gap-3 p-5">
        <div className="min-w-[220px] flex-1">
          <label className="mb-1 block text-xs text-slate-400">Target Company</label>
          <select className="input-dark" value={selectedCompanyId} onChange={(e) => setSelectedCompanyId(e.target.value)}>
            {companies.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
        </div>
        <div className="w-52">
          <label className="mb-1 block text-xs text-slate-400">Outreach Type</label>
          <select className="input-dark" value={emailType} onChange={(e) => setEmailType(e.target.value)}>
            {EMAIL_TYPES.map((t) => (
              <option key={t} value={t}>{t.replaceAll("_", " ")}</option>
            ))}
          </select>
        </div>
        <button onClick={researchCompany} className="btn-primary text-xs">
          <Search className="h-3.5 w-3.5" /> Research Contacts (Agent D)
        </button>
      </div>

      <div className="card p-5 space-y-3">
        <h2 className="text-sm font-semibold text-white">Discovered Contacts ({contacts.length})</h2>
        {contacts.map((c) => (
          <div key={c.id} className="flex flex-wrap items-start justify-between gap-4 rounded-lg border border-slate-800 bg-slate-900/50 p-4">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-medium text-white">{c.email}</span>
                <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                  c.verification_status === "verified"
                    ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                    : c.verification_status === "probable"
                    ? "bg-amber-500/15 text-amber-300 border border-amber-500/30"
                    : "bg-rose-500/15 text-rose-300 border border-rose-500/30"
                }`}>
                  {c.verification_status}
                </span>
                <span className="text-[11px] text-slate-500">{Math.round(c.confidence * 100)}% conf.</span>
              </div>
              <p className="text-xs text-slate-400">{c.full_name} • {c.title}</p>
              <p className="text-[11px] text-slate-500">Evidence: &ldquo;{c.source_evidence}&rdquo;</p>
            </div>
            <button
              onClick={() => generateDraft(c)}
              disabled={c.verification_status === "unverified" || c.do_not_contact}
              className="btn-secondary text-xs"
            >
              <Sparkles className="h-3.5 w-3.5 text-sky-400" /> Generate Draft
            </button>
          </div>
        ))}
        {contacts.length === 0 && (
          <p className="text-xs text-slate-500">No contacts researched yet. Run Discovery on Opportunities, then click Research Contacts above.</p>
        )}
      </div>

      <div className="space-y-4">
        <h2 className="text-sm font-semibold text-white">Local Email Drafts ({drafts.length})</h2>
        {drafts.map((d) => (
          <div key={d.id} className="card space-y-3 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Mail className="h-4 w-4 text-sky-400" />
                <span>To: <strong className="text-slate-100">{d.to_email}</strong></span>
                <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] uppercase">{d.status} • v{d.version}</span>
              </div>
              <div className="flex flex-wrap gap-2">
                {d.status !== "sent" && (
                  <button onClick={() => requestApproval(d)} className="btn-primary text-xs">
                    <ShieldCheck className="h-3.5 w-3.5" /> Request Send Approval
                  </button>
                )}
                <button onClick={() => saveToGmail(d)} className="btn-secondary text-xs">
                  Save to Gmail Drafts
                </button>
                <button onClick={() => saveDraftEdit(d)} className="btn-secondary text-xs">
                  <Save className="h-3.5 w-3.5" /> Save Edit
                </button>
                <button
                  onClick={async () => {
                    await apiFetch(`/emails/drafts/${d.id}`, { method: "DELETE" });
                    await refresh();
                  }}
                  className="btn-secondary text-xs text-rose-300"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
            <input
              className="input-dark font-medium"
              value={d.subject}
              onChange={(e) => setDrafts(drafts.map((x) => (x.id === d.id ? { ...x, subject: e.target.value } : x)))}
            />
            <textarea
              className="input-dark min-h-[160px] font-mono text-xs leading-relaxed"
              value={d.body_text}
              onChange={(e) => setDrafts(drafts.map((x) => (x.id === d.id ? { ...x, body_text: e.target.value } : x)))}
            />
            {d.uncertainty_notes && (
              <div className="text-xs text-amber-300 italic">Uncertainty: {d.uncertainty_notes}</div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
