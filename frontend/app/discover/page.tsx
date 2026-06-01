"use client";
import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import type { Company, DiscoverySource, Job } from "../lib/types";
import { useJobProgress } from "../lib/useJobProgress";
import { CompanyDrawer } from "../components/CompanyDrawer";
import { PageHeader, Loading, Empty, FitBadge } from "../components/Shell";
import { toast } from "../components/Toast";
import { IconDiscover, IconPlus, IconSpinner, IconX } from "../components/Icons";

export default function DiscoverPage() {
  const [prospects, setProspects] = useState<Company[] | null>(null);
  const [sources, setSources] = useState<DiscoverySource[]>([]);
  const [jobId, setJobId] = useState<number | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [researching, setResearching] = useState(false);
  const [name, setName] = useState("");

  const load = useCallback(async () => {
    const [p, s] = await Promise.all([
      api.get<Company[]>("/prospects"),
      api.get<DiscoverySource[]>("/sources"),
    ]);
    setProspects(p);
    setSources(s);
  }, []);
  useEffect(() => { load(); }, [load]);

  const job = useJobProgress(jobId, (j: Job) => {
    setJobId(null);
    const n = (j.result?.new as number) ?? 0;
    toast(j.status === "error" ? `Discovery error: ${j.error}` : `Discovery complete — ${n} new prospect${n === 1 ? "" : "s"}`, j.status === "error" ? "err" : "ok");
    load();
  });

  const discover = async () => {
    const enabled = sources.filter((s) => s.enabled);
    if (enabled.length === 0) { toast("No discovery sources enabled — add some in Settings", "err"); return; }
    const { job_id } = await api.post<{ job_id: number }>("/discover", {});
    setJobId(job_id);
    toast("Discovering companies…");
  };

  const research = async () => {
    if (!name.trim()) return;
    setResearching(true);
    try { const c = await api.post<Company>("/research", { name }); toast(`Researched ${c.name}`); setName(""); await load(); }
    catch (e) { toast((e as Error).message, "err"); }
    setResearching(false);
  };

  const add = async (id: number) => {
    await api.post(`/prospects/${id}/add`);
    setProspects((p) => p?.filter((c) => c.id !== id) ?? null);
    toast("Added to pipeline");
  };
  const dismiss = async (id: number) => {
    await api.post(`/prospects/${id}/dismiss`);
    setProspects((p) => p?.filter((c) => c.id !== id) ?? null);
  };

  if (!prospects) return <Loading />;
  const running = jobId != null;

  return (
    <div>
      <PageHeader title="Discover" kicker="One click to find companies">
        <button className="btn btn-primary" onClick={discover} disabled={running}>
          {running ? <IconSpinner width={15} height={15} /> : <IconDiscover width={15} height={15} />} Discover
        </button>
      </PageHeader>

      <div className="px-8 py-7 max-w-4xl">
        {/* Manual research */}
        <div className="card flex items-center gap-2.5 p-3 mb-5">
          <input className="input" placeholder="Research a specific company by name (e.g. Linear)…"
            value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === "Enter" && research()} />
          <button className="btn shrink-0" onClick={research} disabled={researching}>
            {researching ? <IconSpinner width={15} height={15} /> : <IconPlus width={15} height={15} />} Research
          </button>
        </div>

        {running && job && (
          <div className="card animate-in p-4 mb-5">
            <div className="flex items-center justify-between text-[13px]">
              <span className="font-medium flex items-center gap-2"><IconSpinner width={15} height={15} /> {job.status === "running" ? "Discovering…" : "Starting…"}</span>
              <span className="text-[var(--color-muted)]">{job.progress}%</span>
            </div>
            <div className="mt-2 h-1.5 rounded-full bg-[var(--color-surface)] overflow-hidden">
              <div className="h-full bg-[var(--color-accent)] transition-all" style={{ width: `${job.progress}%` }} />
            </div>
            {job.log.slice(-1)[0] && <div className="mt-2 text-[12px] text-[var(--color-muted)]">{job.log.slice(-1)[0].msg}</div>}
          </div>
        )}

        {prospects.length === 0 && !running ? (
          <Empty title="No prospects yet"
            hint="Hit Discover to pull fresh startups from your enabled sources, or research a company by name above. Configure sources in Settings." />
        ) : (
          <div className="flex flex-col gap-2.5">
            {prospects.map((c) => (
              <article key={c.id} className="animate-in card p-4 hover:shadow-sm transition-all">
                <div className="flex items-start gap-4">
                  <button className="min-w-0 flex-1 text-left" onClick={() => setOpen(c.id)}>
                    <div className="flex items-center gap-2">
                      <span className="text-[15px] font-medium">{c.name}</span>
                      {c.batch && <span className="chip">{c.batch}</span>}
                      <FitBadge score={c.fit_score} />
                    </div>
                    <div className="mt-1 text-[13px] text-[var(--color-muted)] line-clamp-2 leading-snug">{c.tagline || c.domain}</div>
                    {c.angle && <div className="mt-1.5 text-[12px] text-[var(--color-accent-ink)]">{c.angle}</div>}
                    {c.fit_reasoning && <div className="mt-1 text-[12px] text-[var(--color-faint)] italic line-clamp-1">{c.fit_reasoning}</div>}
                  </button>
                  <div className="flex shrink-0 flex-col gap-1.5">
                    <button className="btn btn-primary !py-1.5" onClick={() => add(c.id)}><IconPlus width={14} height={14} /> Add</button>
                    <button className="btn-ghost btn !py-1.5 text-[var(--color-muted)]" onClick={() => dismiss(c.id)}><IconX width={14} height={14} /> Dismiss</button>
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>

      {open != null && <CompanyDrawer companyId={open} onClose={() => setOpen(null)} onChange={load} />}
    </div>
  );
}
