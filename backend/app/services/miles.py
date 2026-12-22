"""Dinheiro x milhas.

custo efetivo   = milhas/1000 x valor do milheiro + taxas
valor obtido    = (tarifa em dinheiro - taxas) / milhas x 1000   -> R$ por milheiro
economia        = tarifa em dinheiro - custo efetivo
"""
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..connectors.base import Query
from ..data import geo
from ..data.programs import PROGRAMS, program_name
from ..models import MilePrice, Offer, TransferBonus
from . import store

INDIFFERENT_PCT = 5.0
DEFAULT_MIN_NIGHTS = 3  # sem filtro de noites, não parear ida e volta coladas


@dataclass
class Valuation:
    cash_brl: float | None = None
    cash_exact_date: bool = False
    cash_source: str | None = None
    value_per_k: float | None = None
    opportunity_per_k: float | None = None
    effective_brl: float | None = None
    savings_brl: float | None = None
    savings_pct: float | None = None
    acquisition_brl: float | None = None
    transfer: dict | None = None
    verdict: str = "insufficient"  # miles | cash | even | insufficient
    missing: list[str] | None = None

    def dict(self) -> dict:
        return asdict(self)


def calculate(miles: int, taxes_brl: float | None, cash_brl: float | None, opportunity: float | None,
              acquisition: float | None = None) -> Valuation:
    v = Valuation(cash_brl=cash_brl, opportunity_per_k=opportunity, missing=[])
    if taxes_brl is None:
        v.missing.append("taxas de emissão")
    if cash_brl is None:
        v.missing.append("tarifa em dinheiro equivalente")
    if opportunity is None:
        v.missing.append("valor do milheiro deste programa")
    k = miles / 1000
    if taxes_brl is not None:
        if cash_brl is not None:
            v.value_per_k = round((cash_brl - taxes_brl) / k, 2)
        if opportunity is not None:
            v.effective_brl = round(k * opportunity + taxes_brl, 2)
        if acquisition is not None:
            v.acquisition_brl = round(k * acquisition + taxes_brl, 2)
    if v.effective_brl is not None and cash_brl:
        v.savings_brl = round(cash_brl - v.effective_brl, 2)
        v.savings_pct = round(100 * v.savings_brl / cash_brl, 1)
        v.verdict = ("miles" if v.savings_pct > INDIFFERENT_PCT else
                     "cash" if v.savings_pct < -INDIFFERENT_PCT else "even")
    return v


class CashIndex:
    """Tarifas em dinheiro por cidade de origem/destino, para achar o equivalente de cada emissão."""

    def __init__(self, offers: list[Offer]):
        self.by: dict[tuple, list[Offer]] = defaultdict(list)
        for o in offers:
            if o.kind == "cash" and o.price_brl:
                self.by[(geo.metro(o.origin), geo.metro(o.destination), o.trip_type, o.cabin)].append(o)

    def find(self, a: Offer, tolerance: int = 3) -> tuple[Offer, bool] | None:
        rows = self.by.get((geo.metro(a.origin), geo.metro(a.destination), a.trip_type, a.cabin), [])

        def gap(x: Offer) -> int:
            g = abs((x.depart_date - a.depart_date).days)
            return max(g, abs((x.return_date - a.return_date).days)) if x.return_date and a.return_date else g

        exact = [x for x in rows if gap(x) == 0]
        pool = exact or [x for x in rows if gap(x) <= tolerance]
        return (min(pool, key=lambda x: x.price_brl), bool(exact)) if pool else None


class Valuer:
    def __init__(self, db: Session, cash: list[Offer]):
        self.cash = CashIndex(cash)
        self.prices = {p.program: p for p in db.scalars(select(MilePrice))}
        today = store.local_today()
        self.bonuses: dict[str, list[TransferBonus]] = defaultdict(list)
        for b in db.scalars(select(TransferBonus).where(
                or_(TransferBonus.valid_until.is_(None), TransferBonus.valid_until >= today))):
            self.bonuses[b.to_program].append(b)

    def value(self, a: Offer) -> Valuation:
        p = self.prices.get(a.program)
        ref = self.cash.find(a)
        v = calculate(a.miles, a.taxes_brl, ref[0].price_brl if ref else None,
                      p.opportunity_brl if p else None, p.acquisition_brl if p else None)
        if ref:
            v.cash_exact_date, v.cash_source = ref[1], ref[0].source
        v.transfer = self._transfer(a)
        return v

    def _transfer(self, a: Offer) -> dict | None:
        """Melhor bônus cadastrado. É cálculo informativo: transferir é irreversível."""
        options = []
        for b in self.bonuses.get(a.program, []):
            points = round(a.miles / (1 + b.bonus_pct / 100))
            src = self.prices.get(b.from_program)
            unit = (src.opportunity_brl or src.acquisition_brl) if src else None
            options.append({
                "from": program_name(b.from_program), "bonus_pct": b.bonus_pct, "points": points,
                "valid_until": b.valid_until.isoformat() if b.valid_until else None, "source_url": b.source_url,
                "cost_brl": round(points / 1000 * unit + a.taxes_brl, 2) if unit and a.taxes_brl is not None else None,
                "warning": "Só transfira depois de ver o assento disponível no site do programa: "
                           "a transferência não tem volta."})
        return min(options, key=lambda o: o["points"]) if options else None


def pair_awards(legs: list[Offer], q: Query, limit_per_program: int = 15) -> list[Offer]:
    """Monta ida e volta somando dois trechos do MESMO programa. Devolve ofertas só em memória."""
    out_legs, back_legs = defaultdict(list), defaultdict(list)
    for o in legs:
        if o.origin in q.origins and o.destination in q.destinations:
            out_legs[o.program].append(o)
        elif o.origin in q.destinations and o.destination in q.origins:
            back_legs[o.program].append(o)
    result = []
    for program, outs in out_legs.items():
        backs: dict[date, Offer] = {}
        for b in back_legs.get(program, []):
            if b.depart_date not in backs or b.miles < backs[b.depart_date].miles:
                backs[b.depart_date] = b
        pairs = []
        for o in sorted(outs, key=lambda x: x.miles)[:60]:
            lo = o.depart_date + timedelta(days=DEFAULT_MIN_NIGHTS if q.min_nights is None else q.min_nights)
            hi = o.depart_date + timedelta(days=q.max_nights or 30)
            if q.return_from:
                lo = max(lo, q.return_from)
            if q.return_to:
                hi = min(hi, q.return_to)
            fits = [b for d, b in backs.items() if lo <= d <= hi]
            if fits:
                b = min(fits, key=lambda x: x.miles)
                pairs.append((o.miles + b.miles, o, b))
        pairs.sort(key=lambda p: p[0])
        result += [_combine(o, b) for _, o, b in pairs[:limit_per_program]]
    return result


def _combine(o: Offer, b: Offer) -> Offer:
    known = o.taxes_brl is not None and b.taxes_brl is not None
    tax = round(o.taxes_brl + b.taxes_brl, 2) if known else None
    return Offer(
        fingerprint=f"pair:{o.id}:{b.id}", source=o.source, kind="award", data_status=o.data_status,
        origin=o.origin, destination=o.destination, trip_type="round", depart_date=o.depart_date,
        return_date=b.depart_date, cabin=o.cabin, airlines=list(dict.fromkeys(o.airlines + b.airlines)),
        program=o.program, miles=o.miles + b.miles, taxes=tax, taxes_currency="BRL" if known else None,
        taxes_brl=tax, stops=0 if o.stops == 0 and b.stops == 0 else None,
        seats=min((s for s in (o.seats, b.seats) if s), default=None), link=o.link,
        source_ref=f"{o.source_ref},{b.source_ref}",
        observed_at=min((x for x in (o.observed_at, b.observed_at) if x), default=None),
        fetched_at=min(o.fetched_at, b.fetched_at))


def programs_overview(db: Session) -> list[dict]:
    prices = {p.program: p for p in db.scalars(select(MilePrice))}
    out = []
    for code, p in PROGRAMS.items():
        mp = prices.get(code)
        out.append({"code": code, "name": p["name"], "alliance": p["alliance"], "url": p["url"],
                    "bank": p.get("bank", False), "market": p.get("market"), "partners": p["partners"],
                    "automatic": bool(p["seats_source"]),
                    "opportunity_brl": mp.opportunity_brl if mp else None,
                    "acquisition_brl": mp.acquisition_brl if mp else None,
                    "reference": mp.reference if mp else None,
                    "updated_at": mp.updated_at if mp else None})
    return out
