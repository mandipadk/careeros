"use client";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { DiscoverySource, Integrations, Profile, ResumeMaster } from "../lib/types";
import { PageHeader, Loading, StatusDot } from "../components/Shell";
import { toast } from "../components/Toast";
import { IconPlus, IconX } from "../components/Icons";

export default function SettingsPage() {
  const [integ, setInteg] = useState<Integrations | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [sources, setSources] = useState<DiscoverySource[]>([]);
  const [settings, setSettings] = useState<Record<string, unknown>>({});

  const load = async () => {
    const [i, p, s, st] = await Promise.all([
      api.get<Integrations>("/settings/integrations"),
      api.get<{ profile: Profile }>("/profile"),
      api.get<DiscoverySource[]>("/sources"),
      api.get<Record<string, unknown>>("/settings"),
    ]);
    setInteg(i); setProfile(p.profile); setSources(s); setSettings(st);
  };
  useEffect(() => { load(); }, []);

  if (!integ || !profile) return <Loading />;

  return (
    <div>
      <PageHeader title="Settings" kicker="Configuration" />
      <div className="px-8 py-7 max-w-3xl space-y-8">
        <IntegrationsView integ={integ} />
        <ProfileView profile={profile} onSaved={(p) => setProfile(p)} />
        <ResumeView />
        <SourcesView sources={sources} reload={load} />
        <BehaviorView settings={settings} onChange={load} />
      </div>
    </div>
  );
}

function Card({ title, desc, children }: { title: string; desc?: string; children: React.ReactNode }) {
  return (
    <section className="card p-5">
      <h2 className="text-[16px] font-semibold">{title}</h2>
      {desc && <p className="text-[12.5px] text-[var(--color-muted)] mt-0.5 mb-3">{desc}</p>}
      <div className={desc ? "" : "mt-3"}>{children}</div>
    </section>
  );
}

function IntegrationsView({ integ }: { integ: Integrations }) {
  const isVertex = integ.ai_provider === "vertex";
  const aiName = isVertex ? "Vertex AI (Claude)" : "Anthropic (Claude)";
  const aiHint = isVertex
    ? (integ.vertex_project
        ? `Project ${integ.vertex_project} · ${integ.vertex_region}. Uses Application Default Credentials (gcloud auth application-default login).`
        : "AI_PROVIDER=vertex but ANTHROPIC_VERTEX_PROJECT_ID is unset in .env.")
    : "Set ANTHROPIC_API_KEY in .env — powers scoring, email & reply drafting. (Switch to Vertex with AI_PROVIDER=vertex.)";
  const rows = [
    { ok: integ.ai_ready, name: aiName, hint: aiHint },
    { ok: integ.gmail, name: "Gmail", hint: integ.gmail_client_configured ? "Authorized. Run `make gmail-auth` again if sends fail (token expires ~7 days on a Testing consent screen)." : "Add secrets/google_client_secret.json (Desktop OAuth client), then run `make gmail-auth`." },
    { ok: integ.calendar, name: "Google Calendar", hint: integ.calendar ? "Connected — Reply Studio can propose free slots and send calendar invites." : "Re-run `make gmail-auth` to grant calendar access (enables scheduling)." },
    { ok: integ.hunter, name: "Hunter.io", hint: "Optional — set HUNTER_API_KEY for better email discovery (25 free/mo)." },
    { ok: integ.github, name: "GitHub token", hint: "Optional — set GITHUB_TOKEN to raise the API limit for contact discovery." },
  ];
  return (
    <Card title="Integrations" desc="Local credentials live in .env / secrets — never in the database.">
      <div className="space-y-2.5">
        {rows.map((r) => (
          <div key={r.name} className="flex items-start gap-3 rounded-[10px] bg-[var(--color-surface)]/50 p-3">
            <span className="mt-1"><StatusDot color={r.ok ? "var(--color-st-offer)" : "var(--color-faint)"} /></span>
            <div className="min-w-0 flex-1">
              <div className="text-[13.5px] font-medium">{r.name} <span className="text-[11px] font-normal text-[var(--color-muted)]">· {r.ok ? "connected" : "not configured"}</span></div>
              <div className="text-[12px] text-[var(--color-muted)] mt-0.5 leading-relaxed">{r.hint}</div>
            </div>
          </div>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2 text-[11.5px] text-[var(--color-muted)]">
        <span className="label !normal-case !tracking-normal">Models</span>
        <span className="chip">fast · {integ.models.cheap}</span>
        <span className="chip">smart · {integ.models.smart}</span>
      </div>
    </Card>
  );
}

function ProfileView({ profile, onSaved }: { profile: Profile; onSaved: (p: Profile) => void }) {
  const [p, setP] = useState(profile);
  const save = async () => { const saved = await api.put<Profile>("/profile", p); onSaved(saved); toast("Profile saved"); };
  const field = (k: keyof Profile, label: string) => (
    <div><div className="label mb-1">{label}</div><input className="input" value={String(p[k] ?? "")} onChange={(e) => setP({ ...p, [k]: e.target.value })} /></div>
  );
  return (
    <Card title="Profile" desc="Drives AI personalization — keep the summary sharp.">
      <div className="grid grid-cols-2 gap-3">
        {field("name", "Name")}{field("email", "Send-from email")}
        {field("github", "GitHub handle")}{field("portfolio", "Portfolio")}
        {field("linkedin", "LinkedIn")}{field("role", "Target role")}
      </div>
      <div className="mt-3"><div className="label mb-1">Summary</div><textarea className="input min-h-[80px]" value={p.summary} onChange={(e) => setP({ ...p, summary: e.target.value })} /></div>
      <div className="mt-3"><div className="label mb-1">Résumé text (for scoring)</div><textarea className="input min-h-[100px]" value={p.resume_text} onChange={(e) => setP({ ...p, resume_text: e.target.value })} /></div>
      <button className="btn btn-primary mt-4" onClick={save}>Save profile</button>
    </Card>
  );
}

function ResumeView() {
  const [rm, setRm] = useState<ResumeMaster | null>(null);
  const [text, setText] = useState("");
  useEffect(() => { api.get<ResumeMaster>("/resume").then((r) => { setRm(r); setText(r.raw_text); }); }, []);
  const save = async () => { const r = await api.put<ResumeMaster>("/resume", { raw_text: text }); setRm(r); toast("Résumé saved"); };
  if (!rm) return null;
  return (
    <Card title="Master résumé" desc="The single source of truth for tailoring every application and match score. Keep it complete and current.">
      <textarea className="input min-h-[260px] font-mono !text-[12px] leading-relaxed" value={text} onChange={(e) => setText(e.target.value)} spellCheck={false} />
      <div className="mt-2 flex items-center justify-between">
        <span className="text-[11.5px] text-[var(--color-muted)]">{text.length.toLocaleString()} characters · Markdown</span>
        <div className="flex gap-2">
          <a className="btn" href="/api/resume.pdf" target="_blank" rel="noreferrer">Download PDF</a>
          <button className="btn btn-primary" onClick={save}>Save résumé</button>
        </div>
      </div>
    </Card>
  );
}

const SOURCE_PRESETS: { kind: string; label: string; config: Record<string, unknown> }[] = [
  { kind: "yc", label: "YC · W26 dev tools/AI", config: { batch: "W26", tags: ["B2B", "Developer Tools", "AI"], limit: 40 } },
  { kind: "hn_hiring", label: "HN Who is Hiring · intern", config: { keywords: ["intern", "new grad", "backend"], limit: 40 } },
  { kind: "greenhouse", label: "Greenhouse boards", config: { boards: [], keywords: ["intern", "software", "new grad"] } },
  { kind: "lever", label: "Lever boards", config: { boards: [], keywords: ["intern", "software", "new grad"] } },
  { kind: "ashby", label: "Ashby boards", config: { boards: [], keywords: ["intern", "software", "new grad"] } },
];

function SourcesView({ sources, reload }: { sources: DiscoverySource[]; reload: () => void }) {
  const [adding, setAdding] = useState(false);
  const addPreset = async (preset: typeof SOURCE_PRESETS[number]) => {
    await api.post("/sources", preset); setAdding(false); reload(); toast(`Added ${preset.label}`);
  };
  const toggle = async (s: DiscoverySource) => { await api.put(`/sources/${s.id}`, { enabled: !s.enabled }); reload(); };
  const saveConfig = async (s: DiscoverySource, raw: string) => {
    try { const config = JSON.parse(raw); await api.put(`/sources/${s.id}`, { config }); toast("Source updated"); reload(); }
    catch { toast("Invalid JSON config", "err"); }
  };
  const del = async (s: DiscoverySource) => { await api.del(`/sources/${s.id}`); reload(); };

  return (
    <Card title="Discovery sources" desc="Where the Discover engine pulls new companies & jobs from.">
      <div className="space-y-2.5">
        {sources.length === 0 && <div className="text-[13px] text-[var(--color-muted)]">No sources yet — add one to enable discovery.</div>}
        {sources.map((s) => (
          <div key={s.id} className="rounded-[10px] border p-3">
            <div className="flex items-center gap-2.5">
              <button onClick={() => toggle(s)}><StatusDot color={s.enabled ? "var(--color-st-offer)" : "var(--color-faint)"} /></button>
              <span className="text-[13.5px] font-medium">{s.label}</span>
              <span className="chip">{s.kind}</span>
              <button className="btn-ghost btn !p-1.5 ml-auto text-[var(--color-faint)]" onClick={() => del(s)}><IconX width={14} height={14} /></button>
            </div>
            <textarea className="input mt-2.5 font-mono !text-[11.5px] min-h-[58px]" defaultValue={JSON.stringify(s.config)}
              onBlur={(e) => saveConfig(s, e.target.value)} spellCheck={false} />
          </div>
        ))}
      </div>
      {adding ? (
        <div className="mt-3 grid sm:grid-cols-2 gap-2">
          {SOURCE_PRESETS.map((p) => (
            <button key={p.label} className="btn justify-start" onClick={() => addPreset(p)}>{p.label}</button>
          ))}
          <button className="btn btn-ghost" onClick={() => setAdding(false)}>Cancel</button>
        </div>
      ) : (
        <button className="btn mt-3" onClick={() => setAdding(true)}><IconPlus width={15} height={15} /> Add source</button>
      )}
    </Card>
  );
}

function BehaviorView({ settings, onChange }: { settings: Record<string, unknown>; onChange: () => void }) {
  const update = async (key: string, value: unknown) => { await api.put("/settings", { [key]: value }); toast("Saved"); onChange(); };
  return (
    <Card title="Behavior">
      <div className="space-y-3">
        <Toggle label="Auto-send follow-ups" desc="When on, due follow-ups send automatically. When off, they appear in Today for one-click sending."
          value={!!settings.auto_send} onChange={(v) => update("auto_send", v)} />
        <div className="flex items-center justify-between gap-4">
          <div><div className="text-[13.5px] font-medium">Daily send cap</div><div className="text-[12px] text-[var(--color-muted)]">Max cold/follow-up emails per day. Protects Gmail deliverability.</div></div>
          <input type="number" className="input !w-20" defaultValue={Number(settings.daily_send_cap ?? 30)} onBlur={(e) => update("daily_send_cap", Number(e.target.value))} />
        </div>
        <div className="flex items-center justify-between gap-4">
          <div><div className="text-[13.5px] font-medium">Daily touch target</div><div className="text-[12px] text-[var(--color-muted)]">Goal that drives your streak on the Today page.</div></div>
          <input type="number" className="input !w-20" defaultValue={Number(settings.daily_target ?? 10)} onBlur={(e) => update("daily_target", Number(e.target.value))} />
        </div>
        <div className="flex items-center justify-between gap-4">
          <div><div className="text-[13.5px] font-medium">Follow-up cadence (days)</div><div className="text-[12px] text-[var(--color-muted)]">Comma-separated steps after a send; the last is a break-up note.</div></div>
          <input className="input !w-28" defaultValue={(Array.isArray(settings.follow_up_cadence) ? settings.follow_up_cadence : [3, 7, 14]).join(", ")}
            onBlur={(e) => update("follow_up_cadence", e.target.value.split(",").map((x) => parseInt(x.trim(), 10)).filter((n) => !isNaN(n)))} />
        </div>
        <div className="flex items-center justify-between gap-4">
          <div><div className="text-[13.5px] font-medium">Gmail poll interval</div><div className="text-[12px] text-[var(--color-muted)]">Minutes between reply checks (restart to apply).</div></div>
          <input type="number" className="input !w-20" defaultValue={Number(settings.gmail_poll_minutes ?? 3)} onBlur={(e) => update("gmail_poll_minutes", Number(e.target.value))} />
        </div>
        <div>
          <div className="text-[13.5px] font-medium">Availability</div>
          <div className="text-[12px] text-[var(--color-muted)] mb-1.5">Used when Reply Studio proposes call times. e.g. &quot;Tue/Thu afternoons CT, weekday evenings.&quot;</div>
          <input className="input" defaultValue={String(settings.availability ?? "")} onBlur={(e) => update("availability", e.target.value)} />
        </div>
      </div>
    </Card>
  );
}

function Toggle({ label, desc, value, onChange }: { label: string; desc: string; value: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="flex items-center justify-between gap-4">
      <div><div className="text-[13.5px] font-medium">{label}</div><div className="text-[12px] text-[var(--color-muted)] leading-snug">{desc}</div></div>
      <button onClick={() => onChange(!value)} className="relative h-6 w-11 shrink-0 rounded-full transition-colors" style={{ background: value ? "var(--color-accent)" : "var(--color-border-strong)" }}>
        <span className="absolute top-0.5 h-5 w-5 rounded-full bg-white transition-all" style={{ left: value ? 22 : 2 }} />
      </button>
    </div>
  );
}
