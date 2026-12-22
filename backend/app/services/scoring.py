"""Nota de 0 a 100. Cada critério vira uma subnota ponderada.

Critério secundário sem dado (duração, conexões...) sai da conta e o peso é redistribuído. Já os essenciais
(preço, economia, valor do milheiro) contam contra quando faltam: sem isso, uma emissão da qual não se sabe
a taxa nem o preço equivalente ficaria em primeiro lugar justamente por falta de informação.
"""
import math
from dataclasses import dataclass

from ..data import geo
from ..models import Offer, now

LABELS = {"price": "Preço total", "savings": "Economia", "cpm": "Valor por milheiro", "taxes": "Taxas",
          "duration": "Duração do voo", "stops": "Conexões", "flexibility": "Flexibilidade de datas",
          "positioning": "Deslocamento até a origem", "reliability": "Confiabilidade do dado"}


@dataclass
class Facts:
    offer: Offer
    cost_brl: float | None = None          # dinheiro, ou custo efetivo em milhas
    savings_pct: float | None = None
    value_per_k: float | None = None
    opportunity_per_k: float | None = None
    cash_brl: float | None = None
    similar_dates: int = 0                 # outras datas com preço até 15% acima
    positioning_brl: float | None = None   # custo até a origem; 0 para Rio e São Paulo


ESSENTIAL_MISSING = {"price": 0.0, "savings": 15.0, "cpm": 0.0}


def clip(x: float) -> float:
    return max(0.0, min(100.0, x))


def age_hours(o: Offer) -> float:
    return max(0.0, (now() - (o.observed_at or o.fetched_at)).total_seconds() / 3600)


def components(f: Facts, lo: float | None, hi: float | None) -> dict[str, float | None]:
    o, c = f.offer, dict.fromkeys(LABELS)
    if f.cost_brl and lo and hi:
        c["price"] = 100.0 if hi <= lo else clip(100 * (1 - math.log(f.cost_brl / lo) / math.log(hi / lo)))
    if f.savings_pct is not None:
        c["savings"] = clip(f.savings_pct * 2)  # 50% de economia = nota máxima
    if o.kind == "award" and f.value_per_k is not None and f.opportunity_per_k:
        c["cpm"] = clip(50 * f.value_per_k / f.opportunity_per_k)  # empate = 50; dobro = 100
    if o.kind == "award" and o.taxes_brl is not None and f.cash_brl:
        c["taxes"] = clip(100 * (1 - o.taxes_brl / f.cash_brl))
    dist = geo.distance_km(o.origin, o.destination)
    if o.duration_min and dist:
        ideal = dist / 800 * 60 + 45
        c["duration"] = clip(100 * (1 - (o.duration_min / ideal - 1) / 2))  # 3x o tempo ideal = 0
    if o.stops is not None:
        c["stops"] = {0: 100.0, 1: 65.0, 2: 25.0}.get(o.stops, 0.0)
    c["flexibility"] = clip(f.similar_dates * 12.5)
    if f.positioning_brl is not None and f.cost_brl:
        c["positioning"] = clip(100 * (1 - f.positioning_brl / f.cost_brl))
    c["reliability"] = 100.0 if o.data_status == "live" else clip(85 - age_hours(o) / 2)
    return c


def score(f: Facts, weights: dict, lo: float | None, hi: float | None, priority_bonus: float = 0) -> dict:
    c = components(f, lo, hi)
    essential = {k: v for k, v in ESSENTIAL_MISSING.items() if k != "cpm" or f.offer.kind == "award"}
    values = {k: essential.get(k) if v is None else v for k, v in c.items()}
    used = {k: w for k, w in weights.items() if values.get(k) is not None and w > 0}
    total = sum(used.values())
    base = sum(values[k] * w for k, w in used.items()) / total if total else 0
    known = sum(w for k, w in weights.items() if c.get(k) is not None)
    bonus = priority_bonus if f.offer.origin in geo.PRIORITY else 0
    full = sum(w for w in weights.values() if w > 0)
    return {"total": round(clip(base + bonus), 1), "completeness": round(100 * known / full) if full else 0,
            "components": [{"key": k, "label": LABELS[k], "value": None if v is None else round(v),
                            "weight": weights.get(k, 0)} for k, v in c.items()]}
