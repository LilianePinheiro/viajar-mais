"use client";
import { useState } from "react";
import { usePax } from "@/components/Shell";
import { OfferList } from "@/components/OfferRow";
import { Empty, Fail, Field, Loading, Section } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { brl, brl2, day, plusDays, when } from "@/lib/format";
import type { Program, Rankings, Valuation } from "@/lib/types";

type Bonus = { id: number; from_name: string; to_name: string; bonus_pct: number; valid_until: string | null; source_url: string | null; expired: boolean };

export default function Milhas() {
  const { pax } = usePax();
  const progs = useApi<Program[]>("/programs");
  const bonuses = useApi<Bonus[]>("/bonuses");
  const opp = useApi<{ rankings: Rankings }>(`/opportunities?kind=award&passengers=${pax}`);
  if (progs.error) return <Fail>{progs.error}</Fail>;
  if (!progs.data) return <Loading />;
  return <>
    <h1>Comparador de milhas</h1>
    <Calculator programs={progs.data} />
    <Section title="Emissões com menor custo real" note="Custo real = milhas pelo valor do milheiro, mais taxas.">
      {opp.error ? <Fail>{opp.error}</Fail> : !opp.data ? <Loading /> : <OfferList items={opp.data.rankings.miles} empty={<Empty title="Nenhuma emissão coletada">As emissões vêm do Seats.aero. Sem a chave Pro, use a calculadora com os números que você vê no site do programa.</Empty>} />}
    </Section>
    <Section title="Quanto vale o seu milheiro" note="Estas são premissas suas, não dados de API. Atualize sempre que o mercado mudar: todo o comparador depende delas.">
      <div className="scroll"><table><thead><tr><th>Programa</th><th>Valor de uso (R$ por mil)</th><th>Custo de compra (R$ por mil)</th><th>Referência</th><th>Busca automática</th><th /></tr></thead>
        <tbody>{progs.data.map((p) => <PriceRow key={p.code} p={p} onSaved={() => { progs.reload(); opp.reload(); }} />)}</tbody></table></div>
    </Section>
    <Bonuses programs={progs.data} data={bonuses.data} reload={() => { bonuses.reload(); opp.reload(); }} />
    <Section title="Parceiros e alianças" note="Por onde conferir a emissão de um voo de outra companhia. Lista indicativa: acordos mudam.">
      <ul className="plainlist">{progs.data.filter((p) => p.partners.length).map((p) => <li key={p.code}><strong>{p.name}</strong>{p.alliance && ` (${p.alliance})`}: {p.partners.join(", ")}</li>)}</ul></Section>
  </>;
}

function Calculator({ programs }: { programs: Program[] }) {
  const [v, setV] = useState({ program: "smiles", miles: "", taxes: "", cash: "" });
  const [r, setR] = useState<Valuation | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const p = programs.find((x) => x.code === v.program);
  const inp = (k: "miles" | "taxes" | "cash", label: string) => <Field label={label}><input id={k} type="number" min={0} step="any" required inputMode="decimal" value={v[k]} onChange={(e) => setV({ ...v, [k]: e.target.value })} /></Field>;
  return <Section title="Dinheiro ou milhas?" note="Use os totais da mesma viagem, para o mesmo número de pessoas.">
    <form className="search" onSubmit={async (e) => {
      e.preventDefault(); setErr(null);
      try { setR(await api<Valuation>("/miles/calculate", "POST", { program: v.program, miles: Math.round(Number(v.miles)), taxes_brl: Number(v.taxes), cash_brl: Number(v.cash) })); } catch (x) { setErr((x as Error).message); }
    }}><div className="grid">
        <Field label="Programa"><select id="programa" value={v.program} onChange={(e) => { setV({ ...v, program: e.target.value }); setR(null); }}>{programs.map((x) => <option key={x.code} value={x.code}>{x.name}</option>)}</select></Field>
        {inp("miles", "Milhas")}{inp("taxes", "Taxas em reais")}{inp("cash", "Preço em dinheiro (R$)")}</div>
      <button className="primary">Comparar</button></form>
    {err && <Fail>{err}</Fail>}
    {r && <div className="figures">
      <div><span>Veredito</span><strong>{r.verdict === "miles" ? "Use milhas" : r.verdict === "cash" ? "Pague em dinheiro" : r.verdict === "even" ? "Tanto faz" : "Falta o valor do milheiro"}</strong>
        <small>{r.savings_pct != null ? `${r.savings_pct > 0 ? "economia" : "prejuízo"} de ${brl(Math.abs(r.savings_brl!))} (${Math.abs(r.savings_pct).toLocaleString("pt-BR")}%)` : `Preencha ${p?.name} na tabela abaixo`}</small></div>
      <div><span>Custo real em milhas</span><strong>{brl(r.effective_brl)}</strong><small>milheiro a {brl2(r.opportunity_per_k)}</small></div>
      <div><span>O resgate rende</span><strong>{brl2(r.value_per_k)}</strong><small>por mil milhas</small></div></div>}
  </Section>;
}

function PriceRow({ p, onSaved }: { p: Program; onSaved: () => void }) {
  const s = (n: number | null) => (n == null ? "" : String(n));
  const [o, setO] = useState(s(p.opportunity_brl));
  const [a, setA] = useState(s(p.acquisition_brl));
  const [ref, setRef] = useState(p.reference ?? "");
  const [msg, setMsg] = useState("");
  const dirty = o !== s(p.opportunity_brl) || a !== s(p.acquisition_brl) || ref !== (p.reference ?? "");
  const n = (x: string) => (x === "" ? null : Number(x));
  return <tr><td><strong>{p.name}</strong><small>{p.updated_at ? `atualizado em ${when(p.updated_at)}` : "sem valor cadastrado"}</small></td>
    <td><input id={`o-${p.code}`} aria-label={`Valor de uso ${p.name}`} type="number" min={0} step="0.01" value={o} onChange={(e) => setO(e.target.value)} /></td>
    <td><input id={`a-${p.code}`} aria-label={`Custo de compra ${p.name}`} type="number" min={0} step="0.01" value={a} onChange={(e) => setA(e.target.value)} /></td>
    <td><input id={`r-${p.code}`} aria-label={`Referência ${p.name}`} className="wide" value={ref} title={ref} maxLength={500} onChange={(e) => setRef(e.target.value)} /></td>
    <td>{p.bank ? "não se aplica" : p.automatic ? "Seats.aero" : "sem fonte"}</td>
    <td><button disabled={!dirty} onClick={async () => {
      try { await api(`/programs/${p.code}/price`, "PUT", { opportunity_brl: n(o), acquisition_brl: n(a), reference: ref || null }); setMsg(""); onSaved(); } catch (e) { setMsg((e as Error).message); }
    }}>Salvar</button>{msg && <Fail>{msg}</Fail>}</td></tr>;
}

function Bonuses({ programs, data, reload }: { programs: Program[]; data: Bonus[] | null; reload: () => void }) {
  const [err, setErr] = useState<string | null>(null);
  return <Section title="Transferências bonificadas" note="Nenhum banco ou programa publica isso por API. Cadastre o que você vir: o alerta dispara e o comparador passa a calcular os pontos necessários.">
    {data?.length ? <ul className="plainlist">{data.map((b) => <li key={b.id} className={b.expired ? "muted" : ""}><strong>{b.bonus_pct}%</strong> de {b.from_name} para {b.to_name}, {b.expired ? "encerrada em" : "até"} {b.valid_until ? day(b.valid_until) : "data não informada"} {b.source_url && <a href={b.source_url} target="_blank" rel="noopener noreferrer">regulamento</a>} <button className="quiet" onClick={() => api(`/bonuses/${b.id}`, "DELETE").then(reload, (e) => setErr(e.message))}>Remover</button></li>)}</ul> : <Empty title="Nenhum bônus cadastrado" />}
    <form className="search" onSubmit={async (e) => {
      e.preventDefault(); const form = e.currentTarget, d = Object.fromEntries(new FormData(form)); setErr(null);
      try { await api("/bonuses", "POST", { ...d, bonus_pct: Number(d.bonus_pct), valid_until: d.valid_until || null, source_url: d.source_url || null }); form.reset(); reload(); } catch (x) { setErr((x as Error).message); }
    }}><div className="grid">
        <Field label="De"><select id="bde" name="from_program" defaultValue="livelo">{programs.map((p) => <option key={p.code} value={p.code}>{p.name}</option>)}</select></Field>
        <Field label="Para"><select id="bpara" name="to_program" defaultValue="smiles">{programs.filter((p) => !p.bank).map((p) => <option key={p.code} value={p.code}>{p.name}</option>)}</select></Field>
        <Field label="Bônus (%)"><input id="bpct" name="bonus_pct" type="number" min={1} max={300} required /></Field>
        <Field label="Válido até"><input id="bate" name="valid_until" type="date" min={plusDays(0)} /></Field>
        <Field label="Link do regulamento"><input id="burl" name="source_url" type="url" placeholder="https://" /></Field></div>
      <button className="primary">Cadastrar bônus</button>{err && <Fail>{err}</Fail>}</form>
  </Section>;
}
