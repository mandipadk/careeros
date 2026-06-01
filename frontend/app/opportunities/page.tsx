"use client";
import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import type { Opportunity } from "../lib/types";
import { APPLY_STATUS_META } from "../lib/types";
import { OpportunityDrawer } from "../components/OpportunityDrawer";
import { PageHeader, Loading, Empty } from "../components/Shell";
import { toast } from "../components/Toast";
import { IconApply, IconSpark, IconSpinner } from "../components/Icons";

const FILTERS = [
  { key: "all", label: "All" },
  { key: "new", label: "New" },
  { key: "matched", label: "Scored" },
  { key: "packet_ready", label: "Packet ready" },
  { key: "applied", label: "Applied" },
];

export default function OpportunitiesPage() {
  const [ops, setOps] = useState<Opportunity[] | null>(null);
  const [filter, setFilter] = useState("all");
  const [open, setOpen] = useState<number | null>(null);
  const [scoring, setScoring] = useState(false);

  const load = useCallback(async () => {
    setOps(await api.get<Opportunity[]>("/opportunities"));
  }, []);
  useEffect(() => { load(); }, [load]);

  // Score the unscored roles, a few at a time, so the list ranks itself.
  const scoreUnscored = async () => {
    if (!ops) return;
    const todo = ops.filter((o) => o.match_score == null).slice(0, 12);
    if (!todo.length) { toast("All visible roles already scored"); return; }
    setScoring(true);
    let done = 0;
    for (const o of todo) {
      try { await api.post(`/opportunities/${o.id}/match`); done++; } catch { /* skip */ }
      if (done % 3 === 0) await load();
    }
    await load();
    setScoring(false);
    toast(`Scored ${done} role${done === 1 ? "" : "s"}`);
  };

  if (!ops) return <Loading />;

  const shown = filter === "all" ? ops
    : filter === "matched" ? ops.filter((o) => o.match_score != null)
    : ops.filter((o) => o.status === filter);
  const scored = ops.filter((o) => o.match_score != null).length;
  const applied = ops.filter((o) => ["applied", "screen", "onsite", "offer"].includes(o.status)).length;

  return (
    <div>
      <PageHeader title="Apply" kicker="Open roles, tailored to you">
        <span className="text-[12px] text-[var(--color-muted)] mr-1">{ops.length} roles · {scored} scored · {applied} applied</span>
        <button className="btn btn-primary" onClick={scoreUnscored} disabled={scoring}>
          {scoring ? <IconSpinner width={15} height={15} /> : <IconSpark width={15} height={15} />} Score matches
        </button>
      </PageHeader>

      <div className="px-8 py-6 max-w-4xl">
        <div className="flex gap-1.5 mb-4">
          {FILTERS.map((f) => (
            <button key={f.key} onClick={() => setFilter(f.key)}
              className="rounded-full px-3 py-1.5 text-[12.5px] font-medium transition-all"
              style={filter === f.key ? { background: "var(--color-accent)", color: "#fff" } : { background: "var(--color-surface)", color: "var(--color-muted)" }}>
              {f.label}
            </button>
          ))}
        </div>

        {ops.length === 0 ? (
          <Empty title="No open roles yet"
            hint="Run Discover with your job-board sources on (Greenhouse, Ashby, Lever) to pull hundreds of real openings here, each ready to tailor and apply to." />
        ) : shown.length === 0 ? (
          <Empty title="Nothing in this view" hint="Try a different filter." />
        ) : (
          <div className="flex flex-col gap-2">
            {shown.map((o) => (
              <article key={o.id} className="animate-in card p-4 cursor-pointer hover:shadow-sm transition-all" onClick={() => setOpen(o.id)}>
                <div className="flex items-start gap-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-[14.5px] font-medium leading-tight">{o.title || "Role"}</span>
                      {o.match_score != null && (
                        <span className="chip" style={{ color: o.match_score >= 75 ? "var(--color-st-offer)" : o.match_score >= 50 ? "var(--color-st-sent)" : "var(--color-faint)", borderColor: o.match_score >= 75 ? "var(--color-st-offer)" : "var(--color-border)" }}>
                          <span className="font-semibold">{o.match_score}</span> match
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 text-[12.5px] text-[var(--color-muted)]">
                      {(o.company?.name) || ""}{o.location ? ` · ${o.location}` : ""}
                    </div>
                    {o.match_report?.summary && <div className="mt-1 text-[12px] text-[var(--color-faint)] italic line-clamp-1">{o.match_report.summary}</div>}
                  </div>
                  <div className="shrink-0 flex items-center gap-2">
                    {o.status !== "new" && (
                      <span className="chip" style={{ color: APPLY_STATUS_META[o.status]?.color }}>{APPLY_STATUS_META[o.status]?.label ?? o.status}</span>
                    )}
                    <IconApply width={16} height={16} className="text-[var(--color-faint)]" />
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>

      {open != null && <OpportunityDrawer id={open} onClose={() => setOpen(null)} onChange={load} />}
    </div>
  );
}
