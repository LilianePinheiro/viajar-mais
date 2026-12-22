"use client";
import Link from "next/link";
import type { Coverage as C } from "@/lib/types";
import { when } from "@/lib/format";

export const Loading = ({ children = "Carregando" }: { children?: React.ReactNode }) => <p className="loading" role="status">{children}…</p>;
export const Fail = ({ children }: { children: React.ReactNode }) => <p className="fail" role="alert">{children}</p>;
export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return <div className="empty"><strong>{title}</strong>{children && <p>{children}</p>}</div>;
}
export function Section({ title, note, children, action }: { title: string; note?: string; children: React.ReactNode; action?: React.ReactNode }) {
  return <section><div className="sechead"><h2>{title}</h2>{action}</div>{note && <p className="note">{note}</p>}{children}</section>;
}
export function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return <label className="field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>;
}
export function Tabs<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: [T, string][] }) {
  return <div className="tabs">{options.map(([v, t]) => (
    <button key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)}>{t}</button>))}</div>;
}

const ST: Record<string, string> = { ok: "consultada agora", reused: "consulta recente reaproveitada", error: "falhou", not_configured: "sem chave", skipped: "não se aplica" };
export function Coverage({ items, warning }: { items: C[]; warning: string }) {
  return (
    <details className="coverage" open={!items.some((c) => c.status === "ok" || c.status === "reused")}>
      <summary>{warning}</summary>
      <ul>{items.map((c) => (
        <li key={c.source}><strong>{c.label}</strong>: {ST[c.status] ?? c.status}
          {(c.status === "ok" || c.status === "reused") && `, ${c.count} ofertas, ${when(c.checked_at)}`}
          {c.notes.map((n, i) => <div key={i} className="note">{n}</div>)}
          {c.status === "not_configured" && <Link href="/fontes">Como configurar</Link>}
        </li>))}</ul>
    </details>
  );
}
