"use client";
import { IconSpinner } from "./Icons";

export function PageHeader({ title, kicker, children }: { title: string; kicker?: string; children?: React.ReactNode }) {
  return (
    <header className="sticky top-0 z-10 border-b bg-[var(--color-canvas)]/85 backdrop-blur-sm px-8 py-5">
      <div className="flex items-end justify-between gap-4">
        <div>
          {kicker && <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[var(--color-accent)] mb-1">{kicker}</div>}
          <h1 className="text-[26px] leading-none font-semibold">{title}</h1>
        </div>
        <div className="flex items-center gap-2">{children}</div>
      </div>
    </header>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2.5 text-[var(--color-muted)] text-sm px-8 py-16">
      <IconSpinner width={18} height={18} /> {label}
    </div>
  );
}

export function Empty({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="mx-8 my-10 rounded-[14px] border border-dashed bg-[var(--color-card)] px-8 py-14 text-center">
      <div className="text-[15px] font-medium" style={{ fontFamily: "var(--font-display)" }}>{title}</div>
      {hint && <div className="mt-1.5 text-[13px] text-[var(--color-muted)] max-w-md mx-auto leading-relaxed">{hint}</div>}
    </div>
  );
}

export function FitBadge({ score }: { score: number | null }) {
  if (score == null) return <span className="chip">unscored</span>;
  const color = score >= 75 ? "var(--color-st-offer)" : score >= 50 ? "var(--color-st-sent)" : "var(--color-faint)";
  return (
    <span className="chip" style={{ color, borderColor: color }}>
      <span className="font-semibold">{score}</span> fit
    </span>
  );
}

export function StatusDot({ color }: { color: string }) {
  return <span className="inline-block h-2 w-2 rounded-full" style={{ background: color }} />;
}
