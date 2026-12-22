"""Calendário de preços: menor tarifa por dia, semana e mês."""
from collections import defaultdict
from datetime import timedelta
from statistics import median

from sqlalchemy.orm import Session

from ..connectors.base import Query
from . import present
from .search import collect, coverage_warning, run_sources

WEEKDAYS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


def build(db: Session, q: Query, kind: str = "cash", program: str | None = None) -> dict:
    coverage = run_sources(db, q, kind, method="calendar")
    cash, awards = collect(db, q, kind)
    offers = [o for o in cash if o.price_brl] if kind == "cash" else [
        a for a in awards if not program or a.program == program]

    def val(o):
        return o.price_brl if kind == "cash" else o.miles

    best = {}
    for o in offers:
        if o.depart_date not in best or val(o) < val(best[o.depart_date]):
            best[o.depart_date] = o
    days = [{"date": d.isoformat(), "value": val(o) * q.passengers, "offer": present.offer(o, q.passengers)}
            for d, o in sorted(best.items())]

    def group(key):
        g = defaultdict(list)
        for d, o in best.items():
            g[key(d)].append((val(o), d))
        return g

    months = [{"month": k, "min": min(v)[0] * q.passengers, "median": median(x for x, _ in v) * q.passengers,
               "best_date": min(v)[1].isoformat(), "days": len(v)}
              for k, v in sorted(group(lambda d: d.strftime("%Y-%m")).items())]
    weeks = sorted(({"week": k.isoformat(), "min": min(v)[0] * q.passengers, "best_date": min(v)[1].isoformat(),
                     "days": len(v)} for k, v in group(lambda d: d - timedelta(days=d.weekday())).items()),
                   key=lambda w: w["min"])[:5]
    weekdays = [{"weekday": WEEKDAYS[k], "median": median(x for x, _ in v) * q.passengers, "days": len(v)}
                for k, v in sorted(group(lambda d: d.weekday()).items())]
    window = (q.date_to - q.date_from).days + 1
    return {"days": days, "months": months, "weeks": weeks, "weekdays": weekdays, "kind": kind,
            "covered_days": len(days), "window_days": window, "coverage": coverage,
            "warning": coverage_warning(coverage)}
