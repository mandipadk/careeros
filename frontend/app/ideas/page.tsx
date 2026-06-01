"use client";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { Company, Idea } from "../lib/types";
import { PageHeader, Loading } from "../components/Shell";
import { toast } from "../components/Toast";
import { IconCheck, IconCopy, IconSpark, IconSpinner, IconX } from "../components/Icons";

const PRIO: Record<string, string> = { high: "var(--color-st-sent)", medium: "var(--color-st-drafted)", low: "var(--color-faint)" };

export default function IdeasPage() {
  const [ideas, setIdeas] = useState<Idea[] | null>(null);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [target, setTarget] = useState<string>("");
  const [feedback, setFeedback] = useState("");
  const [busy, setBusy] = useState(false);
  const [refineId, setRefineId] = useState<number | null>(null);
  const [refineText, setRefineText] = useState("");
  const [refining, setRefining] = useState(false);

  const load = async () => setIdeas(await api.get<Idea[]>("/ideas"));
  useEffect(() => {
    load();
    api.get<{ columns: Record<string, Company[]> }>("/pipeline")
      .then((d) => setCompanies(Object.values(d.columns).flat()))
      .catch(() => {});
  }, []);
  if (!ideas) return <Loading />;

  const suggested = ideas.filter((i) => i.source === "suggested");
  const curated = ideas.filter((i) => i.source !== "suggested");

  const suggest = async () => {
    if (!target) { toast("Pick a company to tailor ideas to", "err"); return; }
    setBusy(true);
    try {
      const { ideas: fresh } = await api.post<{ ideas: Idea[] }>("/ideas/suggest", { company_id: Number(target), feedback });
      if (fresh.length === 0) toast("No ideas generated (is the AI provider connected?)", "err");
      else toast(`${fresh.length} ideas tailored to ${companies.find((c) => c.id === Number(target))?.name ?? "the role"}`);
      await load();
    } catch (e) { toast((e as Error).message, "err"); }
    setBusy(false);
  };

  const toggle = async (idea: Idea) => {
    const updated = await api.put<Idea>(`/ideas/${idea.id}`, { is_added: !idea.is_added });
    setIdeas((prev) => prev?.map((i) => (i.id === idea.id ? updated : i)) ?? null);
    toast(updated.is_added ? "Marked as building" : "Unmarked");
  };
  const saveAsProject = async (idea: Idea) => {
    await api.post(`/ideas/${idea.id}/save-as-project`);
    toast(`Added "${idea.name}" to your projects`);
    load();
  };
  const refine = async (idea: Idea) => {
    if (!refineText.trim()) return;
    setRefining(true);
    try {
      const updated = await api.post<Idea>(`/ideas/${idea.id}/refine`, { feedback: refineText });
      setIdeas((prev) => prev?.map((i) => (i.id === idea.id ? updated : i)) ?? null);
      setRefineId(null); setRefineText("");
      toast("Updated this idea");
    } catch (e) { toast((e as Error).message, "err"); }
    setRefining(false);
  };
  const dismiss = async (idea: Idea) => {
    await api.del(`/ideas/${idea.id}`);
    setIdeas((prev) => prev?.filter((i) => i.id !== idea.id) ?? null);
  };

  return (
    <div>
      <PageHeader title="Ideas Lab" kicker="Portfolio projects worth building" />
      <div className="px-8 py-7 max-w-4xl">
        {/* Tailor-to-a-role generator */}
        <div className="card p-4 mb-6">
          <div className="text-[13.5px] font-medium">Suggest projects for a specific role</div>
          <div className="text-[12px] text-[var(--color-muted)] mt-0.5 mb-3">
            Get ambitious, build-in-a-weekend project ideas tailored to a company, each with a ready résumé bullet. Tweak any one with <span className="font-medium text-[var(--color-ink-soft)]">Refine</span> on its card, or generate a fresh set below. Save one as a project and it folds into that company&apos;s application.
          </div>
          <div className="flex gap-2">
            <select className="input" value={target} onChange={(e) => setTarget(e.target.value)}>
              <option value="">Choose a company…</option>
              {companies.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            <button className="btn btn-primary shrink-0" onClick={suggest} disabled={busy}>
              {busy ? <IconSpinner width={15} height={15} /> : <IconSpark width={15} height={15} />} {suggested.length ? "Regenerate" : "Suggest projects"}
            </button>
          </div>
          <input className="input mt-2 !text-[12.5px]" placeholder="Optional steer for a fresh set, e.g. 'more backend/systems, less ML; go deeper'"
            value={feedback} onChange={(e) => setFeedback(e.target.value)} onKeyDown={(e) => e.key === "Enter" && suggest()} />
        </div>

        {suggested.length > 0 && (
          <section className="mb-8">
            <h2 className="text-[13px] font-semibold uppercase tracking-wide text-[var(--color-accent-ink)] mb-3">Tailored suggestions</h2>
            <div className="grid gap-3 md:grid-cols-2">
              {suggested.map((idea) => (
                <article key={idea.id} className="card p-4 flex flex-col border-[var(--color-accent)]/30" style={{ borderColor: "color-mix(in srgb, var(--color-accent) 28%, var(--color-border))" }}>
                  <div className="flex items-start gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="text-[15px] font-medium leading-tight">{idea.name}</div>
                      <div className="text-[11.5px] text-[var(--color-muted)] mt-0.5">{idea.time_estimate}{idea.for_company ? ` · for ${idea.for_company}` : ""}</div>
                    </div>
                    <button className="btn-ghost btn !p-1 text-[var(--color-faint)]" onClick={() => dismiss(idea)}><IconX width={13} height={13} /></button>
                  </div>
                  <p className="mt-2.5 text-[12.5px] leading-relaxed text-[var(--color-ink-soft)]">{idea.description}</p>
                  {idea.why && <div className="mt-2 rounded-[9px] bg-[var(--color-surface)]/60 p-2.5 text-[11.5px] leading-relaxed text-[var(--color-muted)]"><span className="font-semibold text-[var(--color-ink-soft)]">Why you: </span>{idea.why}</div>}
                  {idea.resume_bullet && (
                    <div className="mt-2 rounded-[9px] border border-dashed p-2.5">
                      <div className="flex items-center justify-between"><span className="label">Résumé bullet</span><button className="btn-ghost btn !p-1" onClick={() => { navigator.clipboard.writeText(idea.resume_bullet.replace(/\*\*/g, "")); toast("Copied"); }}><IconCopy width={12} height={12} /></button></div>
                      <p className="text-[12px] leading-relaxed text-[var(--color-ink-soft)] mt-0.5">{idea.resume_bullet.replace(/\*\*/g, "")}</p>
                    </div>
                  )}
                  <div className="mt-2.5 flex flex-wrap gap-1">
                    {idea.stack.map((s) => <span key={s} className="chip !text-[10px] !py-0.5">{s}</span>)}
                  </div>
                  {refineId === idea.id ? (
                    <div className="mt-3 animate-in">
                      <textarea className="input !text-[12px] min-h-[52px]" autoFocus
                        placeholder="What should change? e.g. 'swap the stack to Go', 'smaller scope, 2 days', 'tie the why to their gateway product'"
                        value={refineText} onChange={(e) => setRefineText(e.target.value)}
                        onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) refine(idea); }} />
                      <div className="mt-1.5 flex gap-1.5">
                        <button className="btn btn-primary !py-1.5 flex-1 justify-center" onClick={() => refine(idea)} disabled={refining}>
                          {refining ? <IconSpinner width={14} height={14} /> : <IconSpark width={14} height={14} />} Apply changes
                        </button>
                        <button className="btn !py-1.5" onClick={() => { setRefineId(null); setRefineText(""); }}>Cancel</button>
                      </div>
                    </div>
                  ) : (
                    <div className="mt-3 flex gap-1.5">
                      <button className="btn !py-1.5 flex-1 justify-center" onClick={() => { setRefineId(idea.id); setRefineText(""); }}>
                        <IconSpark width={14} height={14} /> Refine
                      </button>
                      <button className={`btn !py-1.5 flex-1 justify-center ${idea.is_added ? "btn-primary" : ""}`} onClick={() => saveAsProject(idea)} disabled={idea.is_added}>
                        {idea.is_added ? <><IconCheck width={14} height={14} /> Added</> : "Save as project"}
                      </button>
                    </div>
                  )}
                </article>
              ))}
            </div>
          </section>
        )}

        <h2 className="text-[13px] font-semibold uppercase tracking-wide text-[var(--color-muted)] mb-3">Curated ideas</h2>
        <div className="grid gap-3 md:grid-cols-2">
          {curated.map((idea) => (
            <article key={idea.id} className="card p-4 flex flex-col">
              <div className="flex items-start gap-2">
                <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full" style={{ background: PRIO[idea.priority] ?? PRIO.low }} />
                <div className="min-w-0 flex-1">
                  <div className="text-[15px] font-medium leading-tight">{idea.name}</div>
                  <div className="text-[11.5px] text-[var(--color-muted)] mt-0.5">{idea.time_estimate}</div>
                </div>
              </div>
              <p className="mt-2.5 text-[12.5px] leading-relaxed text-[var(--color-ink-soft)]">{idea.description}</p>
              <div className="mt-2.5 rounded-[9px] bg-[var(--color-surface)]/60 p-2.5 text-[11.5px] leading-relaxed text-[var(--color-muted)]">
                <span className="font-semibold text-[var(--color-ink-soft)]">Why: </span>{idea.why}
              </div>
              <div className="mt-2.5 flex flex-wrap gap-1">
                {idea.stack.map((s) => <span key={s} className="chip !text-[10px] !py-0.5">{s}</span>)}
              </div>
              <button className={`btn mt-3 justify-center ${idea.is_added ? "btn-primary" : ""}`} onClick={() => toggle(idea)}>
                {idea.is_added ? <><IconCheck width={14} height={14} /> Building this</> : "Mark as building"}
              </button>
            </article>
          ))}
        </div>
      </div>
    </div>
  );
}
