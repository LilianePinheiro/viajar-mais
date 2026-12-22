"use client";
import { useState } from "react";
import { OfferList } from "@/components/OfferRow";
import PlaceInput, { codes, type Pick, RIO } from "@/components/PlaceInput";
import Ranked from "@/components/Ranked";
import SearchForm, { initial, toBody } from "@/components/SearchForm";
import { usePax } from "@/components/Shell";
import Strategies, { type StrategyResult } from "@/components/Strategies";
import { Coverage, Empty, Fail, Field, Tabs } from "@/components/ui";
import { api } from "@/lib/api";
import { brl, CABINS, duration, num, plusDays, stops } from "@/lib/format";
import type { Coverage as C, Offer, Rankings } from "@/lib/types";

type Res = { rankings: Rankings; total: number; coverage: C[]; warning: string };
type Tab = "search" | "alt" | "multi";

export default function Busca() {
  const [tab, setTab] = useState<Tab>("search");
  return <>
    <h1>Busca global</h1>
    <Tabs value={tab} onChange={setTab} options={[["search", "Destino ou descoberta"], ["alt", "Origens alternativas"], ["multi", "Vários destinos"]]} />
    {tab === "search" ? <Simple /> : tab === "alt" ? <Alternatives /> : <Multi />}
  </>;
}

function useRun<T>() {
  const [res, setRes] = useState<T | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async (path: string, body: unknown) => {
    setBusy(true); setErr(null);
    try { setRes(await api<T>(path, "POST", body)); } catch (e) { setErr((e as Error).message); setRes(null); } finally { setBusy(false); }
  };
  return { res, err, busy, run };
}

function Simple() {
  const { pax } = usePax();
  const [f, set] = useState(initial);
  const { res, err, busy, run } = useRun<Res>();
  return <>
    <p className="note">Deixe o destino vazio para descobrir para onde está barato ir.</p>
    <SearchForm f={f} set={set} busy={busy} submit="Buscar passagens" onSubmit={() => run("/search", toBody(f, pax))} />
    {err && <Fail>{err}</Fail>}
    {res && <div aria-live="polite"><h2>{num(res.total)} {res.total === 1 ? "resultado" : "resultados"}</h2><Coverage items={res.coverage} warning={res.warning} /><Ranked r={res.rankings} /></div>}
  </>;
}

function Alternatives() {
  const { pax } = usePax();
  const [f, set] = useState({ ...initial, origins: [RIO], window: 60, mode: "cash" });
  const { res, err, busy, run } = useRun<StrategyResult>();
  return <>
    <p className="note">Compara sair de outra cidade ou pousar em outro aeroporto, somando deslocamento, pernoite e bagagem.</p>
    <SearchForm f={f} set={set} busy={busy} submit="Comparar alternativas" needDest noMode maxWindow={60} onSubmit={() => run("/strategies", toBody(f, pax))} />
    {err && <Fail>{err}</Fail>}
    {res && <Strategies r={res} />}
  </>;
}

type Leg = { o: Pick[]; d: Pick[]; date: string };
type MultiRes = { legs: (Offer | null)[]; separate_total_brl: number | null; single: { total_brl: number; airlines: string[]; stops: number } | null; notes: string[]; coverage: C[] };

function Multi() {
  const { pax } = usePax();
  const [legs, setLegs] = useState<Leg[]>([{ o: [RIO], d: [], date: plusDays(60) }, { o: [], d: [], date: plusDays(67) }]);
  const [cabin, setCabin] = useState("economy");
  const [bad, setBad] = useState<string | null>(null);
  const { res, err, busy, run } = useRun<MultiRes>();
  const up = (i: number, p: Partial<Leg>) => setLegs(legs.map((l, j) => (j === i ? { ...l, ...p } : l)));
  return <>
    <p className="note">Soma o melhor preço de cada trecho e, com a Duffel configurada, compara com um bilhete único.</p>
    <form className="search" onSubmit={(e) => {
      e.preventDefault();
      if (legs.some((l) => !l.o.length || !l.d.length || !l.date)) return setBad("Preencha origem, destino e data de cada trecho.");
      setBad(null);
      run("/search/multi", { cabin, passengers: pax, legs: legs.map((l) => ({ origin: l.o[0].airports.length > 1 ? l.o[0].code : codes(l.o)[0], destination: l.d[0].airports.length > 1 ? l.d[0].code : codes(l.d)[0], date: l.date })) });
    }}>
      {legs.map((l, i) => <div className="grid leg" key={i}>
        <PlaceInput single label={`Trecho ${i + 1}: origem`} value={l.o} onChange={(o) => up(i, { o })} />
        <PlaceInput single label="Destino" value={l.d} onChange={(d) => setLegs(legs.map((x, j) => (j === i ? { ...x, d } : j === i + 1 && !x.o.length ? { ...x, o: d } : x)))} />
        <Field label="Data"><input id={`m${i}`} type="date" min={i ? legs[i - 1].date : plusDays(0)} value={l.date} onChange={(e) => up(i, { date: e.target.value })} /></Field>
        {legs.length > 2 && <button type="button" className="quiet" onClick={() => setLegs(legs.filter((_, j) => j !== i))}>Remover trecho</button>}
      </div>)}
      <div className="formrow">{legs.length < 6 && <button type="button" onClick={() => setLegs([...legs, { o: legs.at(-1)!.d, d: [], date: legs.at(-1)!.date }])}>Adicionar trecho</button>}
        <Field label="Classe"><select id="mclasse" value={cabin} onChange={(e) => setCabin(e.target.value)}>{Object.entries(CABINS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></Field></div>
      <button className="primary" disabled={busy}>{busy ? "Consultando as fontes…" : "Montar viagem"}</button>
      {bad && <Fail>{bad}</Fail>}
    </form>
    {err && <Fail>{err}</Fail>}
    {res && <><div className="figures">
      <div><span>Trechos separados</span><strong>{res.separate_total_brl == null ? "Incompleto" : brl(res.separate_total_brl)}</strong><small>{res.separate_total_brl == null ? "Faltou preço para algum trecho" : "Dado em cache, a confirmar"}</small></div>
      <div><span>Bilhete único</span><strong>{res.single ? brl(res.single.total_brl) : "Sem preço"}</strong><small>{res.single ? `${res.single.airlines.join(", ")}, ${stops(res.single.stops)}, ao vivo` : res.notes.join(" ")}</small></div></div>
      {res.legs.map((l, i) => <section key={i}><h3>Trecho {i + 1}{l ? `: ${duration(l.duration_min) ?? ""}` : ""}</h3>{l ? <OfferList items={[l]} empty={null} /> : <Empty title="Sem preço nas fontes para esta data" />}</section>)}</>}
  </>;
}
