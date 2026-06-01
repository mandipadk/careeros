"use client";
import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../lib/api";
import type { ApplicationPacket, Idea, Opportunity } from "../lib/types";
import { APPLY_STATUS_META } from "../lib/types";
import { toast } from "./Toast";
import {
  IconApply, IconCheck, IconCopy, IconExternal, IconIdeas, IconSpark, IconSpinner, IconX,
} from "./Icons";

const STATUSES = ["new", "matched", "packet_ready", "applied", "screen", "onsite", "offer", "closed"];

export function OpportunityDrawer({
  id, onClose, onChange,
}: { id: number | null; onClose: () => void; onChange?: () => void }) {
  const [op, setOp] = useState<Opportunity | null>(null);
  const [packet, setPacket] = useState<ApplicationPacket | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [ideas, setIdeas] = useState<Idea[] | null>(null);
  const [ideaFeedback, setIdeaFeedback] = useState("");
  const [packetFeedback, setPacketFeedback] = useState("");
  const [refineId, setRefineId] = useState<number | null>(null);
  const [refineText, setRefineText] = useState("");

  const load = useCallback(async () => {
    if (id == null) return;
    const d = await api.get<{ opportunity: Opportunity; packet: ApplicationPacket | null }>(`/opportunities/${id}`);
    setOp(d.opportunity);
    setPacket(d.packet);
  }, [id]);

  useEffect(() => { if (id != null) load(); else { setOp(null); setPacket(null); } }, [id, load]);

  if (id == null) return null;

  const runMatch = async () => {
    setBusy("match");
    try { const o = await api.post<Opportunity>(`/opportunities/${id}/match`); setOp(o); onChange?.(); }
    catch (e) { toast((e as Error).message, "err"); }
    setBusy(null);
  };

  const prepare = async () => {
    setBusy("prepare");
    try {
      const d = await api.post<{ opportunity: Opportunity; packet: ApplicationPacket }>(`/opportunities/${id}/prepare`, { feedback: packetFeedback });
      setOp(d.opportunity); setPacket(d.packet);
      toast("Application packet ready");
      onChange?.();
    } catch (e) { toast(e instanceof ApiError ? e.message : "Prepare failed", "err"); }
    setBusy(null);
  };

  const setStatus = async (status: string) => {
    const o = await api.patch<Opportunity>(`/opportunities/${id}/status`, { status });
    setOp(o); onChange?.();
  };

  const suggestIdeas = async () => {
    setBusy("ideas");
    try {
      const { ideas: fresh } = await api.post<{ ideas: Idea[] }>("/ideas/suggest", { opportunity_id: id, feedback: ideaFeedback });
      setIdeas(fresh);
      if (fresh.length === 0) toast("No ideas generated (is the AI provider connected?)", "err");
    } catch (e) { toast((e as Error).message, "err"); }
    setBusy(null);
  };

  const addIdeaToApp = async (idea: Idea) => {
    setBusy(`addidea-${idea.id}`);
    try {
      await api.post(`/ideas/${idea.id}/save-as-project`);
      setIdeas((prev) => prev?.map((i) => (i.id === idea.id ? { ...i, is_added: true } : i)) ?? null);
      toast(`Added "${idea.name}". Regenerate the packet to fold it into this résumé.`);
    } catch (e) { toast((e as Error).message, "err"); }
    setBusy(null);
  };

  const refineIdea = async (idea: Idea) => {
    if (!refineText.trim()) return;
    setBusy(`refine-${idea.id}`);
    try {
      const updated = await api.post<Idea>(`/ideas/${idea.id}/refine`, { feedback: refineText });
      setIdeas((prev) => prev?.map((i) => (i.id === idea.id ? updated : i)) ?? null);
      setRefineId(null); setRefineText("");
      toast("Updated this idea");
    } catch (e) { toast((e as Error).message, "err"); }
    setBusy(null);
  };

  const apply = async () => {
    if (op?.url) window.open(op.url, "_blank", "noreferrer");
    const o = await api.post<Opportunity>(`/opportunities/${id}/apply`);
    setOp(o); onChange?.();
    toast("Marked as applied — opening the apply page");
  };

  const savePacket = async (patch: Partial<ApplicationPacket>) => {
    if (!packet) return;
    const merged = { ...packet, ...patch };
    setPacket(merged);
    await api.put(`/opportunities/${id}/packet`, patch);
  };

  const report = op?.match_report ?? {};

  return (
    <div className="fixed inset-0 z-30 flex justify-end">
      <div className="absolute inset-0 bg-black/20" onClick={onClose} />
      <div className="animate-in relative h-full w-full max-w-[600px] overflow-y-auto border-l bg-[var(--color-canvas)] shadow-xl">
        {!op ? (
          <div className="flex items-center gap-2 p-8 text-sm text-[var(--color-muted)]"><IconSpinner /> Loading…</div>
        ) : (
          <div className="p-7">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <h2 className="text-[20px] font-semibold leading-tight">{op.title || "Role"}</h2>
                  {op.match_score != null && <MatchBadge score={op.match_score} />}
                </div>
                <div className="mt-1 text-[13px] text-[var(--color-muted)]">
                  {(op.company?.name) || ""}{op.location ? ` · ${op.location}` : ""}{op.ats_kind ? ` · ${op.ats_kind}` : ""}
                </div>
              </div>
              <button className="btn-ghost btn !p-2" onClick={onClose}><IconX /></button>
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
              {op.url && (
                <a href={op.url} target="_blank" rel="noreferrer" className="btn !py-1.5"><IconExternal width={14} height={14} /> View posting</a>
              )}
              <button className="btn !py-1.5" onClick={runMatch} disabled={busy === "match"}>
                {busy === "match" ? <IconSpinner width={14} height={14} /> : <IconCheck width={14} height={14} />} {op.match_score == null ? "Score match" : "Re-score"}
              </button>
              <button className="btn btn-primary !py-1.5" onClick={prepare} disabled={busy === "prepare"}>
                {busy === "prepare" ? <IconSpinner width={14} height={14} /> : <IconSpark width={14} height={14} />} {packet ? "Regenerate packet" : "Prepare application"}
              </button>
            </div>
            <input className="input mt-2 !text-[12px]" placeholder="Feedback to steer the packet, e.g. 'emphasize my OAuth and infra work, keep it concise'"
              value={packetFeedback} onChange={(e) => setPacketFeedback(e.target.value)} onKeyDown={(e) => e.key === "Enter" && prepare()} />

            {/* Status */}
            <div className="mt-5">
              <div className="label mb-1.5">Status</div>
              <div className="flex flex-wrap gap-1.5">
                {STATUSES.map((s) => (
                  <button key={s} onClick={() => setStatus(s)}
                    className="rounded-full px-2.5 py-1 text-[11.5px] font-medium transition-all"
                    style={op.status === s ? { background: APPLY_STATUS_META[s]?.color, color: "#fff" } : { background: "var(--color-surface)", color: "var(--color-muted)" }}>
                    {APPLY_STATUS_META[s]?.label ?? s}
                  </button>
                ))}
              </div>
            </div>

            {/* Match report */}
            {op.match_score != null && (
              <section className="card mt-5 p-4">
                <div className="label mb-2">Match report</div>
                {report.summary && <p className="text-[13px] leading-relaxed text-[var(--color-ink-soft)] mb-3">{report.summary}</p>}
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wide mb-1.5" style={{ color: "var(--color-st-offer)" }}>Strengths</div>
                    <ul className="space-y-1">{(report.matched ?? []).map((m, i) => <li key={i} className="text-[12px] leading-snug text-[var(--color-ink-soft)] flex gap-1.5"><span style={{ color: "var(--color-st-offer)" }}>✓</span>{m}</li>)}</ul>
                  </div>
                  <div>
                    <div className="text-[11px] font-semibold uppercase tracking-wide mb-1.5" style={{ color: "var(--color-st-sent)" }}>Gaps to address</div>
                    <ul className="space-y-1">{(report.missing ?? []).map((m, i) => <li key={i} className="text-[12px] leading-snug text-[var(--color-muted)] flex gap-1.5"><span style={{ color: "var(--color-st-sent)" }}>!</span>{m}</li>)}</ul>
                  </div>
                </div>
              </section>
            )}

            {/* Standout project ideas */}
            <section className="card mt-5 p-4">
              <div className="flex items-center justify-between">
                <div className="label">Stand out: project ideas for this role</div>
                <button className="btn !py-1.5 !px-2.5 text-[12px]" onClick={suggestIdeas} disabled={busy === "ideas"}>
                  {busy === "ideas" ? <IconSpinner width={14} height={14} /> : <IconIdeas width={14} height={14} />} {ideas ? "Regenerate" : "Suggest"}
                </button>
              </div>
              {ideas == null ? (
                <p className="mt-2 text-[12px] text-[var(--color-muted)]">Get ambitious build-in-a-weekend projects that would make you the standout applicant here. Save one and it folds into this application&apos;s résumé.</p>
              ) : ideas.length === 0 ? (
                <p className="mt-2 text-[12px] text-[var(--color-muted)]">No ideas generated.</p>
              ) : (
                <div className="mt-3 space-y-2.5">
                  {ideas.map((idea) => (
                    <div key={idea.id} className="rounded-[10px] border p-3">
                      <div className="flex items-start justify-between gap-2">
                        <div className="text-[13px] font-medium">{idea.name} <span className="text-[11px] font-normal text-[var(--color-muted)]">· {idea.time_estimate}</span></div>
                        <div className="flex gap-1 shrink-0">
                          <button className="btn !py-1 !px-2 text-[11.5px]" onClick={() => { setRefineId(refineId === idea.id ? null : idea.id); setRefineText(""); }}><IconSpark width={12} height={12} /> Refine</button>
                          <button className={`btn !py-1 !px-2 text-[11.5px] ${idea.is_added ? "btn-primary" : ""}`} onClick={() => addIdeaToApp(idea)} disabled={idea.is_added || busy === `addidea-${idea.id}`}>
                            {busy === `addidea-${idea.id}` ? <IconSpinner width={12} height={12} /> : idea.is_added ? <IconCheck width={12} height={12} /> : null}{idea.is_added ? "Added" : "Add"}
                          </button>
                        </div>
                      </div>
                      <p className="mt-1 text-[12px] leading-relaxed text-[var(--color-ink-soft)]">{idea.description}</p>
                      {idea.resume_bullet && (
                        <div className="mt-1.5 flex items-start gap-1.5">
                          <p className="flex-1 text-[11.5px] leading-relaxed text-[var(--color-muted)] italic">{idea.resume_bullet.replace(/\*\*/g, "")}</p>
                          <button className="btn-ghost btn !p-1 text-[var(--color-faint)]" onClick={() => { navigator.clipboard.writeText(idea.resume_bullet.replace(/\*\*/g, "")); toast("Copied"); }}><IconCopy width={12} height={12} /></button>
                        </div>
                      )}
                      {refineId === idea.id && (
                        <div className="mt-2 animate-in">
                          <textarea className="input !text-[12px] min-h-[46px]" autoFocus
                            placeholder="What should change about this one? e.g. 'use Rust', 'smaller scope', 'tie it to their inference work'"
                            value={refineText} onChange={(e) => setRefineText(e.target.value)}
                            onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) refineIdea(idea); }} />
                          <button className="btn btn-primary !py-1.5 mt-1.5 w-full justify-center" onClick={() => refineIdea(idea)} disabled={busy === `refine-${idea.id}`}>
                            {busy === `refine-${idea.id}` ? <IconSpinner width={13} height={13} /> : <IconSpark width={13} height={13} />} Apply changes
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                  <div className="pt-1 border-t">
                    <input className="input !text-[12px] mt-2" placeholder="Or generate a whole fresh set: 'deeper systems work, less ML'"
                      value={ideaFeedback} onChange={(e) => setIdeaFeedback(e.target.value)} onKeyDown={(e) => e.key === "Enter" && suggestIdeas()} />
                  </div>
                </div>
              )}
            </section>

            {/* Packet */}
            {packet ? (
              <section className="mt-5 space-y-4">
                <PacketBlock title="Tailored résumé" value={packet.resume_variant} mono
                  pdfHref={`/api/opportunities/${id}/resume.pdf`}
                  hint="Plain-text preview. The PDF download is the formatted, role-tailored version; Regenerate packet to refresh it."
                  onChange={(v) => savePacket({ resume_variant: v })} />
                <PacketBlock title="Cover letter" value={packet.cover_letter}
                  onChange={(v) => savePacket({ cover_letter: v })} />
                {packet.answers.length > 0 && (
                  <div>
                    <div className="label mb-2">Application answers</div>
                    <div className="space-y-2.5">
                      {packet.answers.map((qa, i) => (
                        <div key={i} className="card p-3">
                          <div className="flex items-start justify-between gap-2">
                            <div className="text-[12.5px] font-medium text-[var(--color-accent-ink)]">{qa.question}</div>
                            <button className="btn-ghost btn !p-1" onClick={() => { navigator.clipboard.writeText(qa.answer); toast("Copied"); }}><IconCopy width={13} height={13} /></button>
                          </div>
                          <textarea className="input mt-1.5 min-h-[60px] !text-[12.5px]" value={qa.answer}
                            onChange={(e) => { const a = [...packet.answers]; a[i] = { ...qa, answer: e.target.value }; setPacket({ ...packet, answers: a }); }}
                            onBlur={() => savePacket({ answers: packet.answers })} />
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                <button className="btn btn-primary w-full justify-center" onClick={apply}>
                  <IconApply width={15} height={15} /> Open apply page & mark applied
                </button>
              </section>
            ) : (
              <div className="mt-5 rounded-[10px] border border-dashed px-4 py-7 text-center text-[13px] text-[var(--color-muted)]">
                Click <strong>Prepare application</strong> to generate a tailored résumé, cover letter, and answers to this role&apos;s actual questions.
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function MatchBadge({ score }: { score: number }) {
  const color = score >= 75 ? "var(--color-st-offer)" : score >= 50 ? "var(--color-st-sent)" : "var(--color-faint)";
  return <span className="chip" style={{ color, borderColor: color }}><span className="font-semibold">{score}</span> match</span>;
}

function PacketBlock({ title, value, mono, pdfHref, hint, onChange }: { title: string; value: string; mono?: boolean; pdfHref?: string; hint?: string; onChange: (v: string) => void }) {
  const [local, setLocal] = useState(value);
  useEffect(() => setLocal(value), [value]);
  return (
    <div>
      <div className="flex items-center justify-between mb-1">
        <div className="label">{title}</div>
        <div className="flex items-center gap-1">
          {pdfHref && <a href={pdfHref} target="_blank" rel="noreferrer" className="btn-ghost btn !p-1 !px-1.5 text-[11px] text-[var(--color-muted)]">PDF</a>}
          <button className="btn-ghost btn !p-1 text-[var(--color-muted)]" onClick={() => { navigator.clipboard.writeText(local); toast("Copied"); }}><IconCopy width={13} height={13} /></button>
        </div>
      </div>
      {hint && <div className="text-[11px] text-[var(--color-faint)] mb-1">{hint}</div>}
      <textarea className={`input min-h-[150px] ${mono ? "font-mono !text-[11.5px]" : "!text-[12.5px] leading-relaxed"}`}
        value={local} onChange={(e) => setLocal(e.target.value)} onBlur={() => onChange(local)} />
    </div>
  );
}
