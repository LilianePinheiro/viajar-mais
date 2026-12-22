"""Contador de uso das APIs. Usa sessão própria: os conectores rodam em threads."""
from datetime import UTC, datetime

from sqlalchemy import func, select

from ..connectors.base import BudgetExceeded
from ..db import session_scope
from ..models import SourceCall


def day_start() -> datetime:
    return datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


class Meter:
    def used_today(self, source: str) -> int:
        with session_scope() as db:
            return db.scalar(select(func.count()).select_from(SourceCall)
                             .where(SourceCall.source == source, SourceCall.at >= day_start())) or 0

    def check(self, source: str, limit: int) -> None:
        if self.used_today(source) >= limit:
            raise BudgetExceeded(f"Limite diário de {limit} consultas a {source} atingido. Volta à meia-noite (UTC).")

    def record(self, source, endpoint, ok, status, ms, error=None) -> None:
        with session_scope() as db:
            db.add(SourceCall(source=source, endpoint=endpoint[:80], ok=ok, status=status, ms=ms,
                              error=(error or None) and error[:300]))
