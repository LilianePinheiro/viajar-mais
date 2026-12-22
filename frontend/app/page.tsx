"use client";
import Link from "next/link";
import { OfferList } from "@/components/OfferRow";
import { usePax } from "@/components/Shell";
import { Empty, Fail, Loading, Section } from "@/components/ui";
import { useApi } from "@/lib/api";
import { brl, day, num, pct, when } from "@/lib/format";
import type { Offer, Place } from "@/lib/types";

type Dash = {
  best: Offer[]; international: Offer[]; national: Offer[]; miles: Offer[]; rio: Offer[]; sao_paulo: Offer[]; total: number;
  last_update: string | null; unread: number; sources: { label: string; configured: boolean }[];
  drops: { origin: Place; destination: Place; trip_type: string; cabin: string; before: number; now: number; pct: number; before_day: string }[];
  promos: { id: number; title: string; url: string; feed: string }[];
};

export default function Home() {
  const { pax } = usePax();
  const { data: d, error } = useApi<Dash>(`/dashboard?passengers=${pax}`);
  if (error) return <Fail>{error}</Fail>;
  if (!d) return <Loading>Reunindo oportunidades</Loading>;
  const off = d.sources.filter((s) => !s.configured);
  const top = d.best[0];
  return <>
    {top ? <div className="hero">
      <p>Melhor oportunidade agora</p>
      <h1>{top.origin.city} para {top.destination.city}</h1>
      <div className="heroprice">{top.kind === "cash" ? brl(top.total_brl) : `${num(top.total_miles)} milhas`}
        <small>{day(top.depart_date)}{top.return_date ? ` a ${day(top.return_date)}` : ", só ida"}, {pax > 1 ? `${pax} pessoas` : "1 pessoa"}. {top.confirmed ? "Preço ao vivo." : "Dado em cache, a confirmar."}</small></div>
      <p className="herometa">{num(d.total)} oportunidades de saídas brasileiras, atualizadas em {when(d.last_update)}</p>
    </div> : <div className="hero"><h1>Ainda não há ofertas coletadas</h1>
      <p className="herometa">{off.length === d.sources.length
        ? <>Nenhuma fonte de tarifas tem chave configurada. Comece pela Travelpayouts, que é gratuita: <Link href="/fontes">ver como configurar</Link>.</>
        : <>O monitoramento busca sozinho a cada poucos minutos. Você também pode <Link href="/busca">fazer uma busca agora</Link>.</>}</p></div>}
    {top && off.length > 0 && <p className="note">Sem chave: {off.map((s) => s.label).join(", ")}. <Link href="/fontes">Configurar fontes</Link></p>}
    {top && <>
      <Section title="Melhores oportunidades do dia" action={<Link href="/oportunidades">Ver todas</Link>}><OfferList items={d.best} empty={null} /></Section>
      <div className="cols">
        <Section title="Saindo do Rio de Janeiro"><OfferList items={d.rio} empty={<Empty title="Nada coletado ainda para GIG e SDU" />} /></Section>
        <Section title="Saindo de São Paulo"><OfferList items={d.sao_paulo} empty={<Empty title="Nada coletado ainda para GRU, CGH e VCP" />} /></Section>
      </div>
      <Section title="Últimas quedas de preço" note="Menor preço de hoje contra a coleta anterior, por pessoa.">
        {d.drops.length ? <ul className="drops">{d.drops.map((x, i) => <li key={i}><Link href={`/historico?o=${x.origin.code}&d=${x.destination.code}&t=${x.trip_type}`}>
          <span>{x.origin.city} para {x.destination.city}{x.trip_type === "oneway" ? ", só ida" : ""}</span><s>{brl(x.before)}</s><strong>{brl(x.now)}</strong><span className="good">caiu {pct(x.pct)}</span></Link></li>)}</ul>
          : <Empty title="Nenhuma queda relevante">Este quadro precisa de pelo menos dois dias de coleta.</Empty>}</Section>
      <div className="cols">
        <Section title="Promoções internacionais"><OfferList items={d.international} empty={<Empty title="Nenhuma tarifa internacional coletada" />} /></Section>
        <Section title="Promoções nacionais"><OfferList items={d.national} empty={<Empty title="Nenhuma tarifa nacional coletada" />} /></Section>
      </div>
      <Section title="Oportunidades em milhas"><OfferList items={d.miles} empty={<Empty title="Nenhuma emissão coletada">Emissões vêm do Seats.aero, que exige chave Pro.</Empty>} /></Section>
    </>}
    {d.promos.length > 0 && <Section title="Notícias de milhas e promoções" note="Título e link dos feeds que você autorizou."><ul className="plainlist">{d.promos.map((p) => <li key={p.id}><a href={p.url} target="_blank" rel="noopener noreferrer">{p.title}</a> <small>{p.feed}</small></li>)}</ul></Section>}
  </>;
}
