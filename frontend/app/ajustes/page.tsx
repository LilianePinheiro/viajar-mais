"use client";
import { useEffect, useState } from "react";
import { Fail, Field, Loading, Section } from "@/components/ui";
import { api, useApi } from "@/lib/api";

type W = Record<string, number>;
type A = { hotel_night_brl: number; bag_brl: number; ground_km_brl: number; min_connection_min: number; include_bag: boolean; priority_bonus: number };
const FIELDS: [Exclude<keyof A, "include_bag">, string, number][] = [["hotel_night_brl", "Pernoite por quarto (R$)", 1], ["bag_brl", "Mala por pessoa e sentido (R$)", 1], ["ground_km_brl", "Deslocamento por terra, por pessoa e km (R$)", 0.05], ["min_connection_min", "Conexão mínima entre bilhetes separados (min)", 10], ["priority_bonus", "Pontos extras para Rio e São Paulo", 0.5]];

export default function Ajustes() {
  const { data, error } = useApi<{ weights: W; assumptions: A; labels: Record<string, string> }>("/settings");
  const [w, setW] = useState<W | null>(null);
  const [a, setA] = useState<A | null>(null);
  const [msg, setMsg] = useState<Record<string, string>>({});
  useEffect(() => { if (data) { setW(data.weights); setA(data.assumptions); } }, [data]);
  if (error) return <Fail>{error}</Fail>;
  if (!data || !w || !a) return <Loading />;
  const sum = Object.values(w).reduce((x, y) => x + y, 0);
  const save = async (k: string, v: unknown) => { try { await api(`/settings/${k}`, "PUT", v); setMsg({ [k]: "Salvo." }); } catch (e) { setMsg({ [k]: (e as Error).message }); } };
  return <><h1>Ajustes</h1>
    <Section title="Pesos do ranking geral" note="Sem dado de duração, conexões ou taxas, o peso é redistribuído. Sem preço, economia ou valor do milheiro, a nota cai.">
      <div className="weights">{Object.entries(w).map(([k, v]) => <label key={k}><span>{data.labels[k]}</span><input id={`w-${k}`} type="range" min={0} max={50} value={v} onChange={(e) => setW({ ...w, [k]: Number(e.target.value) })} /><output>{sum ? Math.round((100 * v) / sum) : 0}%</output></label>)}</div>
      <div className="actions"><button className="primary" onClick={() => save("weights", w)}>Salvar pesos</button><span role="status">{msg.weights}</span></div></Section>
    <Section title="Premissas para origens alternativas" note="Aparecem como “estimativa” no custo total das estratégias.">
      <div className="grid">{FIELDS.map(([k, t, step]) => <Field key={k} label={t}><input id={k} type="number" min={0} step={step} value={a[k]} onChange={(e) => setA({ ...a, [k]: Number(e.target.value) })} /></Field>)}</div>
      <label className="check"><input id="bag" type="checkbox" checked={a.include_bag} onChange={(e) => setA({ ...a, include_bag: e.target.checked })} />Somar mala despachada no bilhete separado</label>
      <div className="actions"><button className="primary" onClick={() => save("assumptions", a)}>Salvar premissas</button><span role="status">{msg.assumptions}</span></div></Section></>;
}
