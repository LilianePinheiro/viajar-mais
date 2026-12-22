"use client";
import { useState } from "react";
import PlaceInput, { type Pick } from "@/components/PlaceInput";
import { Empty, Fail, Field, Loading, Section, Tabs } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { CABINS, num, when } from "@/lib/format";

type Rule = {
  id?: number; name: string; type: string; scope: string; origins: string[]; destinations: string[]; programs: string[]; trip_type: string; cabin: string;
  max_price_brl: number | null; max_miles: number | null; min_savings_pct: number | null; channels: string[]; frequency: string; cooldown_hours: number; active: boolean; last_checked_at?: string | null;
};
type Watch = {
  id?: number; name: string; origins: string[]; destinations: string[]; mode: string; trip_type: string; cabin: string; window_days: number; interval_minutes: number; active: boolean;
  last_run_at?: string | null; last_status?: string | null;
};
type Note = { id: number; title: string; body: string; link: string | null; created_at: string; read: boolean; deliveries: { channel: string; status: string; error: string | null }[] };

const TYPES: Record<string, string> = { fare: "Passagem barata", price_drop: "Queda de preço", award: "Assento com milhas", transfer_bonus: "Transferência bonificada", miles_promo: "Promoção de milhas" };
const CH: Record<string, string> = { panel: "Painel", telegram: "Telegram", email: "E-mail" };
const FREQ: Record<string, string> = { immediate: "Na hora", hourly: "Resumo por hora", daily: "Resumo diário às 9h" };
const DST: Record<string, string> = { sent: "enviado", pending: "na fila", failed: "falhou" };
const SCOPE: Record<string, string> = { any: "Todos", international: "Internacional", national: "Nacional" };
const TRIP: Record<string, string> = { any: "Todas", round: "Ida e volta", oneway: "Só ida" };
const MODE: Record<string, string> = { cash: "Dinheiro", award: "Milhas", both: "Ambos" };
const EVERY: Record<string, string> = { 60: "A cada hora", 180: "A cada 3 horas", 360: "A cada 6 horas", 720: "A cada 12 horas", 1440: "Uma vez por dia", 10080: "Uma vez por semana" };
const picks = (c: string[]): Pick[] => c.map((x) => ({ code: x, label: x === "RIO" ? "Rio de Janeiro" : x === "SAO" ? "São Paulo" : x, airports: [x] }));
/** Guarda RIO/SAO como cidade; país vira a lista de aeroportos. */
const flat = (p: Pick[]) => [...new Set(p.flatMap((x) => (x.airports.length > 1 && x.code.length === 3 ? [x.code] : x.airports)))];
const opts = (o: Record<string, string>) => Object.entries(o).map(([k, t]) => <option key={k} value={k}>{t}</option>);

export default function Alertas() {
  const [tab, setTab] = useState<"hist" | "rules" | "watch">("hist");
  return <><h1>Alertas</h1>
    <Tabs value={tab} onChange={setTab} options={[["hist", "Recebidos"], ["rules", "Regras de alerta"], ["watch", "Rotinas de busca"]]} />
    {tab === "hist" ? <History /> : tab === "rules" ? <Rules /> : <Watches />}</>;
}

function History() {
  const { data, error, reload } = useApi<Note[]>("/notifications?limit=100");
  if (error) return <Fail>{error}</Fail>;
  if (!data) return <Loading />;
  if (!data.length) return <Empty title="Nenhum alerta ainda">As regras são avaliadas após cada rotina de busca. Referências de economia ficam mais precisas depois de 7 dias de coleta.</Empty>;
  return <Section title={`${num(data.length)} mais recentes`} action={data.some((n) => !n.read) && <button onClick={() => api("/notifications/read", "POST").then(reload)}>Marcar tudo como lido</button>}>
    <ul className="notes">{data.map((n) => <li key={n.id} className={n.read ? "" : "unread"}><h3>{n.title}</h3><p>{n.body}</p>
      <div className="actions">{n.link && <a className="btn" href={n.link} target="_blank" rel="noopener noreferrer">Verificar oferta</a>}<small>{when(n.created_at)}{n.deliveries.map((d) => <span key={d.channel} title={d.error ?? undefined}>, {CH[d.channel]}: {DST[d.status]}{d.status === "failed" && d.error ? ` (${d.error})` : ""}</span>)}</small></div></li>)}</ul></Section>;
}

const newRule: Rule = { name: "", type: "fare", scope: "any", origins: ["RIO"], destinations: [], programs: [], trip_type: "any", cabin: "any", max_price_brl: null, max_miles: null, min_savings_pct: 30, channels: ["panel", "telegram", "email"], frequency: "immediate", cooldown_hours: 72, active: true };

function useCrud<T extends { id?: number }>(path: string) {
  const list = useApi<T[]>(path);
  const [edit, setEdit] = useState<T | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const act = async (f: () => Promise<unknown>) => { setErr(null); try { await f(); list.reload(); return true; } catch (e) { setErr((e as Error).message); return false; } };
  const save = async (v: T) => { if (await act(() => api(v.id ? `${path}/${v.id}` : path, v.id ? "PUT" : "POST", v))) setEdit(null); };
  const put = (v: T) => act(() => api(`${path}/${v.id}`, "PUT", v));
  const del = (v: T) => act(() => api(`${path}/${v.id}`, "DELETE"));
  return { ...list, edit, setEdit, err, act, save, put, del };
}

function Rules() {
  const c = useCrud<Rule>("/rules");
  const src = useApi<{ channels: Record<string, boolean> }>("/sources");
  const [test, setTest] = useState<Record<string, string>>({});
  if (c.error) return <Fail>{c.error}</Fail>;
  if (!c.data) return <Loading />;
  const send = async (ch: string) => { setTest({ ...test, [ch]: "Enviando…" }); try { await api(`/channels/${ch}/test`, "POST"); setTest({ ...test, [ch]: "Mensagem de teste enviada." }); } catch (e) { setTest({ ...test, [ch]: (e as Error).message }); } };
  return <>
    <Section title="Canais"><ul className="plainlist">{(["telegram", "email"] as const).map((ch) => <li key={ch}><strong>{CH[ch]}</strong>: {src.data ? (src.data.channels[ch] ? "configurado" : "não configurado no servidor (.env)") : "…"} {src.data?.channels[ch] && <button className="quiet" onClick={() => send(ch)}>Enviar teste</button>} {test[ch] && <span role="status">{test[ch]}</span>}</li>)}</ul></Section>
    <Section title="Regras" action={<button onClick={() => c.setEdit(newRule)}>Nova regra</button>}>
      {c.err && !c.edit && <Fail>{c.err}</Fail>}
      {c.edit && <RuleForm key={c.edit.id ?? "new"} v={c.edit} err={c.err} onSave={c.save} onCancel={() => c.setEdit(null)} />}
      <ul className="cfg">{c.data.map((r) => <li key={r.id} className={r.active ? "" : "muted"}><div><strong>{r.name}</strong><small>{[TYPES[r.type], r.origins.length && `de ${r.origins.join(", ")}`, r.destinations.length && `para ${r.destinations.join(", ")}`, r.max_price_brl && `até R$ ${num(r.max_price_brl)}`, r.max_miles && `até ${num(r.max_miles)} milhas`, r.min_savings_pct && `mínimo de ${r.min_savings_pct}%`, FREQ[r.frequency], r.channels.map((x) => CH[x]).join(", ")].filter(Boolean).join(" · ")}</small><small>Avaliada: {when(r.last_checked_at)}</small></div>
        <div className="actions"><button onClick={() => c.put({ ...r, active: !r.active })}>{r.active ? "Pausar" : "Ativar"}</button><button onClick={() => c.setEdit(r)}>Editar</button><button className="quiet" onClick={() => confirm(`Excluir a regra “${r.name}”?`) && c.del(r)}>Excluir</button></div></li>)}</ul></Section></>;
}

function RuleForm({ v: v0, err, onSave, onCancel }: { v: Rule; err: string | null; onSave: (r: Rule) => void; onCancel: () => void }) {
  const [v, set] = useState(v0);
  const [o, setO] = useState(picks(v0.origins)), [d, setD] = useState(picks(v0.destinations));
  const up = (p: Partial<Rule>) => set({ ...v, ...p });
  const n = (s: string) => (s === "" ? null : Number(s));
  const travel = ["fare", "price_drop", "award"].includes(v.type);
  return <form className="search" onSubmit={(e) => { e.preventDefault(); onSave({ ...v, origins: travel ? flat(o) : [], destinations: travel ? flat(d) : [], max_price_brl: ["fare", "price_drop"].includes(v.type) ? v.max_price_brl : null, max_miles: v.type === "award" ? v.max_miles : null }); }}>
    <div className="grid">
      <Field label="Nome"><input id="rn" required maxLength={120} value={v.name} onChange={(e) => up({ name: e.target.value })} /></Field>
      <Field label="Avisar sobre"><select id="rt" value={v.type} onChange={(e) => up({ type: e.target.value })}>{opts(TYPES)}</select></Field>
      {travel && <><PlaceInput label="Origem" value={o} onChange={setO} placeholder="Todo o Brasil" /><PlaceInput label="Destino" value={d} onChange={setD} placeholder="Qualquer destino" />
        <Field label="Alcance"><select id="rs" value={v.scope} onChange={(e) => up({ scope: e.target.value })}>{opts(SCOPE)}</select></Field>
        <Field label="Viagem"><select id="rv" value={v.trip_type} onChange={(e) => up({ trip_type: e.target.value })}>{opts(TRIP)}</select></Field>
        <Field label="Classe"><select id="rc" value={v.cabin} onChange={(e) => up({ cabin: e.target.value })}>{opts({ any: "Todas", ...CABINS })}</select></Field></>}
      {["fare", "price_drop"].includes(v.type) && <Field label="Preço máximo por pessoa (R$)"><input id="rp" type="number" min={1} value={v.max_price_brl ?? ""} onChange={(e) => up({ max_price_brl: n(e.target.value) })} /></Field>}
      {v.type === "award" && <Field label="Máximo de milhas por pessoa"><input id="rm" type="number" min={1} value={v.max_miles ?? ""} onChange={(e) => up({ max_miles: n(e.target.value) })} /></Field>}
      {v.type !== "miles_promo" && <Field label={v.type === "transfer_bonus" ? "Bônus mínimo (%)" : v.type === "price_drop" ? "Queda mínima (%)" : "Economia mínima (%)"}><input id="re" type="number" min={1} max={95} value={v.min_savings_pct ?? ""} onChange={(e) => up({ min_savings_pct: n(e.target.value) })} /></Field>}
      <Field label="Frequência"><select id="rf" value={v.frequency} onChange={(e) => up({ frequency: e.target.value })}>{opts(FREQ)}</select></Field>
      <Field label="Não repetir a mesma rota por (horas)" hint="Avisa antes disso se cair mais 10%."><input id="rh" type="number" min={1} max={720} value={v.cooldown_hours} onChange={(e) => up({ cooldown_hours: Number(e.target.value) })} /></Field>
    </div>
    <fieldset><legend>Receber por</legend>{Object.entries(CH).map(([k, t]) => <label key={k} className="check"><input type="checkbox" disabled={k === "panel"} checked={k === "panel" || v.channels.includes(k)} onChange={(e) => up({ channels: e.target.checked ? [...v.channels, k] : v.channels.filter((x) => x !== k) })} />{t}</label>)}</fieldset>
    <div className="actions"><button className="primary">Salvar regra</button><button type="button" onClick={onCancel}>Cancelar</button></div>{err && <Fail>{err}</Fail>}</form>;
}

const newWatch: Watch = { name: "", origins: ["RIO"], destinations: [], mode: "cash", trip_type: "round", cabin: "economy", window_days: 180, interval_minutes: 720, active: true };

function Watches() {
  const c = useCrud<Watch>("/watches");
  const [msg, setMsg] = useState<string | null>(null);
  if (c.error) return <Fail>{c.error}</Fail>;
  if (!c.data) return <Loading />;
  return <Section title="Rotinas de busca" note="Rodam no servidor, com o painel fechado. É delas que saem as oportunidades, o histórico e os alertas." action={<button onClick={() => c.setEdit(newWatch)}>Nova rotina</button>}>
    {c.err && !c.edit && <Fail>{c.err}</Fail>}{msg && <p role="status">{msg}</p>}
    {c.edit && <WatchForm key={c.edit.id ?? "new"} v={c.edit} err={c.err} onSave={c.save} onCancel={() => c.setEdit(null)} />}
    <ul className="cfg">{c.data.map((w) => <li key={w.id} className={w.active ? "" : "muted"}><div><strong>{w.name}</strong><small>{[`de ${w.origins.join(", ")}`, w.destinations.length ? `para ${w.destinations.join(", ")}` : "para qualquer destino", MODE[w.mode], TRIP[w.trip_type], `${w.window_days} dias à frente`, EVERY[w.interval_minutes] ?? `a cada ${w.interval_minutes} min`].join(" · ")}</small><small>Última execução: {when(w.last_run_at)}{w.last_status && `. ${w.last_status}`}</small></div>
      <div className="actions"><button onClick={() => c.act(() => api(`/watches/${w.id}/run`, "POST")).then((ok) => ok && setMsg(`“${w.name}” entrou na fila. Atualize em alguns instantes.`))}>Rodar agora</button><button onClick={() => c.put({ ...w, active: !w.active })}>{w.active ? "Pausar" : "Ativar"}</button><button onClick={() => c.setEdit(w)}>Editar</button><button className="quiet" onClick={() => confirm(`Excluir a rotina “${w.name}”?`) && c.del(w)}>Excluir</button></div></li>)}</ul></Section>;
}

function WatchForm({ v: v0, err, onSave, onCancel }: { v: Watch; err: string | null; onSave: (w: Watch) => void; onCancel: () => void }) {
  const [v, set] = useState(v0);
  const [o, setO] = useState(picks(v0.origins)), [d, setD] = useState(picks(v0.destinations));
  const up = (p: Partial<Watch>) => set({ ...v, ...p });
  return <form className="search" onSubmit={(e) => { e.preventDefault(); onSave({ ...v, origins: flat(o), destinations: flat(d) }); }}><div className="grid">
    <Field label="Nome"><input id="wn" required maxLength={120} value={v.name} onChange={(e) => up({ name: e.target.value })} /></Field>
    <PlaceInput label="Origem" value={o} onChange={setO} /><PlaceInput label="Destino" value={d} onChange={setD} placeholder="Qualquer destino" />
    <Field label="Buscar em"><select id="wm" value={v.mode} onChange={(e) => up({ mode: e.target.value })}>{opts(MODE)}</select></Field>
    <Field label="Viagem"><select id="wt" value={v.trip_type} onChange={(e) => up({ trip_type: e.target.value })}>{opts({ round: TRIP.round, oneway: TRIP.oneway })}</select></Field>
    <Field label="Classe"><select id="wc" value={v.cabin} onChange={(e) => up({ cabin: e.target.value })}>{opts(CABINS)}</select></Field>
    <Field label="Período"><select id="wd" value={v.window_days} onChange={(e) => up({ window_days: Number(e.target.value) })}>{opts({ 30: "30 dias", 90: "90 dias", 180: "180 dias", 365: "12 meses" })}</select></Field>
    <Field label="Repetir"><select id="wi" value={v.interval_minutes} onChange={(e) => up({ interval_minutes: Number(e.target.value) })}>{opts(EVERY)}</select></Field></div>
    <div className="actions"><button className="primary">Salvar rotina</button><button type="button" onClick={onCancel}>Cancelar</button></div>{err && <Fail>{err}</Fail>}</form>;
}
