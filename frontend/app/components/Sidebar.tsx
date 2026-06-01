"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import {
  IconAnalytics, IconApply, IconDiscover, IconHome, IconIdeas, IconInterview,
  IconPipeline, IconProjects, IconReply, IconSettings,
} from "./Icons";

const NAV = [
  { href: "/", label: "Today", Icon: IconHome },
  { href: "/discover", label: "Discover", Icon: IconDiscover },
  { href: "/opportunities", label: "Apply", Icon: IconApply },
  { href: "/pipeline", label: "Pipeline", Icon: IconPipeline },
  { href: "/reply", label: "Reply Studio", Icon: IconReply },
  { href: "/interview", label: "Interview Prep", Icon: IconInterview },
  { href: "/projects", label: "Projects", Icon: IconProjects },
  { href: "/ideas", label: "Ideas Lab", Icon: IconIdeas },
  { href: "/analytics", label: "Analytics", Icon: IconAnalytics },
  { href: "/settings", label: "Settings", Icon: IconSettings },
];

export function Sidebar() {
  const pathname = usePathname();
  const [missions, setMissions] = useState(0);
  const [replies, setReplies] = useState(0);

  useEffect(() => {
    api.get<{ count: number }>("/missions").then((d) => setMissions(d.count)).catch(() => {});
    api.get<unknown[]>("/replies?handled=false").then((d) => setReplies(d.length)).catch(() => {});
  }, [pathname]);

  return (
    <aside className="fixed left-0 top-0 h-screen w-[244px] border-r bg-[var(--color-canvas)] flex flex-col px-4 py-6 z-20">
      <div className="px-2 mb-7">
        <div className="flex items-center gap-2.5">
          <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--color-accent)] text-white text-sm font-semibold" style={{ fontFamily: "var(--font-display)" }}>C</span>
          <div>
            <div className="text-[15px] font-semibold leading-tight" style={{ fontFamily: "var(--font-display)" }}>Career OS</div>
            <div className="text-[11px] text-[var(--color-muted)] leading-tight">job hunt, automated</div>
          </div>
        </div>
      </div>

      <nav className="flex flex-col gap-0.5">
        {NAV.map(({ href, label, Icon }) => {
          const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
          const badge = href === "/" ? missions : href === "/reply" ? replies : 0;
          return (
            <Link key={href} href={href}
              className={`group flex items-center gap-3 rounded-[9px] px-2.5 py-2 text-[13.5px] transition-colors ${
                active ? "bg-[var(--color-accent-soft)] text-[var(--color-accent-ink)] font-medium"
                       : "text-[var(--color-ink-soft)] hover:bg-[var(--color-surface)]"}`}>
              <Icon width={17} height={17} className={active ? "text-[var(--color-accent)]" : "text-[var(--color-faint)] group-hover:text-[var(--color-muted)]"} />
              <span className="flex-1">{label}</span>
              {badge > 0 && (
                <span className="inline-flex min-w-[18px] h-[18px] items-center justify-center rounded-full bg-[var(--color-accent)] px-1 text-[10px] font-semibold text-white">{badge}</span>
              )}
            </Link>
          );
        })}
      </nav>

      <div className="mt-auto px-2 pt-4 text-[11px] text-[var(--color-faint)] leading-relaxed">
        Local-only · runs on your machine
      </div>
    </aside>
  );
}
