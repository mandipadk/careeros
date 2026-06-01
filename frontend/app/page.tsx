"use client";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "./lib/api";
import type { DailyItem, DailyPlan, DailySection, Job } from "./lib/types";
import { useJobProgress } from "./lib/useJobProgress";
import { CompanyDrawer } from "./components/CompanyDrawer";
import { PageHeader, Loading } from "./components/Shell";
import { toast } from "./components/Toast";
import {
  IconApply, IconClock, IconEdit, IconReply, IconSend, IconSpark, IconSpinner,
} from "./components/Icons";

const SECTION_META: Record<string, { color: string; Icon: (p: { width?: number; height?: number }) => React.JSX.Element; verb: string }> = {
  reply: { color: "var(--color-st-pass)", Icon: IconReply, verb: "Open" },
  follow_up: { color: "var(--color-st-sent)", Icon: IconClock, verb: "Follow up" },
  send: { color: "var(--color-st-replied)", Icon: IconSend, verb: "Send" },
  apply: { color: "var(--color-st-call)", Icon: IconApply, verb: "Apply" },
  draft: { color: "var(--color-st-drafted)", Icon: IconEdit, verb: "Draft" },
};

export default function TodayPage() {
  const router = useRouter();
  const [plan, setPlan] = useState<DailyPlan | null>(null);
  const [budget, setBudget] = useState<{ used: number; cap: number; remaining: number } | null>(null);
  const [jobId, setJobId] = useState<number | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [p, b] = await Promise.all([
      api.get<DailyPlan>("/daily/plan"),
      api.get<{ used: number; cap: number; remaining: number }>("/send-budget").catch(() => null),
    ]);
    setPlan(p); setBudget(b);
  }, []);
  useEffect(() => { load(); }, [load]);

  useJobProgress(jobId, (j: Job) => {
    setJobId(null);
    const r = j.result as Record<string, number>;
    if (j.status === "error") toast(`Run failed: ${j.error}`, "err");
    else toast(`Hunt prepped — ${r.scored_roles ?? 0} roles scored, ${r.packets ?? 0} packets, ${r.drafts ?? 0} drafts`);
    load();
  });

  const runHunt = async () => {
    const { job_id } = await api.post<{ job_id: number }>("/daily/run", {});
    setJobId(job_id);
    toast("Running your hunt — scoring, drafting, and prepping…");
  };

  const act = async (section: string, item: DailyItem) => {
    const key = `${section}-${item.id}`;
    setBusy(key);
    try {
      if (section === "reply") { router.push("/reply"); return; }
      if (section === "apply") { router.push("/opportunities"); return; }
      if (section === "send") { const r = await api.post<{ company: { contact?: { email: string } } }>(`/companies/${item.id}/send`); toast(`Sent to ${r.company.contact?.email ?? "contact"}`); }
      else if (section === "follow_up") { await api.post(`/follow-ups/${item.id}/send`); toast("Follow-up sent"); }
      else if (section === "draft") { setOpen(item.company_id ?? item.id); }
      await load();
    } catch (e) { toast((e as Error).message, "err"); }
    setBusy(null);
  };

  if (!plan) return <Loading />;
  const job = jobId != null;
  const pct = Math.min(100, Math.round((plan.today_count / Math.max(1, plan.target)) * 100));

  return (
    <div>
      <PageHeader title="Today" kicker="Run your hunt">
        <button className="btn btn-primary" onClick={runHunt} disabled={job}>
          {job ? <IconSpinner width={15} height={15} /> : <IconSpark width={15} height={15} />} Run my hunt
        </button>
      </PageHeader>

      <div className="px-8 py-7 max-w-3xl">
        {/* Streak + progress */}
        <div className="card p-5 mb-5 flex items-center gap-6">
          <div className="text-center">
            <div className="text-[34px] leading-none font-semibold" style={{ fontFamily: "var(--font-display)", color: "var(--color-accent)" }}>{plan.streak}</div>
            <div className="text-[11px] uppercase tracking-wide text-[var(--color-muted)] mt-1">day streak</div>
          </div>
          <div className="flex-1">
            <div className="flex items-baseline justify-between mb-1.5">
              <span className="text-[13px] font-medium">Today&apos;s momentum</span>
              <span className="text-[12px] text-[var(--color-muted)]">{plan.today_count} / {plan.target} touches</span>
            </div>
            <div className="h-2.5 rounded-full bg-[var(--color-surface)] overflow-hidden">
              <div className="h-full rounded-full transition-all" style={{ width: `${pct}%`, background: pct >= 100 ? "var(--color-st-offer)" : "var(--color-accent)" }} />
            </div>
            <div className="text-[11.5px] text-[var(--color-muted)] mt-1.5">
              {plan.total_actions === 0 ? "Queue clear — hit Run my hunt to surface the next batch." : `${plan.total_actions} actions queued below.`}
            </div>
          </div>
          {budget && (
            <div className="text-center border-l pl-6">
              <div className="text-[19px] font-semibold leading-none" style={{ fontFamily: "var(--font-display)", color: budget.remaining === 0 ? "var(--color-st-pass)" : "var(--color-ink)" }}>{budget.remaining}</div>
              <div className="text-[10.5px] uppercase tracking-wide text-[var(--color-muted)] mt-1">sends left<br />today ({budget.used}/{budget.cap})</div>
            </div>
          )}
        </div>

        {job && <div className="card animate-in p-3 mb-5 flex items-center gap-2 text-[13px]"><IconSpinner width={15} height={15} /> Prepping your batch — scoring roles, drafting outreach, building packets…</div>}

        {plan.sections.length === 0 ? (
          <div className="card px-8 py-14 text-center">
            <div className="text-[17px] font-medium" style={{ fontFamily: "var(--font-display)" }}>All clear.</div>
            <div className="mt-1.5 text-[13px] text-[var(--color-muted)]">Run your hunt, or head to <a href="/discover" className="text-[var(--color-accent)] underline">Discover</a> / <a href="/opportunities" className="text-[var(--color-accent)] underline">Apply</a>.</div>
          </div>
        ) : (
          <div className="space-y-5">
            {plan.sections.map((s: DailySection) => {
              const meta = SECTION_META[s.key] ?? SECTION_META.draft;
              return (
                <section key={s.key}>
                  <div className="flex items-center gap-2 mb-2">
                    <span className="inline-flex h-6 w-6 items-center justify-center rounded-md" style={{ background: "var(--color-surface)", color: meta.color }}><meta.Icon width={14} height={14} /></span>
                    <h2 className="text-[14px] font-semibold">{s.title}</h2>
                    <span className="text-[12px] text-[var(--color-faint)]">{s.items.length}</span>
                  </div>
                  <div className="flex flex-col gap-1.5">
                    {s.items.slice(0, 8).map((item) => {
                      const key = `${s.key}-${item.id}`;
                      return (
                        <div key={key} className="card flex items-center gap-3 p-3 hover:shadow-sm transition-all">
                          <button className="min-w-0 flex-1 text-left" onClick={() => item.company_id && setOpen(item.company_id)}>
                            <div className="text-[13.5px] font-medium leading-tight">{item.label}</div>
                            {item.detail && <div className="text-[12px] text-[var(--color-muted)] line-clamp-1">{item.detail}</div>}
                          </button>
                          <button className={`btn shrink-0 ${s.key === "send" ? "btn-primary" : ""}`} onClick={() => act(s.key, item)} disabled={busy === key}>
                            {busy === key ? <IconSpinner width={14} height={14} /> : null}{meta.verb}
                          </button>
                        </div>
                      );
                    })}
                    {s.items.length > 8 && <div className="text-[11.5px] text-[var(--color-faint)] px-1">+{s.items.length - 8} more</div>}
                  </div>
                </section>
              );
            })}
          </div>
        )}
      </div>

      {open != null && <CompanyDrawer companyId={open} onClose={() => setOpen(null)} onChange={load} />}
    </div>
  );
}
