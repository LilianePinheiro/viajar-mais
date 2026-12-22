"use client";
import { useState } from "react";
import OfferRow from "@/components/OfferRow";
import { RIO } from "@/components/PlaceInput";
import SearchForm, { initial, toBody } from "@/components/SearchForm";
import { usePax } from "@/components/Shell";
import { Coverage, Empty, Fail, Field, Section } from "@/components/ui";
import { api } from "@/lib/api";
import { brl, day, longDay, month, num } from "@/lib/format";
import type { Coverage as C, Offer } from "@/lib/types";

type Day = { date: string; value: number; offer: Offer };
type Res = {
  days: Day[]; kind: "cash" | "award"; covered_days: number; window_days: number; coverage: C[]; warning: string;
  months: { month: string; min: number; median: number; best_date: string; days: number }[];
  weeks: { week: string; min: number; best_date: string; days: number }[]; weekdays: { weekday: string; median: number; days: number }[];
};
const compact = (v: number) => (v >= 10000 ? `${(v / 1000).toFixed(v >= 100000 ? 0 : 1).replace(".", ",")} mil` : num(Math.round(v)));

export default function Calendario() {
  const { pax } = usePax();
  const [f, set] = useState({ ...initial, origins: [RIO], window: 180, min_nights: "4", max_nights: "21" });
  const [kind, setKind] = useState<"cash" | "award">("cash");
  const [res, setRes] = useState<Res | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sel, setSel] = useState<Day | null>(null);
  const run = async () => {
    setBusy(true); setErr(null); setSel(null);
    try { setRes(await api<Res>("/calendar", "POST", { ...toBody(f, pax), kind })); } catch (e) { setErr((e as Error).message); setRes(null); } finally { setBusy(false); }
  };
  const show = (v: number) => (res?.kind === "award" ? `${num(v)} milhas` : brl(v));
  const by = new Map(res?.days.map((d) => [d.date, d]));
  const sorted = res ? res.days.map((d) => d.value).sort((a, b) => a - b) : [];
  // Cinco faixas por quantil: a cor compara com as outras datas da MESMA busca.
  const step = (v: number) => Math.min(5, 1 + Math.floor((sorted.indexOf(v) / Math.max(1, sorted.length)) * 5));
  const maxMin = res ? Math.max(...res.months.map((m) => m.min), 1) : 1;
  return <>
    <h1>Calendário de preços</h1>
    <SearchForm f={f} set={set} busy={busy} submit="Montar calendário" needDest noMode noExact onSubmit={run} />
    <div className="show"><Field label="Mostrar"><select id="tipo" value={kind} onChange={(e) => setKind(e.target.value as "cash")}><option value="cash">Preço em dinheiro</option><option value="award">Milhas</option></select></Field></div>
    {err && <Fail>{err}</Fail>}
    {res && <div aria-live="polite">
      <Coverage items={res.coverage} warning={res.warning} />
      {!res.days.length ? <Empty title="Nenhum preço nas fontes para esta rota">Tente a cidade em vez do aeroporto, ou remova o filtro de noites.</Empty> : <>
        <p>Há preço para {res.covered_days} de {res.window_days} dias. Dia vazio significa sem dado, não sem voo.</p>
        <div className="cols">
          <Section title="Comparação mensal"><div className="monthbars">{res.months.map((m) => <div key={m.month} title={`Mediana ${show(m.median)} em ${m.days} dias com preço`}>
            <span>{month(m.month)}</span><span className="bar"><i style={{ width: `${(100 * m.min) / maxMin}%` }} /></span><strong>{show(m.min)}</strong><small>melhor em {day(m.best_date)}</small></div>)}</div></Section>
          <div><Section title="Semanas mais baratas"><ol className="plainlist">{res.weeks.map((w) => <li key={w.week}>Semana de {day(w.week)}: <strong>{show(w.min)}</strong> saindo em {day(w.best_date)}</li>)}</ol></Section>
            <Section title="Dia da semana" note="Mediana dos preços por dia de partida."><ul className="plainlist">{[...res.weekdays].sort((a, b) => a.median - b.median).map((w) => <li key={w.weekday}>{w.weekday}: {show(w.median)}</li>)}</ul></Section></div>
        </div>
        <Section title="Dia a dia" action={<span className="scale">mais barato {[1, 2, 3, 4, 5].map((n) => <i key={n} className={`h${n}`} />)} mais caro</span>}>
          {sel && <ul className="offers"><OfferRow key={sel.date} o={sel.offer} /></ul>}
          <div className="months">{res.months.map((m) => <Month key={m.month} ym={m.month} by={by} step={step} sel={sel?.date} onPick={setSel} label={(d) => `${longDay(d.date)}: ${show(d.value)}`} />)}</div>
        </Section></>}
    </div>}
  </>;
}

function Month({ ym, by, step, sel, onPick, label }: { ym: string; by: Map<string, Day>; step: (v: number) => number; sel?: string; onPick: (d: Day) => void; label: (d: Day) => string }) {
  const [y, m] = ym.split("-").map(Number);
  const lead = (new Date(y, m - 1, 1).getDay() + 6) % 7, n = new Date(y, m, 0).getDate();
  return <div className="month"><h3>{month(ym)}</h3><div className="days">
    {["S", "T", "Q", "Q", "S", "S", "D"].map((d, i) => <span className="dow" key={i}>{d}</span>)}
    {Array.from({ length: lead }, (_, i) => <span key={`x${i}`} />)}
    {Array.from({ length: n }, (_, i) => {
      const d = by.get(`${ym}-${String(i + 1).padStart(2, "0")}`);
      return d ? <button key={i} className={`h${step(d.value)}`} aria-pressed={sel === d.date} title={label(d)} aria-label={label(d)} onClick={() => { onPick(d); window.scrollTo({ top: document.querySelector(".months")!.getBoundingClientRect().top + window.scrollY - 220, behavior: "smooth" }); }}><span>{i + 1}</span><b>{compact(d.value)}</b></button>
        : <span key={i} className="nodata">{i + 1}</span>;
    })}</div></div>;
}
