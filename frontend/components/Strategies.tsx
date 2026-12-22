"use client";
import { brl, duration, longDay } from "@/lib/format";
import type { Coverage as C, Offer } from "@/lib/types";
import { Coverage, Empty } from "./ui";

type S = {
  offer: Offer; lines: { label: string; amount_brl: number; kind: "fare" | "estimate"; detail: string | null }[]; risks: string[];
  extra_minutes: number; missing: string[]; complete: boolean; total_brl: number | null; estimated_brl: number; savings_brl?: number; savings_pct?: number;
};
export type StrategyResult = { baseline: S | null; strategies: S[]; coverage: C[]; warning: string };

function Card({ s, base }: { s: S; base?: boolean }) {
  const o = s.offer, gain = s.savings_brl ?? 0;
  return <article className={`strategy${base ? " base" : ""}`}>
    <header><h3>{o.origin.city} ({o.origin.code}) para {o.destination.city} ({o.destination.code})</h3>
      <div className="total"><strong>{s.complete ? brl(s.total_brl) : "Incompleto"}</strong>
        {base ? <small>saindo de casa</small> : s.complete && s.savings_brl != null && <small className={gain > 0 ? "good" : ""}>{gain > 0 ? `economiza ${brl(gain)}` : `${brl(-gain)} mais caro`}</small>}</div></header>
    <p className="note">{longDay(o.depart_date)}{o.return_date && ` a ${longDay(o.return_date)}`}, {o.passengers} {o.passengers > 1 ? "pessoas" : "pessoa"}{s.extra_minutes > 0 && `, cerca de ${duration(s.extra_minutes)} a mais por sentido`}</p>
    <ul className="lines">{s.lines.map((l, i) => <li key={i}><span>{l.label}{l.detail && <small>{l.detail}</small>}</span><span>{brl(l.amount_brl)}<small>{l.kind === "fare" ? "preço de fonte" : "estimativa"}</small></span></li>)}</ul>
    {s.missing.length > 0 && <p className="fail">Falta o preço de: {s.missing.join(", ")}. Por isso não há total.</p>}
    {s.risks.map((r) => <p className="risk" key={r}>{r}</p>)}
    <div className="actions"><a className="btn" href={o.verify_link} target="_blank" rel="noopener noreferrer">Conferir no Google Flights</a>
      {o.link && <a className="btn" href={o.link} target="_blank" rel="noopener noreferrer">Ver na fonte (pode abrir em inglês)</a>}</div>
  </article>;
}

export default function Strategies({ r }: { r: StrategyResult }) {
  return <div aria-live="polite">
    <Coverage items={r.coverage} warning={r.warning} />
    {r.baseline ? <><h2>Sua rota</h2><Card s={r.baseline} base /></> : <Empty title="Sem preço para a rota original">As alternativas aparecem sem comparação.</Empty>}
    <h2>Alternativas, pelo custo total</h2>
    {r.strategies.length ? <div className="strategies">{r.strategies.map((s) => <Card key={s.offer.key} s={s} />)}</div> : <Empty title="Nenhuma alternativa encontrada" />}
  </div>;
}
