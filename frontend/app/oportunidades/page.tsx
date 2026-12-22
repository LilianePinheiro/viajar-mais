"use client";
import { useState } from "react";
import PlaceInput, { codes, type Pick } from "@/components/PlaceInput";
import Ranked from "@/components/Ranked";
import { usePax } from "@/components/Shell";
import { Fail, Field, Loading } from "@/components/ui";
import { useApi } from "@/lib/api";
import { CABINS, num } from "@/lib/format";
import type { Rankings } from "@/lib/types";

export default function Oportunidades() {
  const { pax } = usePax();
  const [o, setO] = useState<Pick[]>([]);
  const [q, setQ] = useState({ scope: "any", trip_type: "any", cabin: "any", days: "365" });
  const p = new URLSearchParams({ ...q, passengers: String(pax) });
  codes(o).slice(0, 10).forEach((c) => p.append("origin", c));
  const { data, error } = useApi<{ rankings: Rankings; total: number }>(`/opportunities?${p}`);
  const sel = (id: keyof typeof q, opts: [string, string][]) => <select id={id} value={q[id]} onChange={(e) => setQ({ ...q, [id]: e.target.value })}>{opts.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select>;
  return <>
    <h1>Oportunidades</h1>
    <p className="note">Tudo que o monitoramento coletou nas últimas 48 horas, um resultado por rota. Mudar os filtros não gasta consultas.</p>
    <div className="grid filters">
      <PlaceInput label="Origem" value={o} onChange={setO} placeholder="Todo o Brasil" />
      <Field label="Alcance">{sel("scope", [["any", "Todos"], ["international", "Internacional"], ["national", "Nacional"]])}</Field>
      <Field label="Viagem">{sel("trip_type", [["any", "Todas"], ["round", "Ida e volta"], ["oneway", "Só ida"]])}</Field>
      <Field label="Classe">{sel("cabin", [["any", "Todas"], ...Object.entries(CABINS)] as [string, string][])}</Field>
      <Field label="Partida em até">{sel("days", [["30", "30 dias"], ["90", "90 dias"], ["180", "180 dias"], ["365", "12 meses"]])}</Field>
    </div>
    {error ? <Fail>{error}</Fail> : !data ? <Loading /> : <><h2>{num(data.total)} {data.total === 1 ? "rota" : "rotas"}</h2><Ranked r={data.rankings} /></>}
  </>;
}
