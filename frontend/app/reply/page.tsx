"use client";
import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../lib/api";
import type { Reply } from "../lib/types";
import { PageHeader, Loading, Empty } from "../components/Shell";
import { toast } from "../components/Toast";
import { IconCheck, IconClock, IconExternal, IconRefresh, IconSpark, IconSpinner } from "../components/Icons";

type Option = { label: string; subject: string; body: string };

export default function ReplyPage() {
  const [replies, setReplies] = useState<Reply[] | null>(null);
  const [sel, setSel] = useState<number | null>(null);
  const [options, setOptions] = useState<Option[]>([]);
  const [busy, setBusy] = useState(false);
  const [polling, setPolling] = useState(false);
  const [slots, setSlots] = useState<{ start: string; end: string; label: string }[] | null>(null);
  const [scheduling, setScheduling] = useState(false);
  const [invite, setInvite] = useState<{ htmlLink: string; meet: string } | null>(null);

  const load = useCallback(async () => {
    const r = await api.get<Reply[]>("/replies");
    setReplies(r);
    if (sel == null && r.length) setSel(r[0].id);
  }, [sel]);
  useEffect(() => { load(); }, [load]);

  const poll = async () => {
    setPolling(true);
    try {
      const { job_id } = await api.post<{ job_id: number }>("/replies/poll");
      const es = new EventSource(`/api/jobs/${job_id}/stream`);
      es.onmessage = (e) => {
        const d = JSON.parse(e.data);
        if (d.status === "done" || d.status === "error") {
          es.close(); setPolling(false);
          const n = (d.result?.new_replies as number) ?? 0;
          toast(d.status === "error" ? "Gmail not connected — see Settings" : `Polled Gmail — ${n} new`, d.status === "error" ? "err" : "ok");
          load();
        }
      };
      es.onerror = () => { es.close(); setPolling(false); };
    } catch { setPolling(false); }
  };

  const selectReply = async (r: Reply) => {
    setSel(r.id); setOptions([]);
    if (!r.intent || r.intent === "") {
      try { await api.post(`/replies/${r.id}/classify`); load(); } catch { /* ignore */ }
    }
  };

  const draftReplies = async (id: number) => {
    setBusy(true); setOptions([]);
    try { const { options } = await api.post<{ options: Option[] }>(`/replies/${id}/draft-reply`); setOptions(options); }
    catch (e) { toast((e as Error).message, "err"); }
    setBusy(false);
  };

  const loadSlots = async () => {
    setScheduling(true); setInvite(null);
    try { const d = await api.get<{ slots: typeof slots }>("/calendar/slots"); setSlots(d.slots); }
    catch (e) { toast(e instanceof ApiError && e.status === 409 ? "Re-run make gmail-auth to enable Calendar" : (e as Error).message, "err"); }
    setScheduling(false);
  };

  const sendInvite = async (slot: { start: string; end: string }, reply: Reply) => {
    const emailMatch = reply.from_email.match(/<([^>]+)>/);
    const attendee = emailMatch ? emailMatch[1] : reply.from_email;
    setBusy(true);
    try {
      const co = reply.company_id;
      const res = await api.post<{ htmlLink: string; meet: string }>("/calendar/event", {
        summary: "Intro call", start: slot.start, end: slot.end, attendee_email: attendee,
        description: `Intro call scheduled via Career OS${co ? "" : ""}.`,
      });
      setInvite(res); setSlots(null);
      toast("Calendar invite sent");
    } catch (e) { toast((e as Error).message, "err"); }
    setBusy(false);
  };

  const markHandled = async (id: number) => {
    await api.post(`/replies/${id}/handle`);
    toast("Marked handled");
    setSel(null); setOptions([]);
    load();
  };

  if (!replies) return <Loading />;
  const current = replies.find((r) => r.id === sel);

  return (
    <div>
      <PageHeader title="Reply Studio" kicker="Handle incoming replies">
        <button className="btn" onClick={poll} disabled={polling}>
          {polling ? <IconSpinner width={15} height={15} /> : <IconRefresh width={15} height={15} />} Poll Gmail
        </button>
      </PageHeader>

      {replies.length === 0 ? (
        <Empty title="No replies yet" hint="When founders reply to your outreach, Career OS detects it from Gmail and surfaces it here so you can respond fast. Hit Poll Gmail to check now." />
      ) : (
        <div className="grid grid-cols-[300px_1fr] gap-0 h-[calc(100vh-89px)]">
          <div className="border-r overflow-y-auto">
            {replies.map((r) => (
              <button key={r.id} onClick={() => selectReply(r)}
                className={`w-full border-b px-4 py-3 text-left transition-colors ${sel === r.id ? "bg-[var(--color-accent-soft)]" : "hover:bg-[var(--color-surface)]"}`}>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[13px] font-medium truncate">{r.from_email.replace(/<.*>/, "").trim() || r.from_email}</span>
                  {r.sentiment && <span className="chip !text-[10px] !py-0.5" style={{ color: r.sentiment === "interested" ? "var(--color-st-offer)" : r.sentiment === "decline" ? "var(--color-st-pass)" : "var(--color-faint)" }}>{r.sentiment}</span>}
                </div>
                <div className="text-[12px] text-[var(--color-muted)] truncate mt-0.5">{r.subject}</div>
                <div className="text-[11.5px] text-[var(--color-faint)] line-clamp-2 mt-0.5">{r.snippet}</div>
                {!r.is_handled && <span className="mt-1 inline-block h-1.5 w-1.5 rounded-full bg-[var(--color-accent)]" />}
              </button>
            ))}
          </div>

          <div className="overflow-y-auto p-7">
            {current ? (
              <>
                <div className="card p-4">
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-[13px] text-[var(--color-muted)]">From <span className="text-[var(--color-ink)]">{current.from_email}</span></div>
                    {current.intent && current.intent !== "neutral" && (
                      <span className="chip" style={{ color: "var(--color-accent-ink)", borderColor: "var(--color-accent)", background: "var(--color-accent-soft)" }}>{current.intent}</span>
                    )}
                  </div>
                  <div className="text-[15px] font-medium mt-0.5">{current.subject}</div>
                  <p className="mt-3 whitespace-pre-wrap text-[13px] leading-relaxed text-[var(--color-ink-soft)]">{current.body || current.snippet}</p>
                </div>

                <div className="mt-4 flex gap-2">
                  <button className="btn btn-primary" onClick={() => draftReplies(current.id)} disabled={busy}>
                    {busy ? <IconSpinner width={15} height={15} /> : <IconSpark width={15} height={15} />} Draft replies
                  </button>
                  <button className="btn" onClick={() => markHandled(current.id)}><IconCheck width={15} height={15} /> Mark handled</button>
                  <button className={`btn ${current.intent === "schedule" ? "btn-primary" : ""}`} onClick={loadSlots} disabled={scheduling}>
                    {scheduling ? <IconSpinner width={15} height={15} /> : <IconClock width={15} height={15} />} Propose times
                  </button>
                </div>

                {slots && (
                  <div className="card animate-in p-4 mt-4">
                    <div className="label mb-2">Pick a free slot — sends a calendar invite to {current.from_email.replace(/.*<|>.*/g, "") || current.from_email}</div>
                    {slots.length === 0 ? <div className="text-[13px] text-[var(--color-muted)]">No open slots in the next week.</div> : (
                      <div className="flex flex-wrap gap-2">
                        {slots.map((s) => (
                          <button key={s.start} className="btn !py-1.5" onClick={() => sendInvite(s, current)} disabled={busy}>{s.label}</button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
                {invite && (
                  <div className="card animate-in p-4 mt-4 flex items-center gap-3">
                    <IconCheck width={18} height={18} className="text-[var(--color-st-offer)]" />
                    <div className="flex-1 text-[13px]">Invite sent.{invite.meet && <> Meet: <a href={invite.meet} target="_blank" rel="noreferrer" className="text-[var(--color-accent)] underline">{invite.meet.replace("https://", "")}</a></>}</div>
                    {invite.htmlLink && <a href={invite.htmlLink} target="_blank" rel="noreferrer" className="btn !py-1.5"><IconExternal width={14} height={14} /> View</a>}
                  </div>
                )}

                <div className="mt-5 flex flex-col gap-3">
                  {options.map((o, i) => (
                    <div key={i} className="card animate-in p-4">
                      <div className="flex items-center justify-between">
                        <span className="text-[12px] font-semibold uppercase tracking-wide text-[var(--color-accent-ink)]">{o.label}</span>
                        <button className="btn !py-1 !px-2.5 text-[12px]" onClick={() => { navigator.clipboard.writeText(`Subject: ${o.subject}\n\n${o.body}`); toast("Copied"); }}>Copy</button>
                      </div>
                      <div className="text-[13px] font-medium mt-2">{o.subject}</div>
                      <p className="mt-1.5 whitespace-pre-wrap text-[12.5px] leading-relaxed text-[var(--color-ink-soft)]">{o.body}</p>
                    </div>
                  ))}
                </div>
              </>
            ) : <div className="text-[var(--color-muted)] text-sm">Select a reply.</div>}
          </div>
        </div>
      )}
    </div>
  );
}
