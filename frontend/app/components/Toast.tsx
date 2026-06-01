"use client";
import { useEffect, useState } from "react";
import { IconCheck, IconX } from "./Icons";

type Toast = { id: number; msg: string; kind: "ok" | "err" };
let counter = 0;
const listeners = new Set<(t: Toast[]) => void>();
let toasts: Toast[] = [];

function emit() {
  listeners.forEach((l) => l([...toasts]));
}

export function toast(msg: string, kind: "ok" | "err" = "ok") {
  const t = { id: ++counter, msg, kind };
  toasts = [...toasts, t];
  emit();
  setTimeout(() => {
    toasts = toasts.filter((x) => x.id !== t.id);
    emit();
  }, 4200);
}

export function Toaster() {
  const [items, setItems] = useState<Toast[]>([]);
  useEffect(() => {
    listeners.add(setItems);
    return () => {
      listeners.delete(setItems);
    };
  }, []);
  return (
    <div className="fixed bottom-5 right-5 z-50 flex flex-col gap-2">
      {items.map((t) => (
        <div key={t.id}
          className="animate-in flex items-center gap-2.5 rounded-[10px] border bg-[var(--color-card)] px-3.5 py-2.5 text-[13px] shadow-sm"
          style={{ borderColor: t.kind === "err" ? "var(--color-st-pass)" : "var(--color-border-strong)" }}>
          <span className={`inline-flex h-5 w-5 items-center justify-center rounded-full text-white ${t.kind === "err" ? "bg-[var(--color-st-pass)]" : "bg-[var(--color-st-offer)]"}`}>
            {t.kind === "err" ? <IconX width={12} height={12} /> : <IconCheck width={12} height={12} />}
          </span>
          <span className="max-w-[320px]">{t.msg}</span>
        </div>
      ))}
    </div>
  );
}
