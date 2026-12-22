"""Rotinas de monitoramento executadas pelo worker, sem depender de ninguém com o painel aberto."""
import logging
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..connectors.base import Query
from ..data import geo
from ..models import Notification, Offer, Promo, SourceCall, Watch, now
from . import cache, store
from .search import run_sources

log = logging.getLogger("viajar.monitor")


def due(db: Session) -> list[Watch]:
    """Rio e São Paulo primeiro: se o limite diário acabar, quem fica para depois são as outras origens."""
    rows = [w for w in db.scalars(select(Watch).where(Watch.active))
            if w.last_run_at is None or w.last_run_at + timedelta(minutes=w.interval_minutes) <= now()]
    return sorted(rows, key=lambda w: (not set(geo.expand(w.origins)) & set(geo.PRIORITY),
                                       w.last_run_at.timestamp() if w.last_run_at else 0))


def to_query(w: Watch) -> Query:
    today = store.local_today()
    return Query(tuple(geo.expand(w.origins)), tuple(geo.expand(w.destinations)), today + timedelta(days=1),
                 today + timedelta(days=w.window_days), trip_type=w.trip_type, cabin=w.cabin)


def run_watch(db: Session, watch_id: int) -> dict:
    with cache.lock(f"watch:{watch_id}", 900) as got:
        if not got:
            return {"skipped": "já em execução ou Redis indisponível"}
        w = db.get(Watch, watch_id)
        if not w:
            return {"skipped": "rotina removida"}
        # Duffel fica fora da varredura: custa por busca e só aceita data exata.
        cov = run_sources(db, to_query(w), w.mode, only=["travelpayouts", "seats_aero"], force=True)
        w.last_run_at = now()
        w.last_count = sum(c["count"] for c in cov)
        w.last_status = " | ".join(
            f"{c['label']}: " + (f"{c['count']} ofertas" if c["status"] == "ok" else (c["notes"] or ["erro"])[-1])
            for c in cov)
        db.commit()
        log.info("rotina %s: %s", w.name, w.last_status)
        return {"count": w.last_count, "status": w.last_status}


def purge(db: Session, days: int) -> None:
    """Descarta ofertas velhas. O histórico (daily_prices) é mantido."""
    limit = now() - timedelta(days=days)
    db.execute(delete(Offer).where(Offer.fetched_at < limit))
    db.execute(delete(SourceCall).where(SourceCall.at < limit))
    db.execute(delete(Notification).where(Notification.created_at < now() - timedelta(days=180)))
    db.execute(delete(Promo).where(Promo.fetched_at < now() - timedelta(days=90)))
    db.commit()
