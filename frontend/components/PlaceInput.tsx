"use client";
import { useEffect, useId, useRef, useState } from "react";
import { api } from "@/lib/api";

export type Pick = { code: string; label: string; airports: string[] };
type Hit = Pick & { type: string; detail: string };

export const RIO: Pick = { code: "RIO", label: "Rio de Janeiro", airports: ["GIG", "SDU"] };
export const SAO: Pick = { code: "SAO", label: "São Paulo", airports: ["GRU", "CGH", "VCP"] };
export const codes = (p: Pick[]) => [...new Set(p.flatMap((x) => x.airports))].slice(0, 20);

export default function PlaceInput({ label, value, onChange, placeholder, single }: {
  label: string; value: Pick[]; onChange: (v: Pick[]) => void; placeholder?: string; single?: boolean;
}) {
  const id = useId();
  const [text, setText] = useState("");
  const [hits, setHits] = useState<Hit[]>([]);
  const [at, setAt] = useState(0);
  const [none, setNone] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    setNone(false);
    if (text.trim().length < 2) { setHits([]); return; }
    let live = true;
    const t = setTimeout(() => api<Hit[]>(`/places?q=${encodeURIComponent(text.trim())}`).then((h) => {
      if (live) { setHits(h); setAt(0); setNone(!h.length); }
    }, () => {}), 180);
    return () => { live = false; clearTimeout(t); };
  }, [text]);
  const add = (h: Hit) => {
    const p = { code: h.code, label: h.label, airports: h.airports };
    onChange(single ? [p] : [...value.filter((v) => v.code !== h.code), p]);
    setText(""); setHits([]); input.current?.focus();
  };
  return (
    <div className="field place">
      <label htmlFor={id}><span>{label}</span></label>
      <div className="chips">
        {value.map((v) => <button type="button" key={v.code} className="chip" aria-label={`Remover ${v.label}`}
          onClick={() => onChange(value.filter((x) => x.code !== v.code))}>{v.label}<b aria-hidden>×</b></button>)}
        <input id={id} ref={input} value={text} autoComplete="off" role="combobox" aria-expanded={hits.length > 0}
          aria-controls={`${id}l`} aria-activedescendant={hits.length ? `${id}-${at}` : undefined}
          placeholder={value.length ? (single ? "" : "Adicionar") : placeholder ?? "Cidade, país ou código"}
          onChange={(e) => setText(e.target.value)} onBlur={() => setTimeout(() => setHits([]), 150)}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") { e.preventDefault(); setAt((a) => Math.min(a + 1, hits.length - 1)); }
            else if (e.key === "ArrowUp") { e.preventDefault(); setAt((a) => Math.max(a - 1, 0)); }
            else if (e.key === "Enter" && (hits.length || text)) { e.preventDefault(); if (hits[at]) add(hits[at]); }
            else if (e.key === "Escape") setHits([]);
            else if (e.key === "Backspace" && !text && value.length) onChange(value.slice(0, -1));
          }} />
      </div>
      {hits.length > 0 && <ul className="hits" role="listbox" id={`${id}l`}>{hits.map((h, i) => (
        <li key={h.type + h.code} id={`${id}-${i}`} role="option" aria-selected={i === at}
          onMouseDown={(e) => { e.preventDefault(); add(h); }}><strong>{h.label}</strong><small>{h.detail}</small></li>))}</ul>}
      {none && <small>Nenhum aeroporto encontrado. Tente o código de três letras.</small>}
    </div>
  );
}
