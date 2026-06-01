"use client";
import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import type { Company } from "../lib/types";
import { STATUS_META } from "../lib/types";
import { CompanyDrawer } from "../components/CompanyDrawer";
import { PageHeader, Loading, FitBadge } from "../components/Shell";
import { toast } from "../components/Toast";
import { IconPlus, IconSearch, IconSpinner } from "../components/Icons";

type Columns = Record<string, Company[]>;

export default function PipelinePage() {
  const [statuses, setStatuses] = useState<string[]>([]);
  const [cols, setCols] = useState<Columns>({});
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState<number | null>(null);
  const [drag, setDrag] = useState<number | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [finding, setFinding] = useState(false);

  const load = useCallback(async () => {
    const d = await api.get<{ statuses: string[]; columns: Columns }>("/pipeline");
    setStatuses(d.statuses);
    setCols(d.columns);
    setLoading(false);
  }, []);

  useEffect(() => { load(); }, [load]);

  const moveCard = async (id: number, status: string) => {
    // optimistic
    setCols((prev) => {
      const next: Columns = {};
      let card: Company | undefined;
      for (const s of Object.keys(prev)) {
        next[s] = prev[s].filter((c) => { if (c.id === id) { card = c; return false; } return true; });
      }
      if (card) next[status] = [{ ...card, status: status as Company["status"] }, ...(next[status] ?? [])];
      return next;
    });
    try { await api.patch(`/companies/${id}/status`, { status }); } finally { load(); }
  };

  const findAllEmails = async () => {
    setFinding(true);
    try {
      const { job_id } = await api.post<{ job_id: number }>("/find-email-batch");
      toast("Searching for emails… (runs in background)");
      pollJob(job_id, () => { load(); toast("Email discovery complete"); setFinding(false); });
    } catch (e) { toast((e as Error).message, "err"); setFinding(false); }
  };

  if (loading) return <Loading />;

  return (
    <div>
      <PageHeader title="Pipeline" kicker="Outreach">
        <button className="btn" onClick={findAllEmails} disabled={finding}>
          {finding ? <IconSpinner width={15} height={15} /> : <IconSearch width={15} height={15} />} Find missing emails
        </button>
        <button className="btn btn-primary" onClick={() => setAdding(true)}><IconPlus width={15} height={15} /> Add company</button>
      </PageHeader>

      <div className="overflow-x-auto px-6 py-6">
        <div className="flex gap-4 min-w-max pb-4">
          {statuses.map((s) => {
            const cards = cols[s] ?? [];
            return (
              <div key={s}
                onDragOver={(e) => { e.preventDefault(); setOver(s); }}
                onDragLeave={() => setOver((o) => (o === s ? null : o))}
                onDrop={() => { if (drag != null) moveCard(drag, s); setDrag(null); setOver(null); }}
                className={`w-[270px] shrink-0 rounded-[14px] border p-2.5 transition-colors ${over === s ? "bg-[var(--color-accent-soft)] border-[var(--color-accent)]" : "bg-[var(--color-surface)]/60"}`}>
                <div className="flex items-center gap-2 px-1.5 py-1.5">
                  <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: STATUS_META[s]?.color }} />
                  <span className="text-[13px] font-semibold">{STATUS_META[s]?.label ?? s}</span>
                  <span className="ml-auto text-[12px] text-[var(--color-faint)]">{cards.length}</span>
                </div>
                <div className="mt-1 flex flex-col gap-2 min-h-[40px]">
                  {cards.map((c) => (
                    <article key={c.id} draggable
                      onDragStart={() => setDrag(c.id)} onDragEnd={() => { setDrag(null); setOver(null); }}
                      onClick={() => setOpen(c.id)}
                      className="card cursor-pointer p-3 hover:border-[var(--color-border-strong)] hover:shadow-sm transition-all">
                      <div className="flex items-start justify-between gap-2">
                        <div className="text-[14px] font-medium leading-tight">{c.name}</div>
                        {c.batch && <span className="text-[10px] text-[var(--color-faint)] mt-0.5">{c.batch}</span>}
                      </div>
                      <div className="mt-1 text-[12px] text-[var(--color-muted)] line-clamp-2 leading-snug">{c.tagline}</div>
                      <div className="mt-2 flex items-center gap-1.5 flex-wrap">
                        <FitBadge score={c.fit_score} />
                        {c.contact?.email
                          ? <span className="chip" style={{ color: "var(--color-st-offer)" }}>✓ email</span>
                          : <span className="chip">no email</span>}
                        {c.status === "sent" && <DaysChip date={c.date_sent} />}
                      </div>
                    </article>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {open != null && <CompanyDrawer companyId={open} onClose={() => setOpen(null)} onChange={load} />}
      {adding && <AddCompanyModal onClose={() => setAdding(false)} onAdded={() => { setAdding(false); load(); }} />}
    </div>
  );
}

function DaysChip({ date }: { date: string | null }) {
  if (!date) return null;
  const days = Math.floor((Date.now() - new Date(date).getTime()) / 86400000);
  const color = days >= 6 ? "var(--color-st-pass)" : days >= 3 ? "var(--color-st-sent)" : "var(--color-faint)";
  return <span className="chip" style={{ color }}>{days}d{days >= 6 ? " · follow up" : ""}</span>;
}

function pollJob(jobId: number, onDone: () => void) {
  const es = new EventSource(`/api/jobs/${jobId}/stream`);
  es.onmessage = (e) => {
    const d = JSON.parse(e.data);
    if (d.status === "done" || d.status === "error") { es.close(); onDone(); }
  };
  es.onerror = () => es.close();
}

function AddCompanyModal({ onClose, onAdded }: { onClose: () => void; onAdded: () => void }) {
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [tagline, setTagline] = useState("");
  const submit = async () => {
    if (!name.trim()) return;
    await api.post("/companies", { name, url, tagline });
    toast(`${name} added`);
    onAdded();
  };
  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center p-4" onClick={onClose}>
      <div className="absolute inset-0 bg-black/25" />
      <div className="animate-in card relative w-full max-w-md p-6" onClick={(e) => e.stopPropagation()}>
        <h2 className="text-[19px] font-semibold">Add a company</h2>
        <p className="text-[13px] text-[var(--color-muted)] mt-1">Goes straight into the pipeline as Not Contacted.</p>
        <div className="mt-4 space-y-3">
          <div><div className="label mb-1">Name</div><input className="input" value={name} onChange={(e) => setName(e.target.value)} autoFocus /></div>
          <div><div className="label mb-1">Website</div><input className="input" placeholder="company.com" value={url} onChange={(e) => setUrl(e.target.value)} /></div>
          <div><div className="label mb-1">What they do</div><input className="input" value={tagline} onChange={(e) => setTagline(e.target.value)} /></div>
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <button className="btn" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" onClick={submit}>Add company</button>
        </div>
      </div>
    </div>
  );
}
