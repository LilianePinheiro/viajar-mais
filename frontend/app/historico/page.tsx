"use client";
import { useEffect, useState } from "react";
import PriceChart from "@/components/PriceChart";
import { Empty, Fail, Field, Loading, Section } from "@/components/ui";
import { useApi } from "@/lib/api";
import { brl, CABINS, day, num, pct } from "@/lib/format";
import type { Place } from "@/lib/types";

type Route = { origin: Place; destination: Place; trip_type: string; cabin: string; days: number };
type Point = { day: string; value: number };
type Hist = { cash: Point[]; awards: { program: string; name: string; points: Point[] }[]; stats: { min: number; max: number; mean: number; median: number; current: number; current_day: string; days: number; vs_mean_pct: number; enough: boolean } | null };
const key = (r: Route) => [r.origin.code, r.destination.code, r.trip_type, r.cabin].join("|");

export default function Historico() {
  const routes = useApi<Route[]>("/history/routes");
  const [sel, setSel] = useState("");
  const [days, setDays] = useState("90");
  useEffect(() => {
    if (!routes.data?.length || sel) return;
    const p = new URLSearchParams(window.location.search);
    const m = routes.data.find((r) => r.origin.code === p.get("o") && r.destination.code === p.get("d") && r.trip_type === p.get("t"));
    setSel(key(m ?? routes.data[0]));
  }, [routes.data, sel]);
  const [o, d, t, c] = sel.split("|");
  const h = useApi<Hist>(sel ? `/history?origin=${o}&destination=${d}&trip_type=${t}&cabin=${c}&days=${days}` : null);
  if (routes.error) return <Fail>{routes.error}</Fail>;
  if (!routes.data) return <Loading />;
  if (!routes.data.length) return <><h1>Histórico</h1><Empty title="O histórico começa com a primeira coleta">Cada busca e cada rotina grava o menor preço do dia por rota. Nenhuma fonte gratuita fornece o passado, então ele é construído daqui para a frente.</Empty></>;
  const s = h.data?.stats;
  return <><h1>Histórico</h1>
    <div className="grid filters">
      <Field label="Rota"><select id="rota" value={sel} onChange={(e) => setSel(e.target.value)}>{routes.data.map((r) => <option key={key(r)} value={key(r)}>{r.origin.city} ({r.origin.code}) para {r.destination.city} ({r.destination.code}), {r.trip_type === "round" ? "ida e volta" : "só ida"}{r.cabin !== "economy" ? `, ${CABINS[r.cabin]}` : ""}: {r.days} {r.days === 1 ? "dia" : "dias"}</option>)}</select></Field>
      <Field label="Período"><select id="dias" value={days} onChange={(e) => setDays(e.target.value)}><option value="30">30 dias</option><option value="90">90 dias</option><option value="180">180 dias</option><option value="365">12 meses</option></select></Field></div>
    {h.error ? <Fail>{h.error}</Fail> : !h.data ? <Loading /> : !s ? <Empty title="Sem preços neste período" /> : <>
      <div className="figures"><div><span>Último preço ({day(s.current_day)})</span><strong>{brl(s.current)}</strong><small className={s.enough && s.vs_mean_pct < -5 ? "good" : ""}>{s.enough ? `${pct(s.vs_mean_pct)} ${s.vs_mean_pct <= 0 ? "abaixo" : "acima"} da média` : `só ${s.days} ${s.days === 1 ? "dia" : "dias"} de coleta; são precisos 7 para comparar`}</small></div>
        <div><span>Média do período</span><strong>{brl(s.mean)}</strong><small>mediana {brl(s.median)}</small></div><div><span>Faixa</span><strong>{brl(s.min)}</strong><small>até {brl(s.max)}</small></div></div>
      <Section title="Menor preço por dia de coleta" note={`Por pessoa, para qualquer data de partida futura.${s.enough ? ` Linha tracejada: mediana de ${brl(s.median)}.` : ""}`}>
        <PriceChart points={h.data.cash} median={s.enough ? s.median : undefined} format={brl} name="Menor preço" /></Section>
      {h.data.awards.map((a) => <Section key={a.program} title={`Milhas: ${a.name}`}><PriceChart points={a.points} format={num} name={a.name} tone="var(--award)" /></Section>)}
      <details><summary>Ver em tabela</summary><div className="scroll"><table><thead><tr><th>Dia</th><th>Menor preço</th></tr></thead><tbody>{[...h.data.cash].reverse().map((p) => <tr key={p.day}><td>{day(p.day, { day: "2-digit", month: "2-digit", year: "numeric" })}</td><td>{brl(p.value)}</td></tr>)}</tbody></table></div></details></>}
  </>;
}
