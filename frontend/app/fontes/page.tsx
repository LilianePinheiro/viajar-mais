"use client";
import { Empty, Fail, Loading, Section } from "@/components/ui";
import { useApi } from "@/lib/api";
import { brl2, num, when } from "@/lib/format";

type Src = {
  name: string; label: string; configured: boolean; what: string; cost: string; env: string[]; signup: string; limits: string; used_today: number; daily_limit: number;
  last_ok: string | null; last_error: { at: string; message: string } | null; offers: number;
};
type Res = { sources: Src[]; unavailable: { name: string; reason: string }[]; fx: { currency: string; brl: number; source: string; quoted_at: string; fetched_at: string }[]; channels: Record<string, boolean>; feeds: number; redis: boolean };

export default function Fontes() {
  const { data: d, error } = useApi<Res>("/sources");
  if (error) return <Fail>{error}</Fail>;
  if (!d) return <Loading />;
  return <><h1>Fontes de dados</h1><p>Nenhum sistema pesquisa todas as companhias. Aqui está exatamente o que este consulta.</p>
    <div className="sources">{d.sources.map((s) => <article key={s.name} className={s.configured ? "on" : ""}><h2>{s.label}</h2><p><strong>{s.configured ? "Configurada" : "Falta a chave"}</strong></p><p>{s.what}.</p>
      <dl><div><dt>Custo</dt><dd>{s.cost}</dd></div><div><dt>Limites</dt><dd>{s.limits}</dd></div>
        {s.configured ? <><div><dt>Uso hoje</dt><dd>{num(s.used_today)} de {num(s.daily_limit)} consultas</dd></div><div><dt>Última resposta</dt><dd>{when(s.last_ok)}</dd></div><div><dt>Ofertas gravadas</dt><dd>{num(s.offers)}</dd></div></>
          : <div><dt>Como ativar</dt><dd>Crie a conta em <a href={s.signup} target="_blank" rel="noopener noreferrer">{s.signup.replace("https://", "")}</a>, grave a chave em <code>{s.env.join(", ")}</code> no arquivo <code>.env</code> do servidor e reinicie.</dd></div>}</dl>
      {s.last_error && <Fail>Último erro de hoje, {when(s.last_error.at)}: {s.last_error.message}</Fail>}</article>)}</div>
    <Section title="Câmbio">{d.fx.length ? <ul className="plainlist">{d.fx.map((f) => <li key={f.currency}>{f.currency}: {brl2(f.brl)}, {f.source}, boletim de {f.quoted_at?.slice(0, 16)}</li>)}</ul> : <Empty title="Câmbio ainda não carregado">Valores em outras moedas ficam fora da comparação até o worker consultar o Banco Central.</Empty>}</Section>
    <Section title="Serviços"><ul className="plainlist"><li>Telegram: {d.channels.telegram ? "configurado" : "não configurado"}</li><li>E-mail: {d.channels.email ? "configurado" : "não configurado"}</li><li>Feeds de promoções: {d.feeds || "nenhum autorizado"}</li><li>Redis: {d.redis ? "ativo" : "fora do ar, sem ele as rotinas não rodam"}</li></ul></Section>
    <Section title="Avaliadas e não integradas"><ul className="plainlist">{d.unavailable.map((u) => <li key={u.name}><strong>{u.name}</strong>: {u.reason}</li>)}</ul></Section></>;
}
