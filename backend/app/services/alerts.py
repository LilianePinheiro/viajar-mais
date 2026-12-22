"""Avalia as regras de alerta sobre os dados já coletados."""
import logging
from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..data import geo
from ..data.programs import PROGRAMS, program_name
from ..models import AlertRule, DailyPrice, Notification, Offer, Promo, TransferBonus, now
from . import notify, search, store

log = logging.getLogger("viajar.alerts")
MAX_PER_RULE = 8
MAX_CONFIRMATIONS = 3
VERDICT = {"miles": "vale emitir com milhas", "cash": "vale pagar em dinheiro", "even": "tanto faz",
           "insufficient": "faltam dados para comparar"}


def brl(v: float | None) -> str:
    if v is None:
        return "não informado"
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def num(v: int) -> str:
    return f"{v:,}".replace(",", ".")


def _date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


def describe(i: dict, live: dict | None = None) -> tuple[str, str]:
    o, d, v = i["origin"], i["destination"], i["valuation"]
    amount = brl(i["price_brl"]) if i["kind"] == "cash" else f"{num(i['miles'])} milhas {i['program_name']}"
    title = f"{o['city']} ({o['code']}) para {d['city']} ({d['code']}): {amount}"
    dates = _date(i["depart_date"]) + (f" a {_date(i['return_date'])}" if i["return_date"] else " (só ida)")
    lines = [f"Datas: {dates}",
             "Companhia: " + (", ".join(a["name"] for a in i["airlines"]) or "não informada")]
    if i["kind"] == "cash":
        lines.append(f"Preço por pessoa: {brl(i['price_brl'])}")
        if i["reference"] and i["reference_pct"] is not None:
            lines.append(f"Economia: {i['reference_pct']:.0f}% abaixo da {i['reference']['text']}")
    else:
        lines += [f"Milhas por pessoa: {num(i['miles'])}", f"Taxas: {brl(i['taxes_brl'])}"]
        if v["savings_pct"] is not None:
            lines.append(f"Economia: {v['savings_pct']:.0f}% contra {brl(v['cash_brl'])} em dinheiro; "
                         f"{VERDICT[v['verdict']]}")
        else:
            lines.append("Economia: não calculada, falta " + ", ".join(v["missing"]))
        if i["seats"]:
            lines.append(f"Assentos: {i['seats']}")
        lines.append("Confira o assento no site do programa antes de transferir pontos.")
    if live and live["status"] == "confirmed":
        lines.append(f"Situação: CONFIRMADA ao vivo por {brl(live['live_brl'])}")
    elif live and live["status"] == "higher":
        lines.append(f"Situação: NÃO confirmada; ao vivo o menor preço foi {brl(live['live_brl'])}")
    elif i["confirmed"]:
        lines.append("Situação: preço ao vivo no momento da consulta")
    else:
        lines.append(f"Situação: dado em cache ({i['source_label']}), confirme antes de comprar")
    return title[:200], "\n".join(lines)


def _publish(db: Session, rule: AlertRule, key: str, title: str, body: str, link: str | None,
             metric: float | None = None, payload: dict | None = None) -> bool:
    n = Notification(rule_id=rule.id, dedupe_key=key[:160], title=title, body=body, link=link, metric=metric,
                     payload=payload or {})
    db.add(n)
    db.flush()
    notify.enqueue(db, n, rule.channels, rule.frequency)
    return True


def _recent(db: Session, rule: AlertRule, key: str, metric: float | None) -> bool:
    """Já avisado no período? Só repete se o preço caiu mais 10%."""
    last = db.scalar(select(Notification).where(
        Notification.rule_id == rule.id, Notification.dedupe_key == key[:160],
        Notification.created_at >= now() - timedelta(hours=rule.cooldown_hours))
        .order_by(Notification.created_at.desc()).limit(1))
    if not last:
        return False
    return not (metric and last.metric and metric <= last.metric * 0.9)


def matches(rule: AlertRule, i: dict) -> bool:
    if rule.max_price_brl is not None and (i["kind"] != "cash" or i["price_brl"] > rule.max_price_brl):
        return False
    if rule.max_miles is not None and (i["kind"] != "award" or i["miles"] > rule.max_miles):
        return False
    if rule.programs and i["kind"] == "award" and i["program"] not in rule.programs:
        return False
    if rule.min_savings_pct is not None:
        # Sem referência confiável não há "economia expressiva": melhor calar do que alarmar.
        if i["savings_pct"] is None or i["savings_pct"] < rule.min_savings_pct:
            return False
    return True


def _offers(db: Session, rule: AlertRule, kind: str) -> list[dict]:
    items = search.opportunities(
        db, origins=geo.expand(rule.origins) or None, destinations=geo.expand(rule.destinations) or None,
        scope=rule.scope, kind=kind, trip_type=rule.trip_type, cabin=rule.cabin)
    items = [i for i in items if matches(rule, i)]
    return sorted(items, key=lambda i: -i["score"]["total"])


def _rule_offers(db: Session, rule: AlertRule, kind: str, budget: list[int]) -> int:
    sent = 0
    for i in _offers(db, rule, kind):
        if sent >= MAX_PER_RULE:
            break
        key = f"{kind}:{geo.metro(i['origin']['code'])}-{geo.metro(i['destination']['code'])}:{i['trip_type']}:" \
              f"{i['cabin']}:{i['program'] or ''}"
        metric = i["price_brl"] if kind == "cash" else i["miles"]
        if _recent(db, rule, key, metric):
            continue
        live = None
        if kind == "cash" and not i["confirmed"] and budget[0] > 0:
            live = search.confirm(db, db.get(Offer, i["id"]))
            budget[0] -= 1
            metric = min(metric, live.get("live_brl") or metric)  # se o vivo saiu mais barato, já foi avisado aqui
        title, body = describe(i, live)
        _publish(db, rule, key, title, body, i["verify_link"], metric,
                 {"offer_id": i["id"], "score": i["score"]["total"]})
        sent += 1
    return sent


def _rule_price_drop(db: Session, rule: AlertRule) -> int:
    today = store.local_today()
    q = select(DailyPrice).where(DailyPrice.kind == "cash", DailyPrice.day >= today - timedelta(days=8))
    origins, dests = geo.expand(rule.origins), geo.expand(rule.destinations)
    if origins:
        q = q.where(DailyPrice.origin.in_(origins))
    if dests:
        q = q.where(DailyPrice.destination.in_(dests))
    series: dict[tuple, dict] = {}
    for r in db.scalars(q):
        series.setdefault((r.origin, r.destination, r.trip_type, r.cabin), {})[r.day] = r
    drops = []
    for k, days in series.items():
        cur = days.get(today)
        prev = [r for d, r in days.items() if d < today]
        if not cur or not prev or (rule.trip_type not in ("any", k[2])) or (rule.cabin not in ("any", k[3])):
            continue
        if rule.scope != "any" and (rule.scope == "national") != geo.is_national(k[0], k[1]):
            continue
        before = max(prev, key=lambda r: r.day)
        pct = 100 * (before.min_price_brl - cur.min_price_brl) / before.min_price_brl
        if pct >= (rule.min_savings_pct or 10) and (not rule.max_price_brl or cur.min_price_brl <= rule.max_price_brl):
            drops.append((pct, k, before, cur))
    sent = 0
    for pct, k, before, cur in sorted(drops, key=lambda x: -x[0]):
        key = f"drop:{':'.join(k)}"
        if sent >= MAX_PER_RULE or _recent(db, rule, key, cur.min_price_brl):
            continue
        rows = [o for o in store.current(db, kind="cash", origins=[k[0]], destinations=[k[1]], trip_type=k[2],
                                         cabin=k[3]) if o.price_brl]
        if not rows:
            continue
        item = search.evaluate(db, rows[:1], [], all_cash=rows)[0]
        title, body = describe(item)
        body = f"Queda de {pct:.0f}%: de {brl(before.min_price_brl)} em {before.day:%d/%m} para " \
               f"{brl(cur.min_price_brl)} hoje\n{body}"
        _publish(db, rule, key, title, body, item["link"] or item["verify_link"], cur.min_price_brl,
                 {"offer_id": item["id"]})
        sent += 1
    return sent


def _rule_bonus(db: Session, rule: AlertRule) -> int:
    today, sent, floor = store.local_today(), 0, rule.min_savings_pct or 0
    q = select(TransferBonus).where(or_(TransferBonus.valid_until.is_(None), TransferBonus.valid_until >= today),
                                    TransferBonus.bonus_pct >= floor)
    for b in db.scalars(q):
        key = f"bonus:{b.id}"
        if (rule.programs and b.to_program not in rule.programs) or _recent(db, rule, key, None):
            continue
        until = f"Válido até {b.valid_until:%d/%m/%Y}" if b.valid_until else "Sem data de término cadastrada"
        _publish(db, rule, key, f"Transferência com {b.bonus_pct:.0f}% de bônus: {program_name(b.from_program)} "
                 f"para {program_name(b.to_program)}",
                 f"{until}\nSó transfira se já encontrou o assento que quer emitir: a transferência não tem volta.",
                 b.source_url or PROGRAMS.get(b.to_program, {}).get("url"))
        sent += 1
    return sent + _rule_promos(db, rule, "transfer_bonus")


def _rule_promos(db: Session, rule: AlertRule, category: str) -> int:
    sent = 0
    since = max(rule.created_at, now() - timedelta(days=3))
    q = select(Promo).where(Promo.category == category, Promo.fetched_at >= since).order_by(Promo.fetched_at.desc())
    for p in db.scalars(q.limit(50)):
        key = f"promo:{p.id}"
        if sent >= MAX_PER_RULE:
            break
        if rule.programs and not set(rule.programs) & set(p.programs):
            continue
        if category == "transfer_bonus" and rule.min_savings_pct and (p.bonus_pct or 0) < rule.min_savings_pct:
            continue
        if db.scalar(select(Notification.id).where(Notification.rule_id == rule.id, Notification.dedupe_key == key)):
            continue
        _publish(db, rule, key, p.title[:200], f"Publicado por {p.feed}. Classificado por palavras-chave: confira as "
                 "regras no link antes de agir.", p.url)
        sent += 1
    return sent


def evaluate(db: Session) -> dict[str, int]:
    out, budget = {}, [MAX_CONFIRMATIONS]
    from ..connectors.duffel import Duffel
    if not Duffel().configured():
        budget[0] = 0
    for rule in db.scalars(select(AlertRule).where(AlertRule.active).order_by(AlertRule.id)).all():
        try:
            if rule.type == "fare":
                n = _rule_offers(db, rule, "cash", budget)
            elif rule.type == "award":
                n = _rule_offers(db, rule, "award", budget)
            elif rule.type == "price_drop":
                n = _rule_price_drop(db, rule)
            elif rule.type == "transfer_bonus":
                n = _rule_bonus(db, rule)
            else:
                n = _rule_promos(db, rule, "miles_promo")
            rule.last_checked_at = now()
            db.commit()
            out[rule.name] = n
        except Exception:
            db.rollback()
            log.exception("regra %s falhou", rule.id)
            out[rule.name] = -1
    return out
