"use client";
import { useState } from "react";
import { CABINS, plusDays } from "@/lib/format";
import PlaceInput, { codes, type Pick, RIO, SAO } from "./PlaceInput";
import { Field, Tabs } from "./ui";

export type Form = {
  origins: Pick[]; destinations: Pick[]; trip_type: "round" | "oneway"; exact: boolean; window: number;
  date_from: string; date_to: string; back: string; min_nights: string; max_nights: string; cabin: string; max_stops: string; mode: string;
};
export const initial: Form = {
  origins: [RIO, SAO], destinations: [], trip_type: "round", exact: false, window: 90, date_from: "", date_to: "", back: "",
  min_nights: "", max_nights: "", cabin: "economy", max_stops: "", mode: "both",
};
export function toBody(f: Form, pax: number) {
  const n = (s: string) => (s === "" ? null : Number(s));
  const round = f.trip_type === "round";
  const from = f.exact ? f.date_from : f.window ? plusDays(1) : f.date_from;
  const to = f.exact ? f.date_from : f.window ? plusDays(f.window) : f.date_to;
  return {
    origins: codes(f.origins), destinations: codes(f.destinations), date_from: from || null, date_to: to || null,
    return_from: f.exact && round ? f.back || null : null, return_to: f.exact && round ? f.back || null : null, trip_type: f.trip_type,
    cabin: f.cabin, max_stops: n(f.max_stops), min_nights: f.exact ? null : n(f.min_nights), max_nights: f.exact ? null : n(f.max_nights),
    mode: f.mode, passengers: pax,
  };
}

export default function SearchForm({ f, set, onSubmit, busy, submit, needDest, noMode, maxWindow = 365, noExact }: {
  f: Form; set: (f: Form) => void; onSubmit: () => void; busy: boolean; submit: string; needDest?: boolean; noMode?: boolean; maxWindow?: number; noExact?: boolean;
}) {
  const [err, setErr] = useState<string | null>(null);
  const up = (p: Partial<Form>) => set({ ...f, ...p });
  const windows: [number, string][] = [[30, "Próximos 30 dias"], [60, "Próximos 60 dias"], [90, "Próximos 90 dias"], [180, "Próximos 180 dias"], [365, "Próximos 12 meses"]];
  return (
    <form className="search" onSubmit={(e) => {
      e.preventDefault();
      if (needDest && (!f.destinations.length || !f.origins.length)) return setErr("Escolha origem e destino.");
      if (f.exact && (!f.date_from || (f.trip_type === "round" && !f.back))) return setErr("Preencha as datas.");
      setErr(null); onSubmit();
    }}>
      <div className="formrow">
        <Tabs value={f.trip_type} onChange={(v) => up({ trip_type: v })} options={[["round", "Ida e volta"], ["oneway", "Só ida"]]} />
        {!noExact && <Tabs value={f.exact ? "exact" : "flex"} onChange={(v) => up({ exact: v === "exact" })} options={[["flex", "Datas flexíveis"], ["exact", "Datas exatas"]]} />}
      </div>
      <div className="grid">
        <PlaceInput label="Origem" value={f.origins} onChange={(origins) => up({ origins })} placeholder="Principais saídas do Brasil" />
        <PlaceInput label="Destino" value={f.destinations} onChange={(destinations) => up({ destinations })} placeholder={needDest ? "Cidade, país ou código" : "Qualquer destino"} />
        {f.exact ? <>
          <Field label="Ida"><input id="ida" type="date" min={plusDays(0)} value={f.date_from} onChange={(e) => up({ date_from: e.target.value })} /></Field>
          {f.trip_type === "round" && <Field label="Volta"><input id="volta" type="date" min={f.date_from || plusDays(0)} value={f.back} onChange={(e) => up({ back: e.target.value })} /></Field>}
        </> : <>
          <Field label="Período"><select id="periodo" value={f.window} onChange={(e) => {
            const window = Number(e.target.value);
            up(window ? { window } : { window, date_from: f.date_from || plusDays(1), date_to: f.date_to || plusDays(30) });
          }}>
            {windows.filter(([n]) => n <= maxWindow).map(([n, t]) => <option key={n} value={n}>{t}</option>)}<option value={0}>Escolher período</option></select></Field>
          {!f.window && <><Field label="Partida a partir de"><input id="de" type="date" min={plusDays(0)} value={f.date_from} onChange={(e) => up({ date_from: e.target.value })} /></Field>
            <Field label="Partida até"><input id="ate" type="date" min={f.date_from} value={f.date_to} onChange={(e) => up({ date_to: e.target.value })} /></Field></>}
          {f.trip_type === "round" && <Field label="Noites no destino"><span className="pair">
            <input id="nmin" aria-label="Mínimo de noites" type="number" min={0} max={90} placeholder="mín." value={f.min_nights} onChange={(e) => up({ min_nights: e.target.value })} />
            <input id="nmax" aria-label="Máximo de noites" type="number" min={0} max={90} placeholder="máx." value={f.max_nights} onChange={(e) => up({ max_nights: e.target.value })} /></span></Field>}
        </>}
        <Field label="Classe"><select id="classe" value={f.cabin} onChange={(e) => up({ cabin: e.target.value })}>{Object.entries(CABINS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></Field>
        <Field label="Conexões"><select id="conexoes" value={f.max_stops} onChange={(e) => up({ max_stops: e.target.value })}><option value="">Qualquer</option><option value="0">Só direto</option><option value="1">Até 1</option><option value="2">Até 2</option></select></Field>
        {!noMode && <Field label="Pagar com"><select id="modo" value={f.mode} onChange={(e) => up({ mode: e.target.value })}><option value="both">Dinheiro e milhas</option><option value="cash">Só dinheiro</option><option value="award">Só milhas</option></select></Field>}
      </div>
      <button className="primary" disabled={busy}>{busy ? "Consultando as fontes…" : submit}</button>
      {err && <p className="fail" role="alert">{err}</p>}
    </form>
  );
}
