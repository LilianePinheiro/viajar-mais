"""Origens e destinos alternativos, com o custo TOTAL da estratégia.

Cada linha do custo diz se é preço de fonte ("fare") ou premissa sua ("estimate"). Se faltar o preço do
deslocamento, a estratégia aparece como incompleta e fica fora do ranking: nada é preenchido no chute.
"""
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from ..connectors.base import Query
from ..data import geo
from ..models import Offer
from . import present, settings_store, store
from .search import _in_window, coverage_warning, run_sources

GROUND_MAX_KM = 550
CANDIDATES_PER_ROUTE = 6


def _parse(v: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00")) if v else None
    except ValueError:
        return None


def _gap_minutes(pos: Offer, main: Offer) -> int | None:
    """Minutos entre a chegada do posicionamento e a saída do voo principal."""
    a, b = _parse(pos.depart_at), _parse(main.depart_at)
    if not a or not b or pos.duration_min is None or (a.tzinfo is None) != (b.tzinfo is None):
        return None
    return int((b - a).total_seconds() / 60) - pos.duration_min


def ground_km(a: str, b: str) -> float | None:
    d = geo.distance_km(a, b)
    return d * 1.25 if d is not None and d * 1.25 <= GROUND_MAX_KM else None


def _line(label: str, amount: float, kind: str, detail: str | None = None) -> dict:
    return {"label": label, "amount_brl": round(amount, 2), "kind": kind, "detail": detail}


def _positioning(home: list[str], main: Offer, flights: list[Offer], cfg: dict, pax: int) -> dict | None:
    """Melhor jeito de chegar a main.origin: por terra (estimativa) ou voo com preço de fonte."""
    options = []
    rt = main.trip_type == "round"
    km = min((k for h in home if (k := ground_km(h, main.origin)) is not None), default=None)
    if km is not None:
        total = km * cfg["ground_km_brl"] * pax * (2 if rt else 1)
        options.append((total, [_line(f"Deslocamento por terra até {main.origin}", total, "estimate",
                                      f"cerca de {km:.0f} km" + (" por sentido, ida e volta" if rt else ""))],
                        [], int(km / 75 * 60)))
    long_haul = (geo.distance_km(main.origin, main.destination) or 0) > 4000
    for f in flights:
        if f.destination != main.origin or f.origin not in home or not f.price_brl or f.trip_type != main.trip_type:
            continue
        lead = (main.depart_date - f.depart_date).days
        if lead not in (0, 1):
            continue
        if rt:
            tail = (f.return_date - main.return_date).days
            # Voo longo de volta costuma chegar no dia seguinte: voltar para casa no mesmo dia não fecha.
            if tail not in ((1,) if long_haul else (0, 1)):
                continue
        gap = _gap_minutes(f, main)
        if gap is not None and gap < cfg["min_connection_min"]:
            continue
        if gap is None and lead == 0:
            continue  # mesmo dia sem horário conhecido: não dá para garantir a conexão
        lines = [_line(f"Voo {f.origin}–{main.origin}" + (" ida e volta" if rt else ""), f.price_brl * pax, "fare",
                       f"{present.SOURCES.get(f.source, f.source)}, {f.depart_date:%d/%m}")]
        risks, total = [], f.price_brl * pax
        if lead == 1 or (gap or 0) > 600:
            rooms = (pax + 1) // 2
            h = cfg["hotel_night_brl"] * rooms
            lines.append(_line("Pernoite antes do voo principal", h, "estimate", f"{rooms} quarto(s)"))
            total += h
        if gap is not None:
            risks.append(f"Conexão de {gap // 60}h{gap % 60:02d} entre bilhetes separados.")
        options.append((total, lines, risks, (gap or 0) + (f.duration_min or 0)))
    if not options:
        return None
    total, lines, risks, extra = min(options, key=lambda x: x[0])
    return {"total": total, "lines": lines, "risks": risks, "extra_min": extra}


def _strategy(home: list[str], dest: list[str], main: Offer, flights: list[Offer], cfg: dict, pax: int) -> dict:
    lines = [_line(f"Passagem {main.origin}–{main.destination}", main.price_brl * pax, "fare",
                   f"{present.SOURCES.get(main.source, main.source)}, {main.depart_date:%d/%m}")]
    risks, extra, missing = [], 0, []
    alt_origin, alt_dest = main.origin not in home, main.destination not in dest
    if alt_origin:
        p = _positioning(home, main, flights, cfg, pax)
        if p:
            lines += p["lines"]
            risks += ["Bilhetes separados: se o primeiro atrasar, a companhia do segundo não é obrigada a "
                      "reacomodar vocês."] + p["risks"]
            extra += p["extra_min"]
            if cfg["include_bag"] and any(x["kind"] == "fare" for x in p["lines"]):
                ways = 2 if main.trip_type == "round" else 1
                lines.append(_line("Bagagem no bilhete separado", cfg["bag_brl"] * pax * ways, "estimate",
                                   "1 mala por pessoa em cada sentido"))
        else:
            missing.append(f"deslocamento até {main.origin}")
    if alt_dest:
        km = min((k for d in dest if (k := ground_km(main.destination, d)) is not None), default=None)
        if km is None:
            missing.append(f"trecho entre {main.destination} e {dest[0]}")
        else:
            ways = 2 if main.trip_type == "round" else 1
            lines.append(_line(f"Deslocamento por terra {main.destination}–{dest[0]}",
                               km * cfg["ground_km_brl"] * pax * ways, "estimate",
                               f"cerca de {km:.0f} km por sentido"))
            extra += int(km / 80 * 60)
    return {"offer": present.offer(main, pax), "lines": lines, "risks": risks, "extra_minutes": extra,
            "missing": missing, "complete": not missing,
            "total_brl": round(sum(x["amount_brl"] for x in lines), 2) if not missing else None,
            "estimated_brl": round(sum(x["amount_brl"] for x in lines if x["kind"] == "estimate"), 2)}


def explore(db: Session, q: Query) -> dict:
    home, dest = list(q.origins), list(q.destinations)
    cfg = settings_store.assumptions(db)
    metros = {geo.metro(h) for h in home}
    alt_origins = [a for a in geo.PRIORITY + geo.BR_HUBS if geo.metro(a) not in metros and a not in dest]
    alt_dests = list(dict.fromkeys(a for d in dest for a in geo.destination_alternatives(d) if a not in dest))[:4]
    wide = Query(tuple(home + alt_origins), tuple(dest + alt_dests), q.date_from, q.date_to, q.return_from,
                 q.return_to, q.trip_type, q.cabin, q.passengers, q.max_stops, q.min_nights, q.max_nights)
    coverage = run_sources(db, wide, "cash", only=["travelpayouts"])
    pos_q = Query(tuple(home), tuple(alt_origins), q.date_from - timedelta(days=1), q.date_to, None, None,
                  q.trip_type, "economy", q.passengers)
    run_sources(db, pos_q, "cash", only=["travelpayouts"])

    mains = [o for o in store.current(db, kind="cash", origins=wide.origins, destinations=wide.destinations,
                                      trip_type=q.trip_type, cabin=q.cabin) if o.price_brl and _in_window(o, wide)]
    flights = store.current(db, kind="cash", origins=home, destinations=alt_origins, trip_type=q.trip_type,
                            cabin="economy")
    direct = [o for o in mains if o.origin in home and o.destination in dest]
    baseline = None
    if direct:
        baseline = _strategy(home, dest, min(direct, key=lambda o: o.price_brl), flights, cfg, q.passengers)

    direct_ids = {o.id for o in direct}
    routes: dict[tuple, list[Offer]] = {}
    for o in mains:
        if o.id in direct_ids:
            continue
        routes.setdefault((o.origin, o.destination), []).append(o)
    found = []
    for offers in routes.values():
        options = [_strategy(home, dest, o, flights, cfg, q.passengers)
                   for o in sorted(offers, key=lambda x: x.price_brl)[:CANDIDATES_PER_ROUTE]]
        done = [s for s in options if s["complete"]]
        found.append(min(done, key=lambda s: s["total_brl"]) if done else options[0])
    for s in found:
        if baseline and s["complete"]:
            s["savings_brl"] = round(baseline["total_brl"] - s["total_brl"], 2)
            s["savings_pct"] = round(100 * s["savings_brl"] / baseline["total_brl"], 1)
    found.sort(key=lambda s: (not s["complete"], s["total_brl"] or s["offer"]["total_brl"]))
    return {"baseline": baseline, "strategies": found[:15], "assumptions": cfg, "coverage": coverage,
            "warning": coverage_warning(coverage)}
