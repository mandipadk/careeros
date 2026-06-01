"use client";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { Project } from "../lib/types";
import { PageHeader, Loading } from "../components/Shell";
import { IconChevron, IconExternal } from "../components/Icons";

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [expanded, setExpanded] = useState<number | null>(null);

  useEffect(() => {
    api.get<Project[]>("/projects").then((p) => setProjects(p.filter((x) => !x.archived))).catch(() => setProjects([]));
  }, []);

  if (!projects) return <Loading />;
  const exp = projects.filter((p) => p.type === "exp");
  const proj = projects.filter((p) => p.type === "proj");

  return (
    <div>
      <PageHeader title="Projects" kicker="Your arsenal" />
      <div className="px-8 py-7 max-w-4xl">
        <Section title="Experience" items={exp} expanded={expanded} setExpanded={setExpanded} />
        <Section title="Personal projects" items={proj} expanded={expanded} setExpanded={setExpanded} />
      </div>
    </div>
  );
}

function Section({ title, items, expanded, setExpanded }: {
  title: string; items: Project[]; expanded: number | null; setExpanded: (n: number | null) => void;
}) {
  if (items.length === 0) return null;
  return (
    <section className="mb-8">
      <h2 className="text-[13px] font-semibold uppercase tracking-wide text-[var(--color-muted)] mb-3">{title}</h2>
      <div className="flex flex-col gap-2.5">
        {items.map((p) => {
          const isOpen = expanded === p.id;
          return (
            <article key={p.id} className="card overflow-hidden">
              <button className="w-full p-4 text-left" onClick={() => setExpanded(isOpen ? null : p.id)}>
                <div className="flex items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="text-[15.5px] font-medium">{p.name}</span>
                      <StrengthBar value={p.swe_strength} />
                    </div>
                    <div className="text-[12px] text-[var(--color-muted)] mt-0.5">{p.role}</div>
                    <p className="mt-2 text-[13px] leading-relaxed text-[var(--color-ink-soft)] line-clamp-2">{p.description}</p>
                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {p.stack.slice(0, 6).map((s) => <span key={s} className="chip">{s}</span>)}
                      {p.stack.length > 6 && <span className="chip">+{p.stack.length - 6}</span>}
                    </div>
                  </div>
                  <IconChevron className={`mt-1 shrink-0 text-[var(--color-faint)] transition-transform ${isOpen ? "rotate-90" : ""}`} />
                </div>
              </button>
              {isOpen && (
                <div className="border-t bg-[var(--color-surface)]/40 px-4 py-4 animate-in">
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--color-muted)] mb-2.5">Cold-email angles</div>
                  <div className="flex flex-col gap-3">
                    {p.angles.map((a, i) => (
                      <div key={i} className="rounded-[10px] border bg-[var(--color-card)] p-3">
                        <div className="text-[13px] font-medium text-[var(--color-accent-ink)]">{a.label}</div>
                        <p className="mt-1 text-[12.5px] leading-relaxed text-[var(--color-ink-soft)]">{a.hook}</p>
                        <div className="mt-2 flex flex-wrap gap-1">
                          {a.targets.map((t) => <span key={t} className="chip !text-[10px] !py-0.5">{t}</span>)}
                        </div>
                      </div>
                    ))}
                  </div>
                  {p.url && (
                    <a href={`https://${p.url.replace(/^https?:\/\//, "")}`} target="_blank" rel="noreferrer"
                      className="mt-3 inline-flex items-center gap-1 text-[12px] text-[var(--color-muted)] hover:text-[var(--color-accent)]">
                      {p.url} <IconExternal width={12} height={12} />
                    </a>
                  )}
                </div>
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
}

function StrengthBar({ value }: { value: number }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="h-1.5 w-16 rounded-full bg-[var(--color-surface)] overflow-hidden">
        <span className="block h-full rounded-full bg-[var(--color-accent)]" style={{ width: `${value}%` }} />
      </span>
      <span className="text-[10.5px] text-[var(--color-faint)]">{value}</span>
    </span>
  );
}
