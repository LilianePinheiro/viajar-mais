"""Persistência das ofertas, conversão para reais e leitura das ofertas vigentes."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..config import get_settings
from ..connectors.base import RawOffer
from ..models import DailyPrice, FxRate, Offer, now

FRESH_HOURS = 48


def local_today() -> date:
    return datetime.now(ZoneInfo(get_settings().timezone)).date()


def rates(db: Session) -> dict[str, float]:
    return {"BRL": 1.0} | {r.currency: r.brl for r in db.scalars(select(FxRate))}


def _brl(amount: float | None, cur: str | None, fx: dict) -> float | None:
    return round(amount * fx[cur], 2) if amount is not None and cur in fx else None


def save(db: Session, raws: list[RawOffer]) -> tuple[int, list[str]]:
    """Grava/atualiza ofertas e o mínimo do dia. Moeda sem câmbio oficial fica sem valor em reais."""
    if not raws:
        return 0, []
    fx, missing, rows, at = rates(db), set(), {}, now()
    for r in raws:
        fp = r.fingerprint()
        price_brl, taxes_brl = _brl(r.price, r.currency, fx), _brl(r.taxes, r.taxes_currency, fx)
        if r.price is not None and price_brl is None:
            missing.add(r.currency)
        if r.taxes is not None and taxes_brl is None:
            missing.add(r.taxes_currency)
        row = {k: getattr(r, k) for k in RawOffer.__dataclass_fields__}
        row |= dict(fingerprint=fp, price_brl=price_brl, taxes_brl=taxes_brl, fetched_at=at)
        old = rows.get(fp)
        if old is None or (row["price_brl"] or row["miles"] or 0) < (old["price_brl"] or old["miles"] or 0):
            rows[fp] = row
    values = list(rows.values())
    for i in range(0, len(values), 500):
        st = insert(Offer).values(values[i:i + 500])
        db.execute(st.on_conflict_do_update(index_elements=["fingerprint"], set_={
            c.name: st.excluded[c.name] for c in Offer.__table__.columns if c.name not in ("id", "fingerprint")}))
    _save_daily(db, values)
    db.commit()
    notes = [f"Sem câmbio oficial para {', '.join(sorted(c for c in missing if c))}: valores ficaram fora da "
             "comparação em reais."] if missing else []
    return len(values), notes


def _save_daily(db: Session, rows: list[dict]) -> None:
    day, best = local_today(), {}
    for r in rows:
        metric = r["price_brl"] if r["kind"] == "cash" else r["miles"]
        if metric is None:
            continue
        k = (r["kind"], r["origin"], r["destination"], r["trip_type"], r["cabin"], r["program"] or "")
        if k not in best or metric < best[k][0]:
            best[k] = (metric, r)
    values = [dict(day=day, kind=k[0], origin=k[1], destination=k[2], trip_type=k[3], cabin=k[4], program=k[5],
                   min_price_brl=r["price_brl"], min_miles=r["miles"], best_depart=r["depart_date"], updated_at=now())
              for k, (_, r) in best.items()]
    if not values:
        return
    t = DailyPrice.__table__.c
    for i in range(0, len(values), 500):
        st = insert(DailyPrice).values(values[i:i + 500])
        x = st.excluded
        better = or_(x.min_price_brl < t.min_price_brl, x.min_miles < t.min_miles)
        db.execute(st.on_conflict_do_update(constraint="uq_daily", where=better, set_={
            "min_price_brl": x.min_price_brl, "min_miles": x.min_miles, "best_depart": x.best_depart,
            "updated_at": x.updated_at}))


def current(db: Session, *, kind: str | None = None, origins=None, destinations=None, trip_type: str | None = None,
            cabin: str | None = None, date_from: date | None = None, date_to: date | None = None,
            max_age_hours: int = FRESH_HOURS, limit: int = 20000) -> list[Offer]:
    """Ofertas vigentes: consultadas há pouco, com partida futura e não expiradas."""
    at = now()
    q = select(Offer).where(Offer.fetched_at >= at - timedelta(hours=max_age_hours),
                            Offer.depart_date >= max(date_from or local_today(), local_today()),
                            or_(Offer.expires_at.is_(None), Offer.expires_at > at))
    if kind:
        q = q.where(Offer.kind == kind)
    if origins:
        q = q.where(Offer.origin.in_(origins))
    if destinations:
        q = q.where(Offer.destination.in_(destinations))
    if trip_type and trip_type != "any":
        q = q.where(Offer.trip_type == trip_type)
    if cabin and cabin != "any":
        q = q.where(Offer.cabin == cabin)
    if date_to:
        q = q.where(Offer.depart_date <= date_to)
    return list(db.scalars(q.order_by(func.coalesce(Offer.price_brl, Offer.miles)).limit(limit)))
