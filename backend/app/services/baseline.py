"""Com o que comparar um preço.

1. Histórico próprio: mediana dos mínimos diários dos últimos 90 dias (a partir de 7 dias coletados).
2. Enquanto não há histórico: mediana dos menores preços de cada mês de partida (a partir de 4 meses).

Nos dois casos compara-se mínimo com mínimo. Comparar com a mediana de todos os dias faria qualquer
terça-feira comum parecer promoção.
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
from statistics import median

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..models import DailyPrice, Offer, now
from . import store

MIN_HISTORY_DAYS = 7
MIN_MONTHS = 4


@dataclass
class Reference:
    value: float
    basis: str  # history | months
    samples: int

    @property
    def text(self) -> str:
        if self.basis == "history":
            return f"mediana de {self.samples} dias de histórico"
        return f"mediana dos menores preços de {self.samples} meses (histórico ainda curto)"


def _key(o):
    return (o.kind, o.origin, o.destination, o.trip_type, o.cabin, o.program or "")


class Baselines:
    """Carrega de uma vez as referências das rotas presentes em `offers`."""

    def __init__(self, db: Session, offers: list[Offer]):
        self.history: dict[tuple, list[float]] = defaultdict(list)
        self.months: dict[tuple, list[float]] = defaultdict(list)
        keys = {_key(o) for o in offers}
        if not keys:
            return
        origins, dests, today = {k[1] for k in keys}, {k[2] for k in keys}, store.local_today()
        for r in db.scalars(select(DailyPrice).where(
                DailyPrice.day >= today - timedelta(days=90), DailyPrice.day < today,
                DailyPrice.origin.in_(origins), DailyPrice.destination.in_(dests))):
            v = r.min_price_brl if r.kind == "cash" else r.min_miles
            if v:
                self.history[_key(r)].append(v)
        month = func.to_char(Offer.depart_date, "YYYY-MM")
        value = func.min(case((Offer.kind == "cash", Offer.price_brl), else_=Offer.miles))
        cols = (Offer.kind, Offer.origin, Offer.destination, Offer.trip_type, Offer.cabin,
                func.coalesce(Offer.program, ""))
        for *k, _, v in db.execute(select(*cols, month, value).where(
                Offer.fetched_at >= now() - timedelta(hours=store.FRESH_HOURS), Offer.depart_date >= today,
                Offer.origin.in_(origins), Offer.destination.in_(dests)).group_by(*cols, month)):
            if v:
                self.months[tuple(k)].append(v)

    def get(self, o: Offer) -> Reference | None:
        for basis, data, need in (("history", self.history, MIN_HISTORY_DAYS), ("months", self.months, MIN_MONTHS)):
            values = data.get(_key(o), [])
            if len(values) >= need:
                return Reference(round(median(values), 2), basis, len(values))
        return None
