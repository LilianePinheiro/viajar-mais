from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def now() -> datetime:
    return datetime.now(UTC)


TS = DateTime(timezone=True)


class Offer(Base):
    """Uma tarifa (cash) ou emissão (award) devolvida por uma fonte. Valores sempre por 1 adulto."""

    __tablename__ = "offers"
    id: Mapped[int] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    source: Mapped[str] = mapped_column(String(30))
    kind: Mapped[str] = mapped_column(String(5))  # cash | award
    data_status: Mapped[str] = mapped_column(String(10))  # live | cached
    origin: Mapped[str] = mapped_column(String(3))
    destination: Mapped[str] = mapped_column(String(3))
    trip_type: Mapped[str] = mapped_column(String(7))  # oneway | round
    depart_date: Mapped[date] = mapped_column(Date)
    return_date: Mapped[date | None] = mapped_column(Date)
    depart_at: Mapped[str | None] = mapped_column(String(32))
    return_at: Mapped[str | None] = mapped_column(String(32))
    cabin: Mapped[str] = mapped_column(String(10), default="economy")
    airlines: Mapped[list] = mapped_column(JSON, default=list)
    program: Mapped[str | None] = mapped_column(String(30))
    price: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(String(3))
    price_brl: Mapped[float | None] = mapped_column(Float)
    miles: Mapped[int | None] = mapped_column(Integer)
    taxes: Mapped[float | None] = mapped_column(Float)
    taxes_currency: Mapped[str | None] = mapped_column(String(3))
    taxes_brl: Mapped[float | None] = mapped_column(Float)
    duration_min: Mapped[int | None] = mapped_column(Integer)
    stops: Mapped[int | None] = mapped_column(Integer)
    seats: Mapped[int | None] = mapped_column(Integer)
    baggage: Mapped[str | None] = mapped_column(String(60))
    link: Mapped[str | None] = mapped_column(Text)
    source_ref: Mapped[str | None] = mapped_column(String(120))
    observed_at: Mapped[datetime | None] = mapped_column(TS)  # quando a FONTE viu o dado, se ela informar
    fetched_at: Mapped[datetime] = mapped_column(TS, default=now)  # quando NÓS consultamos
    expires_at: Mapped[datetime | None] = mapped_column(TS)
    __table_args__ = (
        Index("ix_offers_route", "kind", "origin", "destination", "trip_type", "cabin", "depart_date"),
        Index("ix_offers_fetched", "fetched_at"),
    )


class DailyPrice(Base):
    """Mínimo diário por rota: base dos gráficos e da média histórica."""

    __tablename__ = "daily_prices"
    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(5))
    origin: Mapped[str] = mapped_column(String(3))
    destination: Mapped[str] = mapped_column(String(3))
    trip_type: Mapped[str] = mapped_column(String(7))
    cabin: Mapped[str] = mapped_column(String(10))
    program: Mapped[str] = mapped_column(String(30), default="")
    min_price_brl: Mapped[float | None] = mapped_column(Float)
    min_miles: Mapped[int | None] = mapped_column(Integer)
    best_depart: Mapped[date | None] = mapped_column(Date)
    updated_at: Mapped[datetime] = mapped_column(TS, default=now)
    __table_args__ = (
        UniqueConstraint("day", "kind", "origin", "destination", "trip_type", "cabin", "program", name="uq_daily"),
        Index("ix_daily_route", "origin", "destination", "day"),
    )


class Watch(Base):
    """Rotina de monitoramento executada pelo worker."""

    __tablename__ = "watches"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    origins: Mapped[list] = mapped_column(JSON)
    destinations: Mapped[list] = mapped_column(JSON, default=list)  # vazio = qualquer destino
    mode: Mapped[str] = mapped_column(String(5), default="cash")  # cash | award | both
    trip_type: Mapped[str] = mapped_column(String(7), default="round")
    cabin: Mapped[str] = mapped_column(String(10), default="economy")
    window_days: Mapped[int] = mapped_column(Integer, default=180)
    interval_minutes: Mapped[int] = mapped_column(Integer, default=720)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_run_at: Mapped[datetime | None] = mapped_column(TS)
    last_status: Mapped[str | None] = mapped_column(Text)
    last_count: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(TS, default=now)


class AlertRule(Base):
    __tablename__ = "alert_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    # fare | price_drop | award | transfer_bonus | miles_promo
    type: Mapped[str] = mapped_column(String(20))
    scope: Mapped[str] = mapped_column(String(15), default="any")  # any | international | national
    origins: Mapped[list] = mapped_column(JSON, default=list)
    destinations: Mapped[list] = mapped_column(JSON, default=list)
    programs: Mapped[list] = mapped_column(JSON, default=list)
    trip_type: Mapped[str] = mapped_column(String(7), default="any")
    cabin: Mapped[str] = mapped_column(String(10), default="any")
    max_price_brl: Mapped[float | None] = mapped_column(Float)
    max_miles: Mapped[int | None] = mapped_column(Integer)
    min_savings_pct: Mapped[float | None] = mapped_column(Float)
    channels: Mapped[list] = mapped_column(JSON, default=lambda: ["panel"])
    frequency: Mapped[str] = mapped_column(String(10), default="immediate")  # immediate | hourly | daily
    cooldown_hours: Mapped[int] = mapped_column(Integer, default=72)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = mapped_column(TS, default=now)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("alert_rules.id", ondelete="SET NULL"))
    dedupe_key: Mapped[str] = mapped_column(String(160), index=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    metric: Mapped[float | None] = mapped_column(Float)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(TS, default=now, index=True)


class Delivery(Base):
    """Fila de entrega por canal, com novas tentativas."""

    __tablename__ = "deliveries"
    id: Mapped[int] = mapped_column(primary_key=True)
    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(10))  # telegram | email
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending | sent | failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    send_after: Mapped[datetime] = mapped_column(TS, default=now)
    sent_at: Mapped[datetime | None] = mapped_column(TS)


class MilePrice(Base):
    """Quanto vale 1.000 milhas de cada programa. É premissa editável, nunca dado de API."""

    __tablename__ = "mile_prices"
    program: Mapped[str] = mapped_column(String(30), primary_key=True)
    opportunity_brl: Mapped[float | None] = mapped_column(Float)  # quanto você deixa de ganhar ao usar
    acquisition_brl: Mapped[float | None] = mapped_column(Float)  # quanto custa comprar
    reference: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(TS, default=now)


class TransferBonus(Base):
    __tablename__ = "transfer_bonuses"
    id: Mapped[int] = mapped_column(primary_key=True)
    from_program: Mapped[str] = mapped_column(String(30))
    to_program: Mapped[str] = mapped_column(String(30))
    bonus_pct: Mapped[float] = mapped_column(Float)
    valid_until: Mapped[date | None] = mapped_column(Date)
    source_url: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TS, default=now)


class Promo(Base):
    """Item de feed RSS autorizado. Só título e link: o texto fica no site original."""

    __tablename__ = "promos"
    id: Mapped[int] = mapped_column(primary_key=True)
    url: Mapped[str] = mapped_column(String(600), unique=True)
    title: Mapped[str] = mapped_column(String(400))
    feed: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(20))  # transfer_bonus | miles_promo | fare | other
    programs: Mapped[list] = mapped_column(JSON, default=list)
    bonus_pct: Mapped[float | None] = mapped_column(Float)
    published_at: Mapped[datetime | None] = mapped_column(TS)
    fetched_at: Mapped[datetime] = mapped_column(TS, default=now)


class FxRate(Base):
    __tablename__ = "fx_rates"
    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    brl: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(40))
    quoted_at: Mapped[str | None] = mapped_column(String(40))
    fetched_at: Mapped[datetime] = mapped_column(TS, default=now)


class SourceCall(Base):
    """Registro de cada chamada externa: alimenta o limite diário e a página Fontes."""

    __tablename__ = "source_calls"
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(30))
    endpoint: Mapped[str] = mapped_column(String(80))
    ok: Mapped[bool] = mapped_column(Boolean)
    status: Mapped[int | None] = mapped_column(Integer)
    results: Mapped[int | None] = mapped_column(Integer)
    ms: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(String(300))
    at: Mapped[datetime] = mapped_column(TS, default=now)
    __table_args__ = (Index("ix_calls_source_at", "source", "at"),)


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
