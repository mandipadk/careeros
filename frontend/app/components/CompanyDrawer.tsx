"use client";
import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../lib/api";
import type { Company, Contact, Dossier, Draft, EmailTemplate } from "../lib/types";
import { STATUS_META } from "../lib/types";
import { FitBadge } from "./Shell";
import { toast } from "./Toast";
import {
  IconCopy, IconExternal, IconMail, IconSearch, IconSend, IconSpark, IconSpinner, IconX,
} from "./Icons";

const PIPELINE_STATUSES = ["not_contacted", "drafted", "sent", "replied", "call", "offer", "pass"];

export function CompanyDrawer({
  companyId, onClose, onChange,
}: { companyId: number | null; onClose: () => void; onChange?: () => void }) {
  const [co, setCo] = useState<Company | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [templates, setTemplates] = useState<EmailTemplate[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [dossier, setDossier] = useState<Dossier | null>(null);
  const [lint, setLint] = useState<{ issues: { level: string; msg: string }[]; score: number } | null>(null);
  const [linkedin, setLinkedin] = useState<{ note: string; dm: string } | null>(null);
  const [people, setPeople] = useState<Contact[] | null>(null);
  const [refDraft, setRefDraft] = useState<{ id: number; subject: string; message: string } | null>(null);
  const [emailFeedback, setEmailFeedback] = useState("");

  const load = useCallback(async () => {
    if (companyId == null) return;
    const c = await api.get<Company>(`/companies/${companyId}`);
    setCo(c);
    setEmail(c.contact?.email ?? "");
    const drafts = await api.get<Draft[]>(`/companies/${companyId}/drafts`);
    const d = drafts.find((x) => x.kind === "cold" && x.status !== "discarded") ?? drafts[0] ?? null;
    setDraft(d);
    if (d) runLint(d.subject, d.body);
  }, [companyId]);

  const runLint = async (subject: string, body: string) => {
    if (!body?.trim()) { setLint(null); return; }
    try { setLint(await api.post("/lint", { subject, body })); } catch { /* ignore */ }
  };

  useEffect(() => {
    if (companyId == null) { setCo(null); setDraft(null); setDossier(null); return; }
    load();
    api.get<EmailTemplate[]>("/templates").then(setTemplates).catch(() => {});
    api.get<{ dossier: Dossier | null }>(`/companies/${companyId}/dossier`).then((d) => setDossier(d.dossier)).catch(() => {});
  }, [companyId, load]);

  if (companyId == null) return null;

  const refresh = async () => { await load(); onChange?.(); };

  const findEmail = async () => {
    setBusy("email");
    try {
      const res = await api.post<{ company: Company; result: { status: string; email?: string } }>(`/companies/${companyId}/find-email`);
      setCo(res.company);
      setEmail(res.company.contact?.email ?? "");
      toast(res.result.status === "found" ? `Found ${res.result.email}` : "No email found automatically — try manual lookup", res.result.status === "found" ? "ok" : "err");
      onChange?.();
    } catch (e) { toast((e as Error).message, "err"); }
    setBusy(null);
  };

  const saveEmail = async () => {
    if (!co?.contact) return;
    await api.put(`/contacts/${co.contact.id}`, { email });
    toast("Email saved");
    refresh();
  };

  const generate = async (templateId?: number) => {
    setBusy("draft");
    try {
      const d = await api.post<Draft>(`/companies/${companyId}/draft`, { template_id: templateId, personalization: co?.personalization, feedback: emailFeedback });
      setDraft(d);
      runLint(d.subject, d.body);
      toast("Draft generated");
      onChange?.();
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : "Generation failed";
      toast(msg, "err");
    }
    setBusy(null);
  };

  const saveDraft = async () => {
    if (!draft) return;
    await api.put(`/drafts/${draft.id}`, { subject: draft.subject, body: draft.body });
    runLint(draft.subject, draft.body);
    toast("Draft saved");
  };

  const genLinkedin = async () => {
    setBusy("linkedin");
    try { setLinkedin(await api.post(`/companies/${companyId}/linkedin-draft`)); }
    catch (e) { toast((e as Error).message, "err"); }
    setBusy(null);
  };

  const findPeople = async () => {
    setBusy("people");
    try { const d = await api.post<{ people: Contact[] }>(`/companies/${companyId}/find-people`); setPeople(d.people); toast(`Found ${d.people.length} people`); }
    catch (e) { toast((e as Error).message, "err"); }
    setBusy(null);
  };

  const draftReferral = async (contactId: number) => {
    setBusy(`ref-${contactId}`);
    try { const d = await api.post<{ subject: string; message: string }>(`/contacts/${contactId}/referral-draft`); setRefDraft({ id: contactId, ...d }); }
    catch (e) { toast((e as Error).message, "err"); }
    setBusy(null);
  };

  const send = async () => {
    setBusy("send");
    try {
      if (draft) await api.put(`/drafts/${draft.id}`, { subject: draft.subject, body: draft.body });
      const res = await api.post<{ company: Company }>(`/companies/${companyId}/send`);
      setCo(res.company);
      toast(`Sent to ${res.company.contact?.email}`);
      await refresh();
    } catch (e) {
      toast(e instanceof ApiError ? e.message : "Send failed", "err");
    }
    setBusy(null);
  };

  const setStatus = async (status: string) => {
    const c = await api.patch<Company>(`/companies/${companyId}/status`, { status });
    setCo(c); onChange?.();
  };

  const research = async () => {
    setBusy("research");
    try {
      const d = await api.post<{ dossier: Dossier }>(`/companies/${companyId}/dossier`);
      setDossier(d.dossier);
      toast("Dossier ready");
    } catch (e) { toast((e as Error).message, "err"); }
    setBusy(null);
  };

  const saveField = async (field: "personalization" | "notes", value: string) => {
    await api.put(`/companies/${companyId}`, { [field]: value });
    onChange?.();
  };

  const isProspect = co?.status === "prospect";

  return (
    <div className="fixed inset-0 z-30 flex justify-end">
      <div className="absolute inset-0 bg-black/20" onClick={onClose} />
      <div className="animate-in relative h-full w-full max-w-[560px] overflow-y-auto border-l bg-[var(--color-canvas)] shadow-xl">
        {!co ? (
          <div className="flex items-center gap-2 p-8 text-sm text-[var(--color-muted)]"><IconSpinner /> Loading…</div>
        ) : (
          <div className="p-7">
            <div className="flex items-start justify-between">
              <div className="min-w-0">
                <div className="flex items-center gap-2.5">
                  <h2 className="text-[22px] font-semibold leading-tight truncate">{co.name}</h2>
                  {co.batch && <span className="chip">{co.batch}</span>}
                </div>
                {co.url && (
                  <a href={`https://${co.domain || co.url}`} target="_blank" rel="noreferrer"
                    className="mt-1 inline-flex items-center gap-1 text-[13px] text-[var(--color-muted)] hover:text-[var(--color-accent)]">
                    {co.domain || co.url} <IconExternal width={13} height={13} />
                  </a>
                )}
              </div>
              <button className="btn-ghost btn !p-2" onClick={onClose}><IconX /></button>
            </div>

            <p className="mt-3 text-[14px] leading-relaxed text-[var(--color-ink-soft)]">{co.tagline}</p>

            <div className="mt-3 flex flex-wrap items-center gap-2">
              <FitBadge score={co.fit_score} />
              {co.angle && <span className="chip" style={{ color: "var(--color-accent-ink)", borderColor: "var(--color-accent)", background: "var(--color-accent-soft)" }}>{co.angle}</span>}
            </div>
            {co.fit_reasoning && <p className="mt-2.5 text-[12.5px] leading-relaxed text-[var(--color-muted)] italic">{co.fit_reasoning}</p>}

            {/* Research dossier */}
            <section className="card mt-5 p-4">
              <div className="flex items-center justify-between">
                <div className="label">Research dossier</div>
                <button className="btn !py-1.5 !px-2.5 text-[12px]" onClick={research} disabled={busy === "research"}>
                  {busy === "research" ? <IconSpinner width={14} height={14} /> : <IconSpark width={14} height={14} />} {dossier ? "Refresh" : "Research"}
                </button>
              </div>
              {dossier ? (
                <div className="mt-3 space-y-2.5 text-[12.5px] leading-relaxed">
                  {dossier.summary && <p className="text-[var(--color-ink-soft)]">{dossier.summary}</p>}
                  {dossier.funding && <div><span className="font-medium">Funding:</span> <span className="text-[var(--color-muted)]">{dossier.funding}</span></div>}
                  {dossier.recent_news.length > 0 && (
                    <div><div className="font-medium mb-0.5">Recent</div><ul className="space-y-0.5">{dossier.recent_news.map((n, i) => <li key={i} className="text-[var(--color-muted)] flex gap-1.5"><span>·</span>{n}</li>)}</ul></div>
                  )}
                  {dossier.tech_stack.length > 0 && (
                    <div className="flex flex-wrap gap-1">{dossier.tech_stack.map((t) => <span key={t} className="chip !text-[10px] !py-0.5">{t}</span>)}</div>
                  )}
                  {dossier.people.length > 0 && (
                    <div className="text-[var(--color-muted)]"><span className="font-medium text-[var(--color-ink)]">People:</span> {dossier.people.map((p) => `${p.name} (${p.role})`).join(", ")}</div>
                  )}
                  {dossier.talking_points.length > 0 && (
                    <div><div className="font-medium mb-0.5" style={{ color: "var(--color-accent-ink)" }}>Talking points</div><ul className="space-y-1">{dossier.talking_points.map((t, i) => <li key={i} className="text-[var(--color-ink-soft)] flex gap-1.5"><span style={{ color: "var(--color-accent)" }}>→</span>{t}</li>)}</ul></div>
                  )}
                  {dossier.sources.length > 0 && (
                    <div className="flex flex-wrap gap-2 pt-1">{dossier.sources.slice(0, 5).map((s, i) => <a key={i} href={s.url} target="_blank" rel="noreferrer" className="text-[10.5px] text-[var(--color-faint)] hover:text-[var(--color-accent)] underline">{(s.title || s.url).slice(0, 28)}</a>)}</div>
                  )}
                </div>
              ) : (
                <p className="mt-2 text-[12px] text-[var(--color-muted)]">Pull live web research — funding, tech stack, people, and tailored talking points — to sharpen your outreach and prep.</p>
              )}
            </section>

            {/* Status */}
            {!isProspect && (
              <div className="mt-5">
                <div className="label mb-1.5">Pipeline status</div>
                <div className="flex flex-wrap gap-1.5">
                  {PIPELINE_STATUSES.map((s) => (
                    <button key={s} onClick={() => setStatus(s)}
                      className="rounded-full px-3 py-1.5 text-[12px] font-medium transition-all"
                      style={co.status === s
                        ? { background: STATUS_META[s].color, color: "#fff" }
                        : { background: "var(--color-surface)", color: "var(--color-muted)" }}>
                      {STATUS_META[s].label}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {isProspect && (
              <button className="btn btn-primary mt-5 w-full justify-center"
                onClick={async () => { await api.post(`/prospects/${companyId}/add`); toast(`${co.name} added to pipeline`); refresh(); }}>
                Add to pipeline
              </button>
            )}

            {/* Contact */}
            <section className="card mt-6 p-4">
              <div className="flex items-center justify-between">
                <div className="label">Contact</div>
                <button className="btn !py-1.5 !px-2.5 text-[12px]" onClick={findEmail} disabled={busy === "email"}>
                  {busy === "email" ? <IconSpinner width={14} height={14} /> : <IconSearch width={14} height={14} />} Find email
                </button>
              </div>
              <div className="mt-3 grid grid-cols-2 gap-2.5">
                <input className="input" placeholder="Name" defaultValue={co.contact?.name ?? ""}
                  onBlur={async (e) => { if (co.contact) { await api.put(`/contacts/${co.contact.id}`, { name: e.target.value }); refresh(); } }} />
                <input className="input" placeholder="Title" defaultValue={co.contact?.title ?? ""}
                  onBlur={async (e) => { if (co.contact) { await api.put(`/contacts/${co.contact.id}`, { title: e.target.value }); } }} />
              </div>
              <div className="mt-2.5 flex gap-2">
                <input className="input" placeholder="founder@company.com" value={email} onChange={(e) => setEmail(e.target.value)} onBlur={saveEmail} />
                {co.contact?.email_status === "found" && <span className="chip self-center whitespace-nowrap">via {co.contact.email_source}</span>}
              </div>
              {co.contact && co.contact.email_confidence > 0 && (
                <div className="mt-1.5 text-[11.5px] text-[var(--color-muted)]">{co.contact.email_source_detail} · {Math.round(co.contact.email_confidence * 100)}% confidence</div>
              )}
            </section>

            {/* People & referrals */}
            <section className="card mt-4 p-4">
              <div className="flex items-center justify-between">
                <div className="label">People &amp; referrals</div>
                <button className="btn !py-1.5 !px-2.5 text-[12px]" onClick={findPeople} disabled={busy === "people"}>
                  {busy === "people" ? <IconSpinner width={14} height={14} /> : <IconSearch width={14} height={14} />} Find people
                </button>
              </div>
              {people == null ? (
                <p className="mt-2 text-[12px] text-[var(--color-muted)]">Find employees, founders, and warm paths in — referrals are the highest-converting channel.</p>
              ) : people.length === 0 ? (
                <p className="mt-2 text-[12px] text-[var(--color-muted)]">No people found automatically. Try their team page or LinkedIn.</p>
              ) : (
                <div className="mt-2.5 space-y-2">
                  {people.map((p) => (
                    <div key={p.id} className="rounded-[9px] border p-2.5">
                      <div className="flex items-center gap-2">
                        <div className="min-w-0 flex-1">
                          <div className="text-[13px] font-medium leading-tight">{p.name} {p.relationship && <span className="chip !text-[10px] !py-0 ml-1">{p.relationship}</span>}</div>
                          <div className="text-[11.5px] text-[var(--color-muted)] truncate">{p.title}{p.email ? ` · ${p.email}` : ""}</div>
                        </div>
                        {p.source_url && <a href={p.source_url} target="_blank" rel="noreferrer" className="btn-ghost btn !p-1.5 text-[var(--color-faint)]"><IconExternal width={13} height={13} /></a>}
                        <button className="btn !py-1 !px-2 text-[11.5px]" onClick={() => draftReferral(p.id)} disabled={busy === `ref-${p.id}`}>
                          {busy === `ref-${p.id}` ? <IconSpinner width={12} height={12} /> : <IconSpark width={12} height={12} />} Ask
                        </button>
                      </div>
                      {refDraft?.id === p.id && (
                        <div className="mt-2 rounded-[8px] bg-[var(--color-surface)]/60 p-2.5 animate-in">
                          <div className="flex items-center justify-between"><span className="label">{refDraft.subject}</span><button className="btn-ghost btn !p-1" onClick={() => { navigator.clipboard.writeText(refDraft.message); toast("Copied"); }}><IconCopy width={12} height={12} /></button></div>
                          <p className="mt-1 text-[12px] leading-relaxed text-[var(--color-ink-soft)] whitespace-pre-wrap">{refDraft.message}</p>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Outreach */}
            <section className="card mt-4 p-4">
              <div className="flex items-center justify-between">
                <div className="label">Cold email</div>
                <div className="flex gap-1.5">
                  <select className="input !w-auto !py-1.5 text-[12px]" defaultValue=""
                    onChange={(e) => e.target.value && generate(Number(e.target.value))}>
                    <option value="">Template…</option>
                    {templates.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
                  </select>
                  <button className="btn !py-1.5 !px-2.5 text-[12px]" onClick={() => generate()} disabled={busy === "draft"}>
                    {busy === "draft" ? <IconSpinner width={14} height={14} /> : <IconSpark width={14} height={14} />} {draft ? "Regenerate" : "Generate"}
                  </button>
                </div>
              </div>
              <input className="input mt-2 !text-[12px]" placeholder="Feedback to steer a regenerate, e.g. 'shorter, lead with the OAuth work, warmer tone'"
                value={emailFeedback} onChange={(e) => setEmailFeedback(e.target.value)} onKeyDown={(e) => e.key === "Enter" && generate()} />

              {draft ? (
                <div className="mt-3 space-y-2.5">
                  <input className="input font-medium" value={draft.subject} onChange={(e) => setDraft({ ...draft, subject: e.target.value })} onBlur={saveDraft} />
                  <textarea className="input min-h-[220px] leading-relaxed font-[450]" value={draft.body}
                    onChange={(e) => setDraft({ ...draft, body: e.target.value })} onBlur={saveDraft} />
                  {lint && lint.issues.length > 0 && (
                    <div className="rounded-[9px] border px-3 py-2 space-y-1" style={{ borderColor: "var(--color-border)" }}>
                      <div className="flex items-center gap-2 text-[11px]">
                        <span className="font-semibold uppercase tracking-wide" style={{ color: lint.score >= 80 ? "var(--color-st-offer)" : lint.score >= 60 ? "var(--color-st-sent)" : "var(--color-st-pass)" }}>Deliverability {lint.score}</span>
                      </div>
                      {lint.issues.map((iss, i) => (
                        <div key={i} className="text-[11.5px] flex gap-1.5" style={{ color: iss.level === "error" ? "var(--color-st-pass)" : iss.level === "warn" ? "var(--color-st-sent)" : "var(--color-muted)" }}>
                          <span>{iss.level === "error" ? "✗" : iss.level === "warn" ? "!" : "·"}</span>{iss.msg}
                        </div>
                      ))}
                    </div>
                  )}
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] text-[var(--color-faint)]">{draft.body.trim().split(/\s+/).length} words · {draft.model}</span>
                    <div className="flex gap-1.5">
                      <button className="btn !py-1.5 !px-2.5 text-[12px]" onClick={genLinkedin} disabled={busy === "linkedin"}>
                        {busy === "linkedin" ? <IconSpinner width={14} height={14} /> : null} LinkedIn note
                      </button>
                      <button className="btn btn-primary" onClick={send} disabled={busy === "send"}>
                        {busy === "send" ? <IconSpinner width={15} height={15} /> : <IconSend width={15} height={15} />} Send via Gmail
                      </button>
                    </div>
                  </div>
                  {linkedin && (
                    <div className="rounded-[9px] bg-[var(--color-surface)]/60 p-3 space-y-2 animate-in">
                      <div>
                        <div className="flex items-center justify-between"><span className="label">Connection note</span><button className="btn-ghost btn !p-1" onClick={() => { navigator.clipboard.writeText(linkedin.note); toast("Copied"); }}><IconCopy width={12} height={12} /></button></div>
                        <p className="text-[12.5px] text-[var(--color-ink-soft)]">{linkedin.note}</p>
                      </div>
                      <div>
                        <div className="flex items-center justify-between"><span className="label">Follow-up DM</span><button className="btn-ghost btn !p-1" onClick={() => { navigator.clipboard.writeText(linkedin.dm); toast("Copied"); }}><IconCopy width={12} height={12} /></button></div>
                        <p className="text-[12.5px] text-[var(--color-ink-soft)]">{linkedin.dm}</p>
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <div className="mt-3 rounded-[10px] border border-dashed px-4 py-6 text-center text-[13px] text-[var(--color-muted)]">
                  <IconMail className="mx-auto mb-1.5 text-[var(--color-faint)]" /> No draft yet — generate one tailored to {co.name}.
                </div>
              )}
            </section>

            {/* Personalization + notes */}
            <section className="mt-4 space-y-3">
              <div>
                <div className="label mb-1">Personalization</div>
                <textarea className="input min-h-[60px]" placeholder="e.g. just launched v2, saw their HN post…"
                  defaultValue={co.personalization} onBlur={(e) => saveField("personalization", e.target.value)} />
              </div>
              <div>
                <div className="label mb-1">Notes</div>
                <textarea className="input min-h-[60px]" defaultValue={co.notes} onBlur={(e) => saveField("notes", e.target.value)} />
              </div>
              {co.job_url && (
                <a href={co.job_url} target="_blank" rel="noreferrer" className="btn w-full justify-center">
                  <IconExternal width={15} height={15} /> View job posting
                </a>
              )}
            </section>
          </div>
        )}
      </div>
    </div>
  );
}
