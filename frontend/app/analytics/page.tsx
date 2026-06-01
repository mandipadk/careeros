"use client";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { STATUS_META } from "../lib/types";
import { PageHeader, Loading } from "../components/Shell";

interface Analytics {
  total: number; sent: number; replied: number; reply_rate: number; offers: number;
  avg_fit: number | null; funnel: Record<string, number>;
  timeline: { date: string; count: number }[];
  overdue_follow_ups: number;
  benchmarks: { label: string; value: string }[];
}

interface Coaching {
  by_angle: { angle: string; sent: number; replied: number; rate: number }[];
  recommendations: string[];
}

export default function AnalyticsPage() {
  const [a, setA] = useState<Analytics | null>(null);
  const [coaching, setCoaching] = useState<Coaching | null>(null);
  useEffect(() => {
    api.get<Analytics>("/analytics").then(setA).catch(() => {});
    api.get<Coaching>("/analytics/coaching").then(setCoaching).catch(() => {});
  }, []);
  if (!a) return <Loading />;

  const maxFunnel = Math.max(1, ...Object.values(a.funnel));
  const maxDay = Math.max(1, ...a.timeline.map((t) => t.count));

  return (
    <div>
      <PageHeader title="Analytics" kicker="How the campaign is going" />
      <div className="px-8 py-7 max-w-4xl">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <Metric label="In pipeline" value={a.total} />
          <Metric label="Emails sent" value={a.sent} />
          <Metric label="Reply rate" value={`${a.reply_rate}%`} accent />
          <Metric label="Offers" value={a.offers} />
        </div>

        <div className="grid md:grid-cols-2 gap-3 mt-3">
          <div className="card p-5">
            <div className="text-[13px] font-semibold mb-3">Pipeline funnel</div>
            <div className="space-y-2">
              {Object.entries(a.funnel).map(([s, n]) => (
                <div key={s} className="flex items-center gap-3">
                  <span className="w-24 text-[12px] text-[var(--color-muted)] shrink-0">{STATUS_META[s]?.label ?? s}</span>
                  <div className="flex-1 h-5 rounded-md bg-[var(--color-surface)] overflow-hidden">
                    <div className="h-full rounded-md transition-all" style={{ width: `${(n / maxFunnel) * 100}%`, background: STATUS_META[s]?.color, minWidth: n ? 6 : 0 }} />
                  </div>
                  <span className="w-6 text-right text-[12px] font-medium">{n}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="card p-5">
            <div className="text-[13px] font-semibold mb-3">Sends · last 14 days</div>
            <div className="flex items-end gap-1 h-[120px]">
              {a.timeline.map((t) => (
                <div key={t.date} className="flex-1 flex flex-col items-center justify-end gap-1" title={`${t.date}: ${t.count}`}>
                  <div className="w-full rounded-t bg-[var(--color-accent)]" style={{ height: `${(t.count / maxDay) * 100}%`, minHeight: t.count ? 4 : 1, opacity: t.count ? 1 : 0.25 }} />
                </div>
              ))}
            </div>
            {a.avg_fit != null && <div className="mt-3 text-[12px] text-[var(--color-muted)]">Average prospect fit score: <span className="font-semibold text-[var(--color-ink)]">{a.avg_fit}</span></div>}
            {a.overdue_follow_ups > 0 && <div className="mt-1 text-[12px]" style={{ color: "var(--color-st-pass)" }}>{a.overdue_follow_ups} follow-up{a.overdue_follow_ups === 1 ? "" : "s"} overdue</div>}
          </div>
        </div>

        {coaching && (
          <div className="card p-5 mt-3">
            <div className="text-[13px] font-semibold mb-3">Coaching</div>
            {coaching.recommendations.length > 0 && (
              <ul className="space-y-2 mb-4">
                {coaching.recommendations.map((r, i) => (
                  <li key={i} className="flex gap-2 text-[13px] leading-relaxed text-[var(--color-ink-soft)]"><span style={{ color: "var(--color-accent)" }}>→</span>{r}</li>
                ))}
              </ul>
            )}
            {coaching.by_angle.length > 0 && (
              <div className="space-y-1.5">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--color-muted)] mb-1">Reply rate by angle</div>
                {coaching.by_angle.map((s) => (
                  <div key={s.angle} className="flex items-center gap-3 text-[12.5px]">
                    <span className="w-44 truncate text-[var(--color-muted)]">{s.angle}</span>
                    <div className="flex-1 h-4 rounded bg-[var(--color-surface)] overflow-hidden"><div className="h-full bg-[var(--color-accent)]" style={{ width: `${s.rate}%`, minWidth: s.replied ? 4 : 0 }} /></div>
                    <span className="w-20 text-right">{s.rate}% ({s.replied}/{s.sent})</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        <div className="card p-5 mt-3">
          <div className="text-[13px] font-semibold mb-3">Benchmarks</div>
          <div className="grid sm:grid-cols-3 gap-3">
            {a.benchmarks.map((b) => (
              <div key={b.label} className="rounded-[10px] bg-[var(--color-surface)]/60 p-3">
                <div className="text-[17px] font-semibold" style={{ fontFamily: "var(--font-display)" }}>{b.value}</div>
                <div className="text-[11.5px] text-[var(--color-muted)] mt-0.5 leading-snug">{b.label}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

function Metric({ label, value, accent }: { label: string; value: string | number; accent?: boolean }) {
  return (
    <div className="card p-4">
      <div className="text-[28px] font-semibold leading-none" style={{ fontFamily: "var(--font-display)", color: accent ? "var(--color-accent)" : "var(--color-ink)" }}>{value}</div>
      <div className="text-[11.5px] uppercase tracking-wide text-[var(--color-muted)] mt-2">{label}</div>
    </div>
  );
}
