"""Registro das fontes ativas e das que foram avaliadas e ficaram de fora, com o motivo."""
from .base import Connector
from .duffel import Duffel
from .seats_aero import SeatsAero
from .travelpayouts import Travelpayouts

FARE_CONNECTORS: list[type[Connector]] = [Travelpayouts, Duffel, SeatsAero]

INFO = {
    "travelpayouts": dict(
        what="Tarifas em dinheiro encontradas por usuários do Aviasales nos últimos dias",
        status="cached", cost="Grátis (cadastro de afiliado)", env=["TRAVELPAYOUTS_TOKEN"],
        signup="https://www.travelpayouts.com",
        limits="Só econômica. Rotas pouco buscadas no Aviasales podem não aparecer."),
    "duffel": dict(
        what="Tarifas ao vivo para confirmar preço antes de comprar",
        status="live", cost="Pago por uso; buscas além de 1.500 por reserva custam cerca de US$ 0,005 cada",
        env=["DUFFEL_TOKEN"], signup="https://app.duffel.com/join",
        limits="Exige rota e datas exatas. Não inclui todas as companhias."),
    "seats_aero": dict(
        what="Assentos disponíveis para emitir com milhas em mais de 20 programas, inclusive Smiles e Azul",
        status="cached", cost="Assinatura Pro, US$ 9,99 por mês", env=["SEATS_AERO_API_KEY"],
        signup="https://seats.aero", limits="1.000 chamadas por dia, uso pessoal. Não cobre LATAM Pass nem TAP."),
}

UNAVAILABLE = [
    dict(name="Amadeus Flight Offers Search", reason="O portal Self-Service foi encerrado em 17/07/2026. "
         "Resta o Enterprise, que exige contrato comercial."),
    dict(name="Google Flights", reason="Não há API oficial. Serviços de terceiros raspam a página, o que este "
         "projeto não faz. Usamos apenas um link para você conferir a tarifa."),
    dict(name="LATAM Pass, TAP Miles&Go, British Airways Club", reason="Não localizamos API pública nem cobertura "
         "confirmada no Seats.aero. Confira direto no site do programa."),
    dict(name="Livelo", reason="Sem API pública de bônus. Cadastre os bônus à mão ou use feeds RSS."),
    dict(name="Kiwi Tequila", reason="Novos parceiros só por convite desde 2024."),
    dict(name="Skyscanner", reason="API restrita a parceiros comerciais aprovados."),
]


def build(meter=None, transport=None) -> list[Connector]:
    return [c(meter=meter, transport=transport) for c in FARE_CONNECTORS]
