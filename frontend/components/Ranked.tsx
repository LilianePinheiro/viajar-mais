"use client";
import { useState } from "react";
import type { Rankings } from "@/lib/types";
import { OfferList } from "./OfferRow";
import { Empty, Tabs } from "./ui";

const NOTE = {
  overall: "Nota de 0 a 100 com os pesos definidos em Ajustes.",
  cash: "Do menor para o maior preço em reais.",
  miles: "Pela economia real frente ao dinheiro, não pela menor quantidade de milhas.",
};
export default function Ranked({ r }: { r: Rankings }) {
  const [tab, setTab] = useState<"overall" | "cash" | "miles">("overall");
  return <>
    <Tabs value={tab} onChange={setTab} options={[["overall", "Melhor custo-benefício"], ["cash", "Mais barato em dinheiro"], ["miles", "Mais econômico em milhas"]]} />
    <p className="note">{NOTE[tab]}</p>
    <OfferList items={r[tab]} empty={<Empty title="Nada neste ranking">
      {tab === "miles" ? "Nenhuma emissão com milhas encontrada. Confira em Fontes se o Seats.aero está configurado." : "Nenhuma tarifa encontrada. Amplie as datas ou tente outra origem."}</Empty>} />
  </>;
}
