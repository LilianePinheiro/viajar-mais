from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .. import auth
from ..config import get_settings
from ..connectors import registry
from ..connectors.base import ConnectorError
from ..connectors.promos import feed_urls
from ..connectors.seats_aero import SeatsAero
from ..data import geo
from ..data.programs import PROGRAMS, program_name
from ..db import get_db
from ..models import (
    AlertRule,
    DailyPrice,
    Delivery,
    FxRate,
    MilePrice,
    Notification,
    Offer,
    Promo,
    SourceCall,
    TransferBonus,
    Watch,
    now,
)
from ..services import calendar, hacks, miles, notify, search, settings_store, store
from ..services.cache import hit_limit, ping
from ..services.meter import Meter, day_start
from . import schemas as sc

DB = Annotated[Session, Depends(get_db)]
public = APIRouter(prefix="/api")
router = APIRouter(prefix="/api", dependencies=[Depends(auth.require)])


def _row(o) -> dict:
    return {c.name: getattr(o, c.name) for c in o.__table__.columns}


# ---------- acesso ----------
@public.get("/health")
def health(db: DB):
    db.execute(select(1))
    return {"ok": True, "redis": ping()}


@public.get("/session")
def session(request: Request):
    return {"logged": auth.is_logged(request), "password_required": auth.enabled()}


@public.post("/login")
async def login(request: Request, response: Response):
    if not auth.enabled():
        return {"ok": True}
    if hit_limit("login:attempts", 15, 900):
        raise HTTPException(429, "Muitas tentativas. Aguarde 15 minutos.")
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(400, "Envie a senha em JSON.") from None
    if not isinstance(body, dict) or not auth.password_ok(str(body.get("password", ""))):
        raise HTTPException(401, "Senha incorreta.")
    response.set_cookie(auth.COOKIE, auth.make_token(), max_age=auth.MAX_AGE, httponly=True, samesite="lax",
                        secure=get_settings().public_url.startswith("https://"), path="/")
    return {"ok": True}


@public.post("/logout")
def logout(response: Response):
    response.delete_cookie(auth.COOKIE, path="/")
    return {"ok": True}


# ---------- painel ----------
@router.get("/dashboard")
def dashboard(db: DB, passengers: int = Query(1, ge=1, le=9)):
    items = search.opportunities(db, passengers=passengers)
    items.sort(key=lambda i: -i["score"]["total"])
    cash = [i for i in items if i["kind"] == "cash"]
    rio, sao = set(geo.RIO), set(geo.SAO_PAULO)
    last = db.scalar(select(func.max(Offer.fetched_at)))
    return {
        "best": items[:6], "international": [i for i in cash if not i["national"]][:8],
        "national": [i for i in cash if i["national"]][:8], "miles": search.rankings(items)["miles"][:8],
        "rio": [i for i in items if i["origin"]["code"] in rio][:6],
        "sao_paulo": [i for i in items if i["origin"]["code"] in sao][:6],
        "drops": _drops(db)[:8], "total": len(items), "last_update": last,
        "promos": [_row(p) for p in db.scalars(select(Promo).where(Promo.category != "other")
                                               .order_by(Promo.fetched_at.desc()).limit(6))],
        "sources": [{"name": c.name, "label": c.label, "configured": c.configured()} for c in registry.build()],
        "unread": db.scalar(select(func.count()).select_from(Notification).where(Notification.read.is_(False)))}


def _drops(db: Session) -> list[dict]:
    """Maiores quedas do mínimo diário em relação à última coleta anterior."""
    today = store.local_today()
    rows = db.scalars(select(DailyPrice).where(DailyPrice.kind == "cash", DailyPrice.day >= today - timedelta(days=7))
                      .order_by(DailyPrice.day))
    series: dict[tuple, list[DailyPrice]] = {}
    for r in rows:
        series.setdefault((r.origin, r.destination, r.trip_type, r.cabin), []).append(r)
    out = []
    for (o, d, trip, cabin), s in series.items():
        if len(s) < 2 or s[-1].day < today - timedelta(days=1):
            continue
        a, b = s[-2], s[-1]
        pct = 100 * (a.min_price_brl - b.min_price_brl) / a.min_price_brl
        if pct >= 3:
            from ..services.present import place
            out.append({"origin": place(o), "destination": place(d), "trip_type": trip, "cabin": cabin,
                        "before": a.min_price_brl, "now": b.min_price_brl, "pct": round(pct, 1), "day": b.day,
                        "before_day": a.day, "best_depart": b.best_depart})
    return sorted(out, key=lambda x: -x["pct"])


@router.get("/opportunities")
def opportunities(db: DB, origin: Annotated[list[str] | None, Query(max_length=10)] = None,
                  scope: Literal["any", "international", "national"] = "any",
                  kind: Literal["any", "cash", "award"] = "any", trip_type: Literal["any", "oneway", "round"] = "any",
                  cabin: sc.AnyCabin = "any", passengers: int = Query(1, ge=1, le=9),
                  days: int = Query(365, ge=1, le=365)):
    items = search.opportunities(db, origins=geo.expand(origin or []) or None, scope=scope, kind=kind,
                                 trip_type=trip_type, cabin=cabin, passengers=passengers,
                                 date_to=store.local_today() + timedelta(days=days))
    return {"rankings": search.rankings(items, 40), "total": len(items)}


# ---------- buscas ----------
@router.get("/places")
def places(q: str = Query(min_length=1, max_length=60)):
    return geo.search_places(q)


@router.post("/search")
def do_search(body: sc.SearchIn, db: DB):
    return search.search(db, body.query(), body.mode, body.force)


@router.post("/search/multi")
def do_multi(body: sc.MultiIn, db: DB):
    return search.multi_city(db, [(x.origin, x.destination, x.date) for x in body.legs], body.cabin, body.passengers)


@router.post("/calendar")
def do_calendar(body: sc.CalendarIn, db: DB):
    if not body.destinations or not body.origins:
        raise HTTPException(422, "O calendário precisa de origem e destino.")
    return calendar.build(db, body.query(), body.kind, body.program)


@router.post("/strategies")
def do_strategies(body: sc.SearchIn, db: DB):
    if not body.destinations or not body.origins:
        raise HTTPException(422, "Informe origem e destino para comparar alternativas.")
    if (body.date_to - body.date_from).days > 62:
        raise HTTPException(422, "Para origens alternativas, use uma janela de até 62 dias.")
    return hacks.explore(db, body.query())


@router.post("/offers/{offer_id}/confirm")
def confirm(offer_id: int, body: sc.ConfirmIn, db: DB):
    o = db.get(Offer, offer_id)
    if not o or o.kind != "cash":
        raise HTTPException(404, "Oferta não encontrada.")
    return search.confirm(db, o, body.passengers)


@router.get("/awards/{ref}")
def award_detail(ref: Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{4,60}$")], db: DB,
                 cabin: sc.Cabin = "economy"):
    c = SeatsAero(meter=Meter())
    if not c.configured():
        raise HTTPException(409, "Falta configurar SEATS_AERO_API_KEY.")
    if not db.scalar(select(Offer.id).where(Offer.source_ref == ref).limit(1)):
        raise HTTPException(404, "Emissão não encontrada.")
    try:
        return c.trips(ref, cabin)
    except ConnectorError as e:
        raise HTTPException(502, str(e)) from None


# ---------- histórico ----------
@router.get("/history/routes")
def history_routes(db: DB):
    q = (select(DailyPrice.origin, DailyPrice.destination, DailyPrice.trip_type, DailyPrice.cabin,
                func.count(func.distinct(DailyPrice.day)).label("n"))
         .where(DailyPrice.kind == "cash").group_by(DailyPrice.origin, DailyPrice.destination, DailyPrice.trip_type,
                                                    DailyPrice.cabin).order_by(func.count().desc()).limit(300))
    from ..services.present import place
    return [{"origin": place(r.origin), "destination": place(r.destination), "trip_type": r.trip_type,
             "cabin": r.cabin, "days": r.n} for r in db.execute(q)]


@router.get("/history")
def history(db: DB, origin: str, destination: str, trip_type: sc.Trip = "round", cabin: sc.Cabin = "economy",
            days: int = Query(90, ge=7, le=365)):
    since = store.local_today() - timedelta(days=days)
    rows = list(db.scalars(select(DailyPrice).where(
        DailyPrice.origin.in_(geo.expand([origin])), DailyPrice.destination.in_(geo.expand([destination])),
        DailyPrice.trip_type == trip_type, DailyPrice.cabin == cabin, DailyPrice.day >= since)
        .order_by(DailyPrice.day)))
    cash: dict = {}
    award: dict = {}
    for r in rows:
        if r.kind == "cash" and r.min_price_brl:
            cash[r.day] = min(r.min_price_brl, cash.get(r.day, 1e12))
        elif r.kind == "award" and r.min_miles:
            award.setdefault(r.program, {})[r.day] = min(r.min_miles, award.get(r.program, {}).get(r.day, 10**9))
    vals = list(cash.values())
    stats = None
    if vals:
        from statistics import mean, median
        avg = mean(vals)
        stats = {"min": min(vals), "max": max(vals), "mean": round(avg, 2), "median": round(median(vals), 2),
                 "current": vals[-1], "current_day": list(cash)[-1], "days": len(vals),
                 "vs_mean_pct": round(100 * (vals[-1] - avg) / avg, 1), "enough": len(vals) >= 7}
    return {"cash": [{"day": d, "value": v} for d, v in cash.items()], "stats": stats,
            "awards": [{"program": p, "name": program_name(p), "points": [{"day": d, "value": v} for d, v in s.items()]}
                       for p, s in award.items()]}


# ---------- milhas ----------
@router.get("/programs")
def programs(db: DB):
    return miles.programs_overview(db)


@router.put("/programs/{code}/price")
def set_price(code: str, body: sc.MilePriceIn, db: DB):
    if code not in PROGRAMS:
        raise HTTPException(404, "Programa desconhecido.")
    db.merge(MilePrice(program=code, **body.model_dump(), updated_at=now()))
    db.commit()
    return {"ok": True}


@router.post("/miles/calculate")
def calc(body: sc.CalcIn, db: DB):
    p = db.get(MilePrice, body.program) if body.program else None
    opp = body.opportunity_brl if body.opportunity_brl is not None else (p.opportunity_brl if p else None)
    return miles.calculate(body.miles, body.taxes_brl, body.cash_brl, opp, p.acquisition_brl if p else None).dict()


@router.get("/bonuses")
def bonuses(db: DB):
    return [_row(b) | {"from_name": program_name(b.from_program), "to_name": program_name(b.to_program),
                       "expired": bool(b.valid_until and b.valid_until < store.local_today())}
            for b in db.scalars(select(TransferBonus).order_by(TransferBonus.id.desc()))]


@router.post("/bonuses", status_code=201)
def add_bonus(body: sc.BonusIn, db: DB):
    b = TransferBonus(**body.model_dump(exclude={"source_url"}),
                      source_url=str(body.source_url) if body.source_url else None)
    db.add(b)
    db.commit()
    return _row(b)


@router.delete("/bonuses/{item_id}")
def del_bonus(item_id: int, db: DB):
    return _delete(db, TransferBonus, item_id)


@router.get("/promos")
def promos(db: DB):
    return {"feeds": [u.split("/")[2] for u in feed_urls()],
            "items": [_row(p) for p in db.scalars(select(Promo).order_by(Promo.fetched_at.desc()).limit(60))]}


# ---------- alertas e rotinas ----------
def _delete(db: Session, model, item_id: int) -> dict:
    o = db.get(model, item_id)
    if not o:
        raise HTTPException(404, "Item não encontrado.")
    db.delete(o)
    db.commit()
    return {"ok": True}


def _update(db: Session, model, item_id: int, data: dict) -> dict:
    o = db.get(model, item_id)
    if not o:
        raise HTTPException(404, "Item não encontrado.")
    for k, v in data.items():
        setattr(o, k, v)
    db.commit()
    return _row(o)


def _create(db: Session, model, data: dict) -> dict:
    o = model(**data)
    db.add(o)
    db.commit()
    return _row(o)


@router.get("/rules")
def rules(db: DB):
    return [_row(r) for r in db.scalars(select(AlertRule).order_by(AlertRule.id))]


@router.post("/rules", status_code=201)
def add_rule(body: sc.RuleIn, db: DB):
    return _create(db, AlertRule, body.model_dump())


@router.put("/rules/{item_id}")
def set_rule(item_id: int, body: sc.RuleIn, db: DB):
    return _update(db, AlertRule, item_id, body.model_dump())


@router.delete("/rules/{item_id}")
def del_rule(item_id: int, db: DB):
    return _delete(db, AlertRule, item_id)


@router.get("/watches")
def watches(db: DB):
    return [_row(w) for w in db.scalars(select(Watch).order_by(Watch.id))]


@router.post("/watches", status_code=201)
def add_watch(body: sc.WatchIn, db: DB):
    return _create(db, Watch, body.model_dump())


@router.put("/watches/{item_id}")
def set_watch(item_id: int, body: sc.WatchIn, db: DB):
    return _update(db, Watch, item_id, body.model_dump())


@router.delete("/watches/{item_id}")
def del_watch(item_id: int, db: DB):
    return _delete(db, Watch, item_id)


@router.post("/watches/{item_id}/run", status_code=202)
def run_watch(item_id: int, db: DB):
    if not db.get(Watch, item_id):
        raise HTTPException(404, "Item não encontrado.")
    from kombu.exceptions import OperationalError

    from ..tasks import run_watch as task
    try:
        task.apply_async([item_id], retry=False)
    except OperationalError:
        raise HTTPException(503, "A fila de tarefas está indisponível.") from None
    return {"ok": True}


@router.get("/notifications")
def notifications(db: DB, limit: int = Query(50, ge=1, le=200)):
    rows = list(db.scalars(select(Notification).order_by(Notification.created_at.desc()).limit(limit)))
    by: dict[int, list] = {}
    for d in db.scalars(select(Delivery).where(Delivery.notification_id.in_([n.id for n in rows]))):
        by.setdefault(d.notification_id, []).append({"channel": d.channel, "status": d.status, "error": d.error})
    return [_row(n) | {"deliveries": by.get(n.id, [])} for n in rows]


@router.post("/notifications/read")
def read_all(db: DB):
    db.execute(update(Notification).where(Notification.read.is_(False)).values(read=True))
    db.commit()
    return {"ok": True}


@router.post("/channels/{channel}/test")
def test_channel(channel: Literal["telegram", "email"]):
    text = "Teste do Viajar mais em Família: este canal está pronto para receber alertas."
    try:
        if channel == "telegram":
            notify.send_telegram(text)
        else:
            notify.send_email("Teste de alerta", text)
    except notify.DeliveryError as e:
        raise HTTPException(502, str(e)) from None
    return {"ok": True}


# ---------- fontes e preferências ----------
@router.get("/sources")
def sources(db: DB):
    meter, out = Meter(), []
    for c in registry.build():
        last_ok = db.scalar(select(func.max(SourceCall.at)).where(SourceCall.source == c.name, SourceCall.ok))
        err = db.scalar(select(SourceCall).where(SourceCall.source == c.name, SourceCall.ok.is_(False),
                                                 SourceCall.at >= day_start()).order_by(SourceCall.at.desc()).limit(1))
        out.append({"name": c.name, "label": c.label, "kind": c.kind, "configured": c.configured(),
                    "used_today": meter.used_today(c.name), "daily_limit": c.daily_limit, "last_ok": last_ok,
                    "last_error": {"at": err.at, "message": err.error} if err else None,
                    "offers": db.scalar(select(func.count()).select_from(Offer).where(Offer.source == c.name)),
                    **registry.INFO[c.name]})
    s = get_settings()
    return {"sources": out, "unavailable": registry.UNAVAILABLE,
            "fx": [_row(r) for r in db.scalars(select(FxRate).order_by(FxRate.currency))],
            "channels": {"telegram": s.telegram_ready, "email": s.email_ready}, "feeds": len(feed_urls()),
            "redis": ping()}


@router.get("/settings")
def get_prefs(db: DB):
    from ..services.scoring import LABELS
    return {"weights": settings_store.weights(db), "assumptions": settings_store.assumptions(db), "labels": LABELS}


@router.put("/settings/weights")
def set_weights(body: sc.WeightsIn, db: DB):
    settings_store.save(db, "weights", body.model_dump())
    return {"ok": True}


@router.put("/settings/assumptions")
def set_assumptions(body: sc.AssumptionsIn, db: DB):
    settings_store.save(db, "assumptions", body.model_dump())
    return {"ok": True}
