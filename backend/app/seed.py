"""Configuração inicial: rotinas e alertas padrão. Só preenche tabelas vazias e NUNCA cria ofertas."""
from datetime import UTC, datetime

from sqlalchemy import func, select

from .data.geo import BR_HUBS
from .db import session_scope
from .models import AlertRule, MilePrice, Watch


def _empty(db, model) -> bool:
    return not db.scalar(select(func.count()).select_from(model))


def run() -> None:
    with session_scope() as db:
        if _empty(db, Watch):
            db.add_all([
                Watch(name="Rio de Janeiro para qualquer lugar", origins=["RIO"], mode="cash", interval_minutes=360),
                Watch(name="São Paulo para qualquer lugar", origins=["SAO"], mode="cash", interval_minutes=360),
                Watch(name="Rio e São Paulo, só ida", origins=["RIO", "SAO"], mode="cash", trip_type="oneway",
                      interval_minutes=720),
                Watch(name="Milhas saindo do Rio e de São Paulo", origins=["RIO", "SAO"], mode="award",
                      trip_type="oneway", interval_minutes=720),
                Watch(name="Outras capitais brasileiras", origins=BR_HUBS, mode="cash", interval_minutes=1440),
            ])
        if _empty(db, AlertRule):
            ch = ["panel", "telegram", "email"]
            db.add_all([
                AlertRule(name="Internacional barata saindo do Rio", type="fare", scope="international",
                          origins=["RIO"], min_savings_pct=30, channels=ch),
                AlertRule(name="Internacional barata saindo de São Paulo", type="fare", scope="international",
                          origins=["SAO"], min_savings_pct=30, channels=ch),
                AlertRule(name="Nacional muito abaixo da referência", type="fare", scope="national",
                          origins=["RIO", "SAO"], min_savings_pct=40, channels=ch, frequency="daily"),
                AlertRule(name="Emissão com milhas vantajosa", type="award", origins=["RIO", "SAO"],
                          min_savings_pct=25, channels=ch),
                AlertRule(name="Queda de preço nas rotas do Rio e de São Paulo", type="price_drop",
                          origins=["RIO", "SAO"], min_savings_pct=20, channels=ch, frequency="daily"),
                AlertRule(name="Transferência bonificada", type="transfer_bonus", channels=ch),
                AlertRule(name="Promoções de milhas", type="miles_promo", channels=ch, frequency="daily"),
            ])
        if _empty(db, MilePrice):
            voa = ("Cotação de mercado publicada por voamilhas.com.br em 15/12/2026. Varia toda semana: "
                   "ajuste ao valor que você consegue.")
            at = datetime(2026, 12, 15, tzinfo=UTC)
            db.add_all([
                MilePrice(program="smiles", opportunity_brl=15, reference=voa, updated_at=at),
                MilePrice(program="latam", opportunity_brl=24, reference=voa, updated_at=at),
                MilePrice(program="azul", opportunity_brl=13, reference=voa, updated_at=at),
                MilePrice(program="livelo", opportunity_brl=23, acquisition_brl=70, updated_at=at, reference=(
                    "Uso: estimativa milhasbot.com.br, dez/2026. Compra: preço cheio sem clube, dez/2026.")),
            ])


if __name__ == "__main__":
    run()
