"""Modo diário, sem servidor: coleta uma vez, compara e manda um resumo no Telegram.

Feito para rodar em um agendador gratuito (.github/workflows/diario.yml). Uso: python -m app.daily
"""
import html
import json
import logging
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import httpx
from sqlalchemy import delete, select

from .config import get_settings
from .connectors.base import ConnectorError, Query
from .connectors.fx import Ptax, refresh_rates
from .data import geo
from .data.geo import BR_HUBS
from .db import session_scope
from .logging_setup import setup
from .models import AppSetting, DailyPrice, Notification, Watch, now
from .services import monitor, notify, search, store
from .services.meter import Meter

log = logging.getLogger("viajar.daily")

PER_SECTION = 3
DATES_PER_ROUTE = 12    # na página, no máximo uma por mês e as demais mais baratas
WINDOW_DAYS = 330      # antecedência: até onde as companhias costumam vender
# Destinos mais procurados: além da varredura aberta, busca todas as datas conhecidas.
POPULAR = ["ORL", "MIA", "FLL", "NYC", "LAX", "LAS", "TPA", "BOS", "CUN", "PUJ", "LIS", "OPO", "MAD", "BCN", "PAR",
           "ROM", "MIL", "LON", "AMS", "BUE", "BRC", "MDZ", "IGR", "SCL", "MVD", "SAN", "BOG", "CTG", "LIM", "CUZ",
           "PTY", "TYO", "DXB", "SSA", "REC", "FOR", "MCZ", "NAT", "JPA", "BPS", "FLN", "NVT", "IGU", "POA", "BSB",
           "CNF"]
MIN_NIGHTS, MAX_NIGHTS = 3, 30
MIN_SAVINGS = 15.0     # % abaixo da referência da rota
REPEAT_DAYS = 7        # não repete a rota nesse prazo...
REPEAT_DROP = 0.95     # ...a menos que o preço caia pelo menos 5%
SECTIONS = [("Rio para o exterior", geo.RIO, "international"),
            ("São Paulo para o exterior", geo.SAO_PAULO, "international"),
            ("Rio pelo Brasil", geo.RIO, "national"), ("São Paulo pelo Brasil", geo.SAO_PAULO, "national")]


def chat_id(db) -> str | None:
    """Usa TELEGRAM_CHAT_ID ou descobre sozinho quem falou com o bot. O grupo da família tem preferência."""
    s = get_settings()
    if s.telegram_chat_id or not s.telegram_bot_token:
        return s.telegram_chat_id
    try:
        r = httpx.get(f"{s.telegram_base_url}/bot{s.telegram_bot_token.get_secret_value()}/getUpdates", timeout=20)
        updates = r.json().get("result") or [] if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        updates = None
    if updates is None:
        raise notify.DeliveryError("O Telegram recusou o token do bot. Confira TELEGRAM_BOT_TOKEN.")
    chats = {}
    for u in updates:
        c = (u.get("message") or u.get("my_chat_member") or {}).get("chat")
        if c:
            chats[str(c["id"])] = c.get("type") in ("group", "supergroup")
    saved = db.get(AppSetting, "telegram_chat")
    groups = [k for k, is_group in chats.items() if is_group]
    if len(groups) == 1:
        found = groups[0]
    elif saved:  # depois da primeira vez, ninguém de fora consegue desviar as mensagens
        return saved.value["id"]
    elif len(chats) == 1:
        found = next(iter(chats))
    else:
        raise notify.DeliveryError("Mande um 'oi' ao seu bot no Telegram e rode de novo." if not chats else
                                   "Mais de uma conversa falou com o bot. Defina TELEGRAM_CHAT_ID.")
    if saved and saved.value.get("group") and found != saved.value["id"]:
        return saved.value["id"]
    db.merge(AppSetting(key="telegram_chat", value={"id": found, "group": chats[found]}))
    db.commit()
    return found


def collect() -> list[str]:
    """Executa as rotinas ativas. Devolve as falhas; se nada foi coletado, levanta erro."""
    with session_scope() as db:
        try:
            refresh_rates(db, Ptax(meter=Meter()))
        except ConnectorError as e:
            log.warning("câmbio: %s", e)
        s = get_settings()
        for w in db.scalars(select(Watch)):
            w.window_days = WINDOW_DAYS
        watches = [w.id for w in db.scalars(select(Watch).where(Watch.active))
                   if w.mode != "award" or s.seats_aero_api_key]
    total, problems = 0, []
    for w in watches:
        with session_scope() as db:
            r = monitor.run_watch(db, w)
            total += r.get("count", 0)
            if not r.get("count"):
                problems.append(r.get("status") or r.get("skipped") or "sem resposta")
    if total:
        today = store.local_today()
        for o in ("RIO", "SAO"):
            with session_scope() as db:
                cov = search.run_sources(db, Query(tuple(geo.expand([o])), tuple(geo.expand(POPULAR)),
                                                   today + timedelta(days=1),
                                                   today + timedelta(days=WINDOW_DAYS), trip_type="round",
                                                   min_nights=MIN_NIGHTS, max_nights=MAX_NIGHTS),
                                         "cash", method="all_dates", only=["travelpayouts"], force=True)
                for c in cov:
                    log.info("busca detalhada %s: %s ofertas %s", o, c["count"], " ".join(c["notes"]))
                    if c["status"] == "error":
                        problems.append(c["notes"][-1])
    if not total:
        raise ConnectorError("Nenhuma tarifa coletada. " + (problems[0] if problems else "Nenhuma rotina ativa."))
    return problems


def _key(i: dict) -> str:
    return (f"digest:{geo.metro(i['origin']['code'])}-{geo.metro(i['destination']['code'])}:"
            f"{i['kind']}:{i['program'] or ''}")


def _nights(i: dict) -> int:
    return (date.fromisoformat(i["return_date"]) - date.fromisoformat(i["depart_date"])).days


def _fresh(db, i: dict) -> bool:
    metric = i["price_brl"] if i["kind"] == "cash" else i["miles"]
    old = db.scalars(select(Notification.metric).where(
        Notification.dedupe_key == _key(i), Notification.created_at >= now() - timedelta(days=REPEAT_DAYS))).all()
    return not old or metric <= min(old) * REPEAT_DROP


def pick(db) -> list[tuple[str, list[dict]]]:
    out = []
    for title, origins, scope in SECTIONS:
        items = search.opportunities(db, origins=origins, scope=scope, kind="cash", trip_type="round")
        good = [i for i in items if (i["savings_pct"] or 0) >= MIN_SAVINGS
                and MIN_NIGHTS <= _nights(i) <= MAX_NIGHTS and _fresh(db, i)]
        good.sort(key=lambda i: -i["score"]["total"])
        out.append((title, good[:PER_SECTION]))
    awards = [i for i in search.opportunities(db, origins=geo.RIO + geo.SAO_PAULO, kind="award")
              if (i["savings_pct"] or 0) >= MIN_SAVINGS and _fresh(db, i)]
    awards.sort(key=lambda i: -i["score"]["total"])
    out.append(("Com milhas", awards[:PER_SECTION]))
    return [(t, x) for t, x in out if x]


def day_label(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d/%m/%Y")


def money(v: float) -> str:
    return "R$ " + f"{v:,.0f}".replace(",", ".")


def line(i: dict) -> str:
    e = html.escape
    dates = day_label(i["depart_date"]) + (f" a {day_label(i['return_date'])}" if i["return_date"] else ", só ida")
    air = ", ".join(a["name"] for a in i["airlines"]) or "companhia não informada"
    stops = {None: "", 0: ", direto", 1: ", 1 conexão"}.get(i["stops"], f", {i['stops']} conexões")
    price = money(i["price_brl"]) if i["kind"] == "cash" else (
        f"{i['miles']:,} milhas".replace(",", ".") + f" {i['program_name']}"
        + (f" + {money(i['taxes_brl'])}" if i["taxes_brl"] is not None else ", taxa não informada"))
    versus = "do normal da rota" if i["kind"] == "cash" else "do preço em dinheiro"
    return (f"<b>{e(i['origin']['city'])} ({i['origin']['code']}) → {e(i['destination']['city'])}: {e(price)}</b>\n"
            f"{dates}\n{e(air)}{stops}. {i['savings_pct']:.0f}% abaixo {versus}\n"
            f"<a href=\"{e(i['verify_link'], quote=True)}\">Conferir preço</a>")


def compose(sections: list[tuple[str, list[dict]]]) -> list[str]:
    """Uma ou mais mensagens, sem cortar oferta no meio (limite do Telegram: 4.096 caracteres)."""
    foot = ("Preço por pessoa, visto por outros viajantes nos últimos dias. Pode ter mudado e a bagagem não é "
            "informada: confira antes de comprar.")
    if not sections:
        return ["<b>Viajar mais em Família</b>\nHoje não apareceu oferta nova que valha a pena. Amanhã busco de novo."]
    parts = ["<b>Viajar mais em Família: ofertas de hoje</b>"]
    for title, items in sections:
        first, *rest = [line(i) for i in items]
        parts += [f"<b>{html.escape(title.upper())}</b>\n{first}", *rest]
    messages = [""]
    for p in [*parts, foot]:
        if messages[-1] and len(messages[-1]) + len(p) + 2 > 4000:
            messages.append("")
        messages[-1] += ("\n\n" if messages[-1] else "") + p
    return messages


def _dates(items: list[dict]) -> list[dict]:
    """As datas de uma rota que vão para a página: a mais barata de cada mês e depois as próximas mais baratas."""
    items = sorted(items, key=lambda i: i["price_brl"])
    months = {}
    for i in items:
        months.setdefault(i["depart_date"][:7], i)
    first = list(months.values())
    return (first + [i for i in items if not any(i is x for x in first)])[:DATES_PER_ROUTE]


def write_page(db, folder: str) -> int:
    """Dados da página da família (pagina/index.html). Só preços públicos: nada sobre quem usa."""
    offers = []
    for group in (geo.RIO, geo.SAO_PAULO, geo.expand(BR_HUBS)):
        offers += store.current(db, kind="cash", origins=group, trip_type="round", limit=100_000)
    offers = [o for o in offers if o.origin in geo.airports() and o.destination in geo.airports()]
    routes = {}
    for i in search.evaluate(db, offers, []):
        if MIN_NIGHTS <= _nights(i) <= MAX_NIGHTS:
            routes.setdefault((i["origin"]["code"], i["destination"]["code"]), []).append(i)
    items = [i for r in routes.values() for i in _dates(r)]
    items.sort(key=lambda i: -i["score"]["total"])
    rows = [{"o": i["origin"]["code"], "oc": i["origin"]["city"], "d": i["destination"]["code"],
             "dc": i["destination"]["city"], "p": i["destination"]["country"], "nac": i["national"],
             "ida": i["depart_date"], "volta": i["return_date"], "noites": _nights(i), "preco": i["price_brl"],
             "cia": ", ".join(a["name"] for a in i["airlines"]), "con": i["stops"],
             "pct": None if i["savings_pct"] is None else round(i["savings_pct"]),
             "visto": i["observed_at"].date().isoformat() if i["observed_at"] else None} for i in items]
    log.info("página: %d datas, de %s a %s; Rio-Orlando: %d", len(rows), min((r["ida"] for r in rows), default="-"),
             max((r["ida"] for r in rows), default="-"),
             sum(r["o"] in geo.RIO and geo.metro(r["d"]) == "ORL" for r in rows))
    path = Path(folder)
    path.mkdir(parents=True, exist_ok=True)
    (path / "ofertas.json").write_text(
        json.dumps({"atualizado": now().isoformat(), "ofertas": rows}, ensure_ascii=False, separators=(",", ":")))
    return len(routes)


def main() -> int:
    setup()
    s = get_settings()
    if not s.travelpayouts_token:
        log.error("Falta TRAVELPAYOUTS_TOKEN.")
        return 1
    try:
        problems = collect()
    except ConnectorError as e:
        log.error("%s", e)
        if s.telegram_bot_token:
            with session_scope() as db:
                notify.send_telegram(f"Viajar mais em Família: a busca de hoje falhou. {e}", chat_id=chat_id(db))
        return 1
    with session_scope() as db:
        if os.environ.get("PAGE_DIR"):
            log.info("página: %d rotas", write_page(db, os.environ["PAGE_DIR"]))
        sections = pick(db)
        messages = compose(sections)
        if not s.telegram_bot_token:
            print("Telegram não configurado. A mensagem seria:\n\n" + "\n\n---\n\n".join(messages))
            return 0
        try:
            to = chat_id(db)
            for m in messages:
                notify.send_telegram(m, chat_id=to, rich=True)
        except notify.DeliveryError as e:
            log.error("%s", e)
            return 1
        for _, items in sections:
            for i in items:
                db.add(Notification(dedupe_key=_key(i), title=f"{i['origin']['city']} para {i['destination']['city']}",
                                    body="Enviada no resumo diário.", link=i["verify_link"],
                                    metric=i["price_brl"] if i["kind"] == "cash" else i["miles"], payload={}))
        monitor.purge(db, s.offer_retention_days)
        db.execute(delete(DailyPrice).where(DailyPrice.day < date.today() - timedelta(days=120)))
        log.info("resumo enviado: %d ofertas; rotinas com problema: %d", sum(len(x) for _, x in sections),
                 len(problems))
    return 0


if __name__ == "__main__":
    sys.exit(main())
