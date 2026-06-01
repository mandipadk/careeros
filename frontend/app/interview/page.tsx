"use client";
import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import type { Company, StarStory } from "../lib/types";
import { PageHeader, Loading, Empty } from "../components/Shell";
import { toast } from "../components/Toast";
import { IconRefresh, IconSpinner, IconSpark, IconSend, IconCopy } from "../components/Icons";

interface Prep { id: number; questions_to_ask: string[]; company_brief: string; relevant_star_ids: number[]; }

export default function InterviewPage() {
  const [companies, setCompanies] = useState<Company[] | null>(null);
  const [sel, setSel] = useState<number | null>(null);
  const [prep, setPrep] = useState<Prep | null>(null);
  const [stars, setStars] = useState<StarStory[]>([]);
  const [loadingPrep, setLoadingPrep] = useState(false);
  const [tab, setTab] = useState<"prep" | "practice" | "mock" | "thanks">("prep");

  useEffect(() => {
    api.get<{ statuses: string[]; columns: Record<string, Company[]> }>("/pipeline").then((d) => {
      const live = Object.entries(d.columns)
        .filter(([s]) => !["not_contacted", "pass"].includes(s))
        .flatMap(([, v]) => v);
      const list = live.length ? live : Object.values(d.columns).flat().slice(0, 6);
      setCompanies(list);
      if (list.length) setSel(list[0].id);
    });
  }, []);

  const loadPrep = useCallback(async (id: number) => {
    setLoadingPrep(true);
    try {
      const d = await api.get<{ prep: Prep; star_stories: StarStory[] }>(`/companies/${id}/prep`);
      setPrep(d.prep); setStars(d.star_stories);
    } catch (e) { toast((e as Error).message, "err"); }
    setLoadingPrep(false);
  }, []);

  useEffect(() => { if (sel != null) loadPrep(sel); }, [sel, loadPrep]);

  const regenerate = async () => {
    if (sel == null) return;
    setLoadingPrep(true);
    try { const d = await api.post<{ prep: Prep }>(`/companies/${sel}/prep/regenerate`); setPrep(d.prep); toast("Regenerated"); }
    catch (e) { toast((e as Error).message, "err"); }
    setLoadingPrep(false);
  };

  if (!companies) return <Loading />;
  if (companies.length === 0) return (<div><PageHeader title="Interview Prep" kicker="Be ready for the call" /><Empty title="No active companies" hint="Once you've sent outreach or scheduled calls, prep notes appear here." /></div>);

  const co = companies.find((c) => c.id === sel);

  return (
    <div>
      <PageHeader title="Interview Prep" kicker="Be ready for the call">
        <button className="btn" onClick={regenerate} disabled={loadingPrep}>
          {loadingPrep ? <IconSpinner width={15} height={15} /> : <IconRefresh width={15} height={15} />} Regenerate
        </button>
      </PageHeader>

      <div className="px-8 py-6 max-w-4xl">
        <div className="flex flex-wrap gap-1.5 mb-5">
          {companies.map((c) => (
            <button key={c.id} onClick={() => setSel(c.id)}
              className="rounded-full px-3 py-1.5 text-[12.5px] font-medium transition-all"
              style={sel === c.id ? { background: "var(--color-accent)", color: "#fff" } : { background: "var(--color-surface)", color: "var(--color-muted)" }}>
              {c.name}
            </button>
          ))}
        </div>

        <div className="flex gap-1.5 mb-4 border-b pb-3">
          {([["prep", "Prep"], ["practice", "Practice Qs"], ["mock", "Mock interview"], ["thanks", "Thank-you note"]] as const).map(([k, label]) => (
            <button key={k} onClick={() => setTab(k)}
              className="rounded-full px-3 py-1.5 text-[12.5px] font-medium transition-all"
              style={tab === k ? { background: "var(--color-accent)", color: "#fff" } : { background: "var(--color-surface)", color: "var(--color-muted)" }}>
              {label}
            </button>
          ))}
        </div>

        {co && tab === "practice" && <PracticeTab companyId={co.id} />}
        {co && tab === "mock" && <MockTab companyId={co.id} companyName={co.name} />}
        {co && tab === "thanks" && <ThankYouTab companyId={co.id} />}

        {tab === "prep" && (loadingPrep && !prep ? <Loading label="Preparing…" /> : prep && co && (
          <div className="animate-in space-y-4">
            <div className="card p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--color-muted)]">Company at a glance</div>
              <p className="mt-1.5 text-[13.5px] leading-relaxed text-[var(--color-ink-soft)]">{co.tagline}</p>
              {prep.company_brief && <p className="mt-2.5 text-[13px] leading-relaxed text-[var(--color-accent-ink)]">{prep.company_brief}</p>}
            </div>

            <div className="card p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--color-muted)] mb-2.5">Questions to ask them</div>
              <ul className="space-y-2">
                {prep.questions_to_ask.map((q, i) => (
                  <li key={i} className="flex gap-2.5 text-[13.5px] leading-relaxed">
                    <span className="text-[var(--color-accent)] font-semibold">{i + 1}.</span>{q}
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--color-muted)] mb-2.5">Your STAR stories</div>
              <div className="flex flex-col gap-2.5">
                {stars.map((s) => (
                  <details key={s.id} className="card p-4 group">
                    <summary className="cursor-pointer text-[13.5px] font-medium list-none flex items-center justify-between">
                      {s.question}<span className="text-[var(--color-faint)] text-[11px] group-open:hidden">show</span>
                    </summary>
                    <p className="mt-2.5 text-[13px] leading-relaxed text-[var(--color-ink-soft)]">{s.answer}</p>
                  </details>
                ))}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function PracticeTab({ companyId }: { companyId: number }) {
  const [qs, setQs] = useState<{ behavioral: string[]; technical: string[] } | null>(null);
  const [loading, setLoading] = useState(false);
  const load = async () => {
    setLoading(true);
    try { setQs(await api.get(`/companies/${companyId}/questions`)); }
    catch (e) { toast((e as Error).message, "err"); }
    setLoading(false);
  };
  useEffect(() => { setQs(null); }, [companyId]);
  if (!qs) return (
    <div className="card p-6 text-center animate-in">
      <p className="text-[13px] text-[var(--color-muted)] mb-3">Generate the questions this company is most likely to ask.</p>
      <button className="btn btn-primary mx-auto" onClick={load} disabled={loading}>{loading ? <IconSpinner width={15} height={15} /> : <IconSpark width={15} height={15} />} Generate practice questions</button>
    </div>
  );
  return (
    <div className="animate-in grid md:grid-cols-2 gap-3">
      {([["Behavioral", qs.behavioral], ["Technical", qs.technical]] as const).map(([label, list]) => (
        <div key={label} className="card p-4">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--color-muted)] mb-2">{label}</div>
          <ul className="space-y-2">{list.map((q, i) => <li key={i} className="text-[13px] leading-snug flex gap-2"><span className="text-[var(--color-accent)] font-semibold">{i + 1}.</span>{q}</li>)}</ul>
        </div>
      ))}
    </div>
  );
}

function MockTab({ companyId, companyName }: { companyId: number; companyName: string }) {
  const [history, setHistory] = useState<{ role: "interviewer" | "candidate"; content: string }[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { setHistory([]); setInput(""); }, [companyId]);

  const turn = async (next: { role: "interviewer" | "candidate"; content: string }[]) => {
    setBusy(true);
    try {
      const { message } = await api.post<{ message: string }>(`/companies/${companyId}/mock`, { history: next });
      setHistory([...next, { role: "interviewer", content: message }]);
    } catch (e) { toast((e as Error).message, "err"); }
    setBusy(false);
  };
  const start = () => turn([]);
  const answer = () => { if (!input.trim()) return; const next = [...history, { role: "candidate" as const, content: input }]; setInput(""); turn(next); };

  return (
    <div className="animate-in card p-4">
      {history.length === 0 ? (
        <div className="text-center py-6">
          <p className="text-[13px] text-[var(--color-muted)] mb-3">Practice a realistic phone screen with {companyName}. The interviewer asks one question at a time and critiques your answers.</p>
          <button className="btn btn-primary mx-auto" onClick={start} disabled={busy}>{busy ? <IconSpinner width={15} height={15} /> : <IconSpark width={15} height={15} />} Start mock interview</button>
        </div>
      ) : (
        <>
          <div className="space-y-2.5 max-h-[380px] overflow-y-auto mb-3">
            {history.map((h, i) => (
              <div key={i} className={`text-[13px] leading-relaxed rounded-[10px] p-2.5 ${h.role === "interviewer" ? "bg-[var(--color-surface)]/70" : "bg-[var(--color-accent-soft)] ml-8"}`}>
                <div className="text-[10px] font-semibold uppercase tracking-wide mb-0.5" style={{ color: h.role === "interviewer" ? "var(--color-muted)" : "var(--color-accent-ink)" }}>{h.role === "interviewer" ? companyName : "You"}</div>
                {h.content}
              </div>
            ))}
            {busy && <div className="text-[12px] text-[var(--color-muted)] flex items-center gap-2"><IconSpinner width={14} height={14} /> thinking…</div>}
          </div>
          <div className="flex gap-2">
            <textarea className="input min-h-[52px]" placeholder="Your answer…" value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) answer(); }} />
            <button className="btn btn-primary shrink-0 self-end" onClick={answer} disabled={busy}><IconSend width={15} height={15} /></button>
          </div>
        </>
      )}
    </div>
  );
}

function ThankYouTab({ companyId }: { companyId: number }) {
  const [name, setName] = useState("");
  const [note, setNote] = useState<{ subject: string; body: string } | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setNote(null); }, [companyId]);
  const gen = async () => {
    setBusy(true);
    try { setNote(await api.post(`/companies/${companyId}/thank-you`, { interviewer_name: name })); }
    catch (e) { toast((e as Error).message, "err"); }
    setBusy(false);
  };
  return (
    <div className="animate-in card p-4">
      <div className="flex gap-2">
        <input className="input" placeholder="Interviewer name (optional)" value={name} onChange={(e) => setName(e.target.value)} />
        <button className="btn btn-primary shrink-0" onClick={gen} disabled={busy}>{busy ? <IconSpinner width={15} height={15} /> : <IconSpark width={15} height={15} />} Generate</button>
      </div>
      {note && (
        <div className="mt-3 rounded-[10px] bg-[var(--color-surface)]/60 p-3 animate-in">
          <div className="flex items-center justify-between"><div className="text-[13px] font-medium">{note.subject}</div><button className="btn-ghost btn !p-1" onClick={() => { navigator.clipboard.writeText(note.body); toast("Copied"); }}><IconCopy width={13} height={13} /></button></div>
          <p className="mt-2 text-[13px] leading-relaxed whitespace-pre-wrap text-[var(--color-ink-soft)]">{note.body}</p>
        </div>
      )}
    </div>
  );
}
