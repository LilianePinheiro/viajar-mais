"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { brl, brl2, CABINS, day, duration, longDay, num, pct, stops, when } from "@/lib/format";
import type { Offer } from "@/lib/types";
import { Fail } from "./ui";

const VERDICT = { miles: "Emita com milhas", cash: "Pague em dinheiro", even: "Tanto faz", insufficient: "Faltam dados" };

function saving(o: Offer): string | null {
  if (o.savings_pct == null) return null;
  const [than, equal] = o.kind === "award" ? ["que em dinheiro", "igual ao preço em dinheiro"] : ["que a referência", "igual à referência"];
  if (Math.abs(o.savings_pct) < 1) return equal;
  return `${pct(o.savings_pct)} ${o.savings_pct > 0 ? "mais barato" : "mais caro"} ${than}`;
}

export default function OfferRow({ o }: { o: Offer }) {
  const [open, setOpen] = useState(false);
  const s = saving(o);
  return (
    <li className={`offer ${o.kind}`}>
      <button className="offerhead" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span className="route"><b>{o.origin.code}</b><i aria-label="para" /><b>{o.destination.code}</b></span>
        <span className="where"><strong>{o.destination.city}</strong>
          <small>{o.origin.city}, {day(o.depart_date)}{o.return_date ? ` a ${day(o.return_date)}` : ", só ida"}</small></span>
        <span className="how"><span>{o.airlines.map((a) => a.name).slice(0, 2).join(" + ") || "Companhia não informada"}</span>
          <small>{[stops(o.stops), duration(o.duration_min)].filter(Boolean).join(", ")}</small></span>
        <span className="price">
          {o.kind === "cash" ? <strong>{brl(o.total_brl)}</strong>
            : <strong>{num(o.total_miles)} <em>milhas</em></strong>}
          <small>{o.kind === "award" ? `${o.program_name} + ${o.total_taxes_brl == null ? "taxa não informada" : brl(o.total_taxes_brl)}`
            : o.passengers > 1 ? `${brl(o.price_brl)} por pessoa` : "por pessoa"}</small></span>
        <span className="tags">
          <span className={`tag ${o.confirmed ? "live" : "cached"}`}>{o.status_label}</span>
          {s && <span className={(o.savings_pct ?? 0) > 5 ? "good" : "plain"}>{s}</span>}
        </span>
        {o.score && <span className="score" title={`Nota calculada com ${o.score.completeness}% dos critérios`}>{Math.round(o.score.total)}</span>}
      </button>
      {open && <Detail o={o} />}
    </li>
  );
}

type Trips = { trips: { flights: string; departs_at: string; miles: number; taxes: number | null; taxes_currency: string; seats: number | null; stops: number }[]; links: { label: string; url: string }[] };

function Detail({ o }: { o: Offer }) {
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [trips, setTrips] = useState<Trips | null>(null);
  const v = o.valuation;
  const run = async (f: () => Promise<void>) => {
    setBusy(true); setErr(null); setMsg(null);
    try { await f(); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  const confirm = () => run(async () => {
    const r = await api<{ message: string; live_brl?: number }>(`/offers/${o.id}/confirm`, "POST", { passengers: o.passengers });
    setMsg(r.message + (r.live_brl ? ` Menor preço ao vivo: ${brl2(r.live_brl)} por pessoa.` : ""));
  });
  return (
    <div className="detail">
      <dl>
        <div><dt>Ida</dt><dd>{longDay(o.depart_date)}</dd></div>
        {o.return_date && <div><dt>Volta</dt><dd>{longDay(o.return_date)}</dd></div>}
        <div><dt>Classe</dt><dd>{CABINS[o.cabin]}</dd></div>
        {o.kind === "cash" && <div><dt>Por pessoa</dt><dd>{brl2(o.price_brl)}{o.currency && o.currency !== "BRL" && o.price != null ? ` (${o.currency} ${num(o.price)})` : ""}</dd></div>}
        {o.kind === "award" && <><div><dt>Milhas por pessoa</dt><dd>{num(o.miles)}</dd></div><div><dt>Taxas por pessoa</dt><dd>{brl2(o.taxes_brl)}</dd></div></>}
        <div><dt>Bagagem</dt><dd>{o.baggage ?? "não informada"}</dd></div>
        {o.seats && <div><dt>Assentos</dt><dd>{o.seats}</dd></div>}
        {o.reference && <div><dt>Referência</dt><dd>{o.kind === "cash" ? brl(o.reference.value) : `${num(o.reference.value)} milhas`}, {o.reference.text}</dd></div>}
        <div><dt>Fonte</dt><dd>{o.source_label}, consultada em {when(o.fetched_at)}{o.observed_at ? `; preço visto em ${o.source === "travelpayouts" ? day(o.observed_at) : when(o.observed_at)}` : ""}</dd></div>
      </dl>
      {v && <div className="value">
        <h4>{VERDICT[v.verdict]}</h4>
        {v.verdict === "insufficient" ? <p>Para comparar falta: {v.missing?.join(", ")}.</p> :
          <p>Em dinheiro custa {brl(v.cash_brl)}{v.cash_exact_date ? "" : " (data próxima, até 3 dias)"}. Suas milhas valem {brl(v.effective_brl)} com taxas,
            {(v.savings_brl ?? 0) >= 0 ? ` ${brl(v.savings_brl)} a menos` : ` ${brl(Math.abs(v.savings_brl!))} a mais`} por pessoa.</p>}
        <dl>
          {v.value_per_k != null && <div><dt>Este resgate rende</dt><dd>{brl2(v.value_per_k)} por milheiro</dd></div>}
          {v.opportunity_per_k != null && <div><dt>Seu milheiro vale</dt><dd>{brl2(v.opportunity_per_k)} (premissa em Milhas)</dd></div>}
          {v.acquisition_brl != null && <div><dt>Se comprar as milhas</dt><dd>{brl(v.acquisition_brl)} com taxas</dd></div>}
        </dl>
        {v.transfer && <p>Com {v.transfer.bonus_pct}% de bônus da {v.transfer.from}, bastam {num(v.transfer.points)} pontos
          {v.transfer.cost_brl != null && ` (${brl(v.transfer.cost_brl)} com taxas)`}. {v.transfer.warning}</p>}
      </div>}
      {o.score && <div className="parts"><h4>Nota {o.score.total.toLocaleString("pt-BR")}</h4>
        {o.score.components.filter((c) => c.weight > 0).map((c) => (
          <div key={c.key}><span>{c.label}</span><span className="bar"><i style={{ width: `${c.value ?? 0}%` }} /></span><span>{c.value ?? "sem dado"}</span></div>))}
      </div>}
      <div className="actions">
        {o.kind === "cash" && o.id && !o.confirmed && <button onClick={confirm} disabled={busy}>{busy ? "Confirmando…" : "Confirmar ao vivo"}</button>}
        {o.kind === "award" && o.source_ref && <button disabled={busy} onClick={() => run(async () => {
          setTrips(await api<Trips>(`/awards/${encodeURIComponent(o.source_ref!.split(",")[0])}?cabin=${o.cabin}`));
        })}>{busy ? "Buscando…" : "Ver voos e link de emissão"}</button>}
        <a className="btn" href={o.verify_link} target="_blank" rel="noopener noreferrer">Conferir no Google Flights</a>
        {o.link && <a className="btn" href={o.link} target="_blank" rel="noopener noreferrer">Ver na fonte (pode abrir em inglês)</a>}
        {o.program_url && <a className="btn" href={o.program_url} target="_blank" rel="noopener noreferrer">Site do programa</a>}
      </div>
      {msg && <p role="status">{msg}</p>}{err && <Fail>{err}</Fail>}
      {trips && <div>{trips.trips.length ? <ul className="plainlist">{trips.trips.map((t, i) => (
        <li key={i}>{t.flights}: {num(t.miles)} milhas + {t.taxes == null ? "taxa não informada" : `${t.taxes_currency} ${num(t.taxes)}`}, {stops(t.stops)}{t.seats ? `, ${t.seats} assentos` : ""}</li>))}</ul>
        : <p>A fonte não detalhou os voos desta emissão.</p>}
        <div className="actions">{trips.links.map((l) => <a className="btn" key={l.url} href={l.url} target="_blank" rel="noopener noreferrer">{l.label}</a>)}</div>
        {o.return_date && <p className="note">Estes são os voos da ida. A volta é emitida separadamente.</p>}</div>}
      {o.kind === "cash" && o.partner_programs.length > 0 && <p className="note">Programas que costumam emitir voos desta companhia: {o.partner_programs.join(", ")}. Lista indicativa, confirme no programa.</p>}
      {!o.confirmed && <p className="note">Dado em cache: o preço pode ter mudado. Só compre depois de conferir no site da companhia.</p>}
    </div>
  );
}

export function OfferList({ items, empty }: { items: Offer[]; empty: React.ReactNode }) {
  return items.length ? <ul className="offers">{items.map((o) => <OfferRow key={o.key} o={o} />)}</ul> : <>{empty}</>;
}
