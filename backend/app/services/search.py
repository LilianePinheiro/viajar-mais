"""Orquestra as fontes, grava o que chegou e devolve resultados com a cobertura real de cada uma."""
import hashlib
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import date

from sqlalchemy.orm import Session

from ..connectors import registry
from ..connectors.base import Connector, ConnectorError, Query, RawOffer, Result
from ..data import geo
from ..models import Offer, now
from . import cache, present, settings_store, store
from .baseline import Baselines
from .meter import Meter
from .miles import Valuer, pair_awards
from .scoring import Facts, score

log = logging.getLogger("viajar.search")
CACHE_TTL = 1800


def _cache_key(c: Connector, q: Query, method: str) -> str:
    return f"q:{c.name}:{method}:" + hashlib.sha256(repr(sorted(asdict(q).items())).encode()).hexdigest()[:32]


def run_sources(db: Session, q: Query, mode: str = "both", method: str = "search", only: list[str] | None = None,
                force: bool = False) -> list[dict]:
    """Consulta as fontes em paralelo e grava as ofertas. Uma fonte com erro nunca derruba as outras."""
    coverage, jobs = [], []
    for c in registry.build(meter=Meter()):
        if (only and c.name not in only) or mode not in ("both", c.kind):
            continue
        item = {"source": c.name, "label": c.label, "kind": c.kind, "status": "ok", "count": 0, "notes": [],
                "checked_at": now().isoformat()}
        coverage.append(item)
        if not c.configured():
            item |= {"status": "not_configured", "notes": ["Falta configurar a chave desta fonte."]}
            continue
        q2 = q
        if c.kind == "award" and not q.destinations:
            q2 = replace(q, destinations=tuple(d for d in geo.AWARD_EXPLORE_DESTINATIONS if d not in q.origins))
            item["notes"].append("Exploração em milhas limitada a uma lista de destinos populares.")
        key = _cache_key(c, q2, method)
        hit = None if force else cache.get(key)
        if hit:
            item |= {"status": "reused", "count": hit["count"], "checked_at": hit["at"],
                     "notes": item["notes"] + hit["notes"]}
            continue
        fn = getattr(c, method, c.search)
        jobs.append((item, key, fn, q2))

    def call(job) -> Result | ConnectorError:
        try:
            return job[2](job[3])
        except ConnectorError as e:
            return e
        except Exception:
            log.exception("falha inesperada na fonte %s", job[0]["source"])
            return ConnectorError("Falha inesperada ao interpretar a resposta desta fonte.")

    if jobs:
        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            results = list(pool.map(call, jobs))
        for (item, key, _, _), r in zip(jobs, results, strict=True):
            if isinstance(r, ConnectorError):
                item |= {"status": "error", "notes": item["notes"] + [str(r)]}
                continue
            n, notes = store.save(db, r.offers)
            item["count"] = n
            if r.skipped:
                item |= {"status": "skipped", "notes": item["notes"] + r.notes}
                continue
            fetched_notes = r.notes + notes
            cache.put(key, {"count": n, "at": item["checked_at"], "notes": fetched_notes}, CACHE_TTL)
            item["notes"] += fetched_notes
    return coverage


def coverage_warning(coverage: list[dict]) -> str:
    ok = [c["label"] for c in coverage if c["status"] in ("ok", "reused")]
    if not ok:
        return "Nenhuma fonte respondeu a esta busca. O resultado não diz nada sobre o preço real dos voos."
    return (f"Resultado de: {', '.join(ok)}. A cobertura é parcial: companhias fora dessas fontes "
            "podem ter preços melhores.")


def _in_window(o: Offer, q: Query) -> bool:
    if not q.date_from <= o.depart_date <= q.date_to:
        return False
    if o.return_date:
        n = (o.return_date - o.depart_date).days
        if n < (q.min_nights or 0) or (q.max_nights is not None and n > q.max_nights):
            return False
        if (q.return_from and o.return_date < q.return_from) or (q.return_to and o.return_date > q.return_to):
            return False
    return not (q.max_stops is not None and o.stops is not None and o.stops > q.max_stops)


def collect(db: Session, q: Query, mode: str) -> tuple[list[Offer], list[Offer]]:
    """(dinheiro, milhas) vigentes para a consulta. Em ida e volta, as emissões já vêm pareadas."""
    common = dict(cabin=q.cabin, date_from=q.date_from)
    cash = store.current(db, kind="cash", origins=q.origins, destinations=q.destinations or None,
                         trip_type=q.trip_type, **common)
    awards: list[Offer] = []
    if mode != "cash":
        if q.trip_type == "oneway":
            awards = store.current(db, kind="award", origins=q.origins, destinations=q.destinations or None, **common)
        elif q.destinations:
            both = list(q.origins + q.destinations)
            legs = store.current(db, kind="award", origins=both, destinations=both, **common)
            awards = pair_awards([o for o in legs if o.origin not in q.origins or _leg_ok(o, q)], q)
    awards = [a for a in awards if a.seats is None or a.seats >= q.passengers]
    return [o for o in cash if _in_window(o, q)], [o for o in awards if _in_window(o, q)]


def _leg_ok(o: Offer, q: Query) -> bool:
    return q.date_from <= o.depart_date <= q.date_to


def positioning_costs(db: Session, origins: set[str]) -> dict[str, float]:
    """Voo de ida e volta mais barato já visto entre Rio/SP e cada origem alternativa."""
    out = {o: 0.0 for o in origins if o in geo.PRIORITY}
    rest = [o for o in origins if o not in geo.PRIORITY]
    if rest:
        for o in store.current(db, kind="cash", origins=geo.PRIORITY, destinations=rest, trip_type="round",
                               cabin="economy"):
            if o.price_brl:
                out[o.destination] = min(o.price_brl, out.get(o.destination, 1e12))
    return out


def evaluate(db: Session, cash: list[Offer], awards: list[Offer], passengers: int = 1,
             all_cash: list[Offer] | None = None, weights: dict | None = None) -> list[dict]:
    """Calcula referência, valor das milhas e nota de cada oferta."""
    w = weights or settings_store.weights(db)
    bonus = settings_store.assumptions(db)["priority_bonus"]
    valuer = Valuer(db, all_cash if all_cash is not None else cash)
    offers = [o for o in cash if o.price_brl] + awards
    base = Baselines(db, offers)
    pos = positioning_costs(db, {o.origin for o in offers})
    similar: dict[tuple, dict] = {}
    for o in offers:
        k = (o.kind, o.origin, o.destination, o.trip_type, o.cabin, o.program)
        v = o.price_brl if o.kind == "cash" else o.miles
        d = similar.setdefault(k, {})
        d[o.depart_date] = min(v, d.get(o.depart_date, v))
    rows = []
    for o in offers:
        k = (o.kind, o.origin, o.destination, o.trip_type, o.cabin, o.program)
        v = o.price_brl if o.kind == "cash" else o.miles
        ref = base.get(o)
        ref_pct = round(100 * (ref.value - v) / ref.value, 1) if ref and ref.value else None
        val = valuer.value(o) if o.kind == "award" else None
        rows.append((o, ref, ref_pct, val, Facts(
            offer=o, cost_brl=val.effective_brl if val else o.price_brl,
            savings_pct=val.savings_pct if val else ref_pct,
            value_per_k=val.value_per_k if val else None, opportunity_per_k=val.opportunity_per_k if val else None,
            cash_brl=val.cash_brl if val else o.price_brl,
            similar_dates=sum(1 for d, x in similar[k].items() if d != o.depart_date and x <= v * 1.15),
            positioning_brl=pos.get(o.origin))))
    costs = [f.cost_brl for *_, f in rows if f.cost_brl]
    lo, hi = (min(costs), max(costs)) if costs else (None, None)
    out = []
    for o, ref, ref_pct, val, f in rows:
        d = present.offer(o, passengers)
        d["reference"] = {"value": ref.value, "basis": ref.basis, "text": ref.text,
                          "samples": ref.samples} if ref else None
        d["reference_pct"] = ref_pct
        d["valuation"] = val.dict() if val else None
        d["cost_brl"] = f.cost_brl
        d["savings_pct"] = f.savings_pct
        d["positioning_brl"] = f.positioning_brl
        d["score"] = score(f, w, lo, hi, bonus)
        out.append(d)
    return out


def rankings(items: list[dict], limit: int = 30) -> dict[str, list[dict]]:
    inf = float("inf")
    cash = sorted((i for i in items if i["kind"] == "cash"), key=lambda i: i["price_brl"])
    miles = sorted((i for i in items if i["kind"] == "award"), key=lambda i: (
        i["valuation"]["savings_pct"] is None, -(i["valuation"]["savings_pct"] or 0),
        i["cost_brl"] or inf, i["miles"]))
    overall = sorted(items, key=lambda i: (-i["score"]["total"], i["cost_brl"] or inf))
    return {"cash": cash[:limit], "miles": miles[:limit], "overall": overall[:limit]}


def search(db: Session, q: Query, mode: str = "both", force: bool = False) -> dict:
    coverage = run_sources(db, q, mode, force=force)
    cash, awards = collect(db, q, mode)
    # Em busca só por milhas a tarifa em dinheiro entra apenas como referência de comparação.
    items = evaluate(db, [] if mode == "award" else cash, awards, q.passengers, all_cash=cash)
    if not q.destinations:
        items = best_per_route(items)
    return {"rankings": rankings(items), "total": len(items), "coverage": coverage,
            "warning": coverage_warning(coverage)}


def best_per_route(items: list[dict]) -> list[dict]:
    """Um cartão por origem, destino, tipo de viagem e forma de pagamento: o de maior nota."""
    best: dict[tuple, dict] = {}
    for i in items:
        k = (geo.metro(i["origin"]["code"]), geo.metro(i["destination"]["code"]), i["trip_type"], i["cabin"],
             i["kind"], i["program"])
        if k not in best or i["score"]["total"] > best[k]["score"]["total"]:
            best[k] = i
    return list(best.values())


def opportunities(db: Session, *, origins: list[str] | None = None, destinations: list[str] | None = None,
                  scope: str = "any", kind: str = "any", trip_type: str = "any", cabin: str = "any",
                  passengers: int = 1, date_to: date | None = None, weights: dict | None = None) -> list[dict]:
    """Oportunidades já coletadas pelo monitoramento. Não gasta chamadas de API."""
    f = dict(origins=origins, destinations=destinations, trip_type=trip_type, cabin=cabin, date_to=date_to)
    all_cash = store.current(db, kind="cash", **f)
    awards = [] if kind == "cash" else store.current(db, kind="award", **f)
    cash = [] if kind == "award" else all_cash

    def ok(o: Offer) -> bool:
        if o.origin not in geo.airports() or o.destination not in geo.airports():
            return False
        if geo.country(o.origin) != "BR" and not origins:
            return False  # trechos de volta das buscas em milhas não são oportunidades de saída
        nat = geo.is_national(o.origin, o.destination)
        return scope == "any" or (scope == "national") == nat

    awards = [a for a in awards if ok(a) and (a.seats is None or a.seats >= passengers)]
    return best_per_route(evaluate(db, [o for o in cash if ok(o)], awards, passengers, all_cash=all_cash,
                                   weights=weights))


def confirm(db: Session, o: Offer, passengers: int = 1) -> dict:
    """Reconsulta uma tarifa em dinheiro ao vivo, na mesma rota e nas mesmas datas."""
    from ..connectors.duffel import Duffel
    c = Duffel(meter=Meter())
    if not c.configured():
        return {"status": "not_configured",
                "message": "A confirmação ao vivo exige a chave da Duffel. Enquanto isso, confira pelo link da oferta."}
    legs = [(o.origin, o.destination, o.depart_date)]
    if o.return_date:
        legs.append((o.destination, o.origin, o.return_date))
    try:
        offers, notes = c.price_legs(legs, o.cabin, passengers)
    except ConnectorError as e:
        return {"status": "error", "message": str(e)}
    _, more = store.save(db, offers)
    live = [x for x in collect_live(db, o) if x.price_brl]
    if not live:
        return {"status": "not_found", "message": " ".join(notes + more) or
                "A Duffel não encontrou voos nessa rota e data. Isso não prova que a tarifa acabou: "
                "a companhia pode não estar na Duffel."}
    best = min(live, key=lambda x: x.price_brl)
    ok = o.price_brl is not None and best.price_brl <= o.price_brl * 1.1
    return {"status": "confirmed" if ok else "higher", "live_brl": best.price_brl,
            "offer": present.offer(best, passengers),
            "message": "Preço confirmado ao vivo." if ok else
            "Ao vivo, o menor preço encontrado é maior que o do cache. Confira também no link original."}


def collect_live(db: Session, o: Offer) -> list[Offer]:
    rows = store.current(db, kind="cash", origins=[o.origin], destinations=[o.destination], trip_type=o.trip_type,
                         cabin=o.cabin, date_from=o.depart_date, date_to=o.depart_date, max_age_hours=1)
    return [r for r in rows if r.data_status == "live" and r.return_date == o.return_date]


def multi_city(db: Session, legs: list[tuple[str, str, date]], cabin: str, passengers: int) -> dict:
    """Vários destinos: soma do melhor trecho avulso de cada perna e, com Duffel, o bilhete único."""
    parts, coverage = [], []
    for o, d, when in legs:
        q = Query(tuple(geo.expand([o])), tuple(geo.expand([d])), when, when, trip_type="oneway", cabin=cabin,
                  passengers=passengers)
        coverage = run_sources(db, q, "cash", only=["travelpayouts"])
        cash, _ = collect(db, q, "cash")
        best = min((c for c in cash if c.price_brl), key=lambda x: x.price_brl, default=None)
        parts.append(present.offer(best, passengers) if best else None)
    full = all(parts)
    single, notes = None, []
    from ..connectors.duffel import Duffel
    c = Duffel(meter=Meter())
    if c.configured():
        try:
            exact = [(geo.expand([o])[0], geo.expand([d])[0], w) for o, d, w in legs]
            raws, notes = c.price_legs(exact, cabin, passengers)
            single = _single_ticket(db, raws, passengers)
        except ConnectorError as e:
            notes = [str(e)]
    else:
        notes = ["Bilhete único com vários trechos exige a chave da Duffel."]
    return {"legs": parts, "separate_total_brl": round(sum(p["total_brl"] for p in parts), 2) if full else None,
            "single": single, "notes": notes, "coverage": coverage}


def _single_ticket(db: Session, raws: list[RawOffer], passengers: int) -> dict | None:
    fx = store.rates(db)
    priced = [(r.price * fx[r.currency], r) for r in raws if r.currency in fx]
    if not priced:
        return None
    brl, r = min(priced, key=lambda x: x[0])
    return {"total_brl": round(brl * passengers, 2), "airlines": r.airlines, "stops": r.stops,
            "expires_at": r.expires_at.isoformat() if r.expires_at else None}
