import json
from dataclasses import replace
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select, update

from app.connectors.base import Query, RawOffer
from app.models import AlertRule, DailyPrice, Delivery, Notification, Offer, SourceCall, TransferBonus, Watch, now
from app.seed import run as seed
from app.services import alerts, hacks, monitor, notify, search, store

T = store.local_today()


def query(**kw):
    base = dict(origins=("GIG", "SDU"), destinations=("MCO",), date_from=T + timedelta(days=10),
                date_to=T + timedelta(days=50), trip_type="round")
    return Query(**(base | kw))


def test_cambio_usa_ultimo_boletim(fx):
    assert fx == {"USD": 5.0, "EUR": 6.0}


def test_busca_completa_compara_dinheiro_e_milhas(db, fx):
    seed()
    r = search.search(db, query())
    assert {c["source"]: c["status"] for c in r["coverage"]} == {
        "travelpayouts": "ok", "duffel": "skipped", "seats_aero": "ok"}
    cash, miles = r["rankings"]["cash"], r["rankings"]["miles"]
    assert cash and miles and "parcial" in r["warning"]
    assert [c["price_brl"] for c in cash] == sorted(c["price_brl"] for c in cash)
    assert all(c["status"] == "cached" and not c["confirmed"] and c["link"].startswith("https://www.aviasales.com/")
               for c in cash)
    m = next(x for x in miles if x["program"] == "smiles")
    assert m["trip_type"] == "round" and m["return_date"] > m["depart_date"]
    assert m["taxes_brl"] == 450  # 2 trechos x US$ 45 x 5,00
    assert m["valuation"]["effective_brl"] == pytest.approx(m["miles"] / 1000 * 15 + 450, abs=0.01)
    u = next(x for x in miles if x["program"] == "united")
    assert u["taxes_brl"] is None and u["valuation"]["verdict"] == "insufficient"


def test_cache_evita_segunda_chamada(db, fx, up):
    search.search(db, query())
    n = len(up["calls"])
    r = search.search(db, query())
    assert len(up["calls"]) == n and [c["status"] for c in r["coverage"]] == ["reused", "skipped", "reused"]


def test_fonte_com_erro_nao_derruba_as_outras(db, fx, up):
    up["fail"].add("seats_aero")
    r = search.search(db, query())
    st = {c["source"]: c for c in r["coverage"]}
    assert st["seats_aero"]["status"] == "error" and "HTTP 500" in st["seats_aero"]["notes"][-1]
    assert r["rankings"]["cash"]


def test_todas_as_fontes_fora(db, up):
    up["fail"] |= {"seats_aero", "travelpayouts", "duffel"}
    r = search.search(db, query())
    assert r["total"] == 0 and r["warning"].startswith("Nenhuma fonte respondeu")


def test_limite_diario_bloqueia(db, monkeypatch, up):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "seats_aero_daily_limit", 0)
    r = search.search(db, query(), "award")
    assert r["coverage"][0]["status"] == "error" and "Limite diário" in r["coverage"][0]["notes"][-1]
    assert "seats_aero" not in up["calls"]


def test_duffel_ao_vivo_e_por_pessoa(db, fx):
    d = T + timedelta(days=20)
    r = search.search(db, query(origins=("GIG",), date_from=d, date_to=d, return_from=d + timedelta(days=10),
                                return_to=d + timedelta(days=10), passengers=4), "cash")
    live = [c for c in r["rankings"]["cash"] if c["source"] == "duffel"]
    assert live and live[0]["price_brl"] == 2500 and live[0]["total_brl"] == 10000 and live[0]["confirmed"]


def test_chave_de_teste_duffel_e_descartada(db, fx, up):
    up["duffel_live"] = False
    d = T + timedelta(days=20)
    r = search.search(db, query(date_from=d, date_to=d, trip_type="oneway"), "cash")
    c = next(c for c in r["coverage"] if c["source"] == "duffel")
    assert c["count"] == 0 and "TESTE" in " ".join(c["notes"])
    assert not db.scalar(select(func.count()).select_from(Offer).where(Offer.source == "duffel"))


def test_moeda_sem_cambio_nao_entra_na_comparacao(db):
    _, notes = store.save(db, [RawOffer("duffel", "cash", "live", "GIG", "MCO", "oneway", T + timedelta(days=5),
                                        price=100, currency="USD")])
    assert "USD" in notes[0] and db.scalar(select(Offer)).price_brl is None


def test_sem_destino_e_oportunidades(db, fx):
    seed()
    r = search.search(db, query(destinations=(), origins=("GIG", "GRU")))
    assert len({c["destination"]["code"] for c in r["rankings"]["cash"]}) > 8
    items = search.opportunities(db, scope="international")
    assert items and not any(i["national"] for i in items)
    assert {i["origin"]["country"] for i in items} == {"Brasil"}
    keys = [(i["origin"]["code"], i["destination"]["code"], i["trip_type"], i["kind"], i["program"]) for i in items]
    assert len(keys) == len(set(keys))


def test_historico_vira_referencia(db, fx):
    search.search(db, query(), "cash")
    cur = db.scalar(select(DailyPrice).where(DailyPrice.origin == "GIG"))
    db.add_all([DailyPrice(day=T - timedelta(days=i), kind="cash", origin="GIG", destination="MCO", trip_type="round",
                           cabin="economy", min_price_brl=cur.min_price_brl * 2) for i in range(1, 11)])
    db.commit()
    best = search.search(db, query(), "cash")["rankings"]["cash"][0]
    assert best["reference"]["basis"] == "history" and best["reference_pct"] == 50


def test_calendario(api, fx):
    r = api.post("/api/calendar", json={"origins": ["RIO"], "destinations": ["MCO"], "date_to":
                 str(T + timedelta(days=90)), "min_nights": 5, "max_nights": 15}).json()
    assert r["covered_days"] > 60 and len(r["months"]) >= 3
    m = r["months"][0]
    assert m["min"] <= m["median"]
    assert r["weeks"][0]["min"] == min(d["value"] for d in r["days"])


def test_estrategias_somam_todos_os_custos(db, fx):
    r = hacks.explore(db, query())
    assert r["baseline"]["total_brl"] == r["baseline"]["offer"]["total_brl"]
    done = [s for s in r["strategies"] if s["complete"]]
    assert done
    for s in done:
        assert s["total_brl"] == pytest.approx(sum(x["amount_brl"] for x in s["lines"]), abs=0.05)
        if s["offer"]["origin"]["code"] not in ("GIG", "SDU"):
            assert len(s["lines"]) > 1  # nunca só o preço da passagem principal
    for s in r["strategies"]:
        if not s["complete"]:
            assert s["missing"] and s["total_brl"] is None


def _main(depart_at="2027-03-10T21:00:00-03:00"):
    return Offer(kind="cash", origin="CNF", destination="MCO", trip_type="round", depart_date=date(2027, 3, 10),
                 return_date=date(2027, 3, 20), depart_at=depart_at, price_brl=3000, airlines=[], source="travelpayouts")


def _pos(day, hour, back):
    return Offer(kind="cash", origin="SSA", destination="CNF", trip_type="round", depart_date=date(2027, 3, day),
                 return_date=date(2027, 3, back), depart_at=f"2027-03-{day}T{hour:02d}:00:00-03:00", duration_min=60,
                 price_brl=500, airlines=[], source="travelpayouts")


def test_conexao_curta_e_volta_impossivel_sao_rejeitadas():
    from app.services.settings_store import DEFAULT_ASSUMPTIONS as cfg
    f = lambda p: hacks._positioning(["SSA"], _main(), [p], cfg, 2)  # noqa: E731
    assert f(_pos(10, 18, 21)) is None          # 2h de conexão
    assert f(_pos(10, 12, 20)) is None          # volta no mesmo dia após voo longo
    ok = f(_pos(10, 12, 21))
    assert ok["total"] == 1000 and len(ok["lines"]) == 1
    noite = f(_pos(9, 12, 21))
    assert noite["total"] == 1250 and "Pernoite" in noite["lines"][1]["label"]


def test_confirmacao_ao_vivo(api, db, fx):
    search.search(db, query(), "cash")
    o = db.scalar(select(Offer).where(Offer.source == "travelpayouts").order_by(Offer.price_brl))
    r = api.post(f"/api/offers/{o.id}/confirm", json={"passengers": 2}).json()
    assert r["live_brl"] == 2500 and r["status"] in ("confirmed", "higher")


def _rule(db, **kw):
    base = dict(name="r", type="fare", origins=["RIO"], min_savings_pct=5, channels=["panel", "telegram", "email"])
    r = AlertRule(**(base | kw))
    db.add(r)
    db.commit()
    return r


def test_alerta_ponta_a_ponta(db, fx, up):
    from aiosmtpd.controller import Controller
    mails = []

    class H:
        async def handle_DATA(self, s, ses, env):
            mails.append(env.content.decode())
            return "250 OK"

    w = Watch(name="rio", origins=["RIO"], mode="cash", window_days=200)
    db.add(w)
    _rule(db, scope="international")
    db.commit()
    assert monitor.run_watch(db, w.id)["count"] > 10
    assert alerts.evaluate(db)["r"] > 0
    n = db.scalars(select(Notification)).all()
    body = "\n".join(x.title + x.body for x in n)
    for part in ("Rio de Janeiro (GIG)", "Datas:", "Companhia:", "Preço por pessoa: R$", "Economia:", "Situação:"):
        assert part in body
    assert all(x.link.startswith("https://") for x in n)
    ctl = Controller(H(), hostname="127.0.0.1", port=8912)
    ctl.start()
    try:
        out = notify.deliver_due(db)
    finally:
        ctl.stop()
    assert out == {"sent": 2 * len(n), "failed": 0} and up["telegram"] and mails
    assert all(len(t) <= 4096 for t in up["telegram"])
    assert alerts.evaluate(db)["r"] <= 1  # só a rota que passou do limite de 8 por rodada
    assert alerts.evaluate(db)["r"] == 0
    keys = db.scalars(select(Notification.dedupe_key)).all()
    assert len(keys) == len(set(keys))
    up["factor"] = 0.8                    # caiu mais de 10%: avisa de novo
    monitor.run_watch(db, w.id)
    assert alerts.evaluate(db)["r"] > 0


def test_entrega_tenta_de_novo_e_nao_vaza_token(db, up, caplog):
    up["fail"].add("telegram")
    n = Notification(dedupe_key="k", title="t", body="b")
    db.add(n)
    db.flush()
    notify.enqueue(db, n, ["telegram"], "immediate")
    db.commit()
    assert notify.deliver_due(db)["failed"] == 1
    d = db.scalar(select(Delivery))
    assert d.status == "pending" and d.attempts == 1 and d.send_after > now()
    assert "tg-token" not in caplog.text + d.error
    up["fail"].clear()
    db.execute(update(Delivery).values(send_after=now()))
    db.commit()
    assert notify.deliver_due(db)["sent"] == 1


def test_economia_exigida_sem_referencia_nao_alerta(db):
    store.save(db, [RawOffer("travelpayouts", "cash", "cached", "GIG", "LIS", "round", T + timedelta(days=30),
                             T + timedelta(days=40), price=900, currency="BRL")])
    _rule(db)
    assert alerts.evaluate(db)["r"] == 0


def test_dia_barato_comum_nao_vira_promocao(api, db, fx):
    """Carregar o calendário inteiro não pode transformar o mínimo de sempre em oportunidade."""
    api.post("/api/calendar", json={"origins": ["GIG"], "destinations": ["MCO"], "date_to": str(T + timedelta(days=200))})
    i = next(x for x in search.opportunities(db, kind="cash") if x["destination"]["code"] == "MCO")
    assert i["reference"]["basis"] == "months" and i["reference"]["samples"] <= 8


def test_alerta_de_milhas_bonus_e_queda(db, fx):
    seed()
    db.execute(update(AlertRule).values(active=False))
    db.commit()
    w = Watch(name="m", origins=["GIG", "GRU"], mode="both", trip_type="oneway", window_days=60)
    db.add_all([w, TransferBonus(from_program="livelo", to_program="smiles", bonus_pct=80)])
    db.commit()
    monitor.run_watch(db, w.id)
    db.add(DailyPrice(day=T - timedelta(days=1), kind="cash", origin="GIG", destination="LIS", trip_type="oneway",
                      cabin="economy", min_price_brl=9000))
    _rule(db, name="milhas", type="award", min_savings_pct=None, max_miles=60000)
    _rule(db, name="bonus", type="transfer_bonus", min_savings_pct=50)
    _rule(db, name="queda", type="price_drop")
    out = alerts.evaluate(db)
    assert out["milhas"] > 0 and out["bonus"] == 1 and out["queda"] == 1
    award = db.scalar(select(Notification).where(Notification.title.contains("milhas Smiles")))
    assert "Taxas:" in award.body and "antes de transferir" in award.body
    s = [i for i in search.opportunities(db, kind="award") if i["program"] == "smiles"][0]
    assert s["valuation"]["transfer"]["points"] == round(s["miles"] / 1.8)


def test_prioridade_rio_sp_na_fila(db):
    seed()
    names = [w.name for w in monitor.due(db)]
    assert names[-1] == "Outras capitais brasileiras"


def test_rss(db, monkeypatch):
    import httpx

    from app.config import get_settings
    from app.connectors.promos import refresh_promos
    monkeypatch.setattr(get_settings(), "promo_feed_urls", "https://blog.example/feed,http://inseguro.example/feed")
    rss = """<rss version="2.0"><channel><title>x</title><item><title>Livelo com 100% de bônus na transferência para
    Smiles</title><link>https://blog.example/a</link></item><item><title>x</title><link>javascript:1</link></item></channel></rss>"""
    tr = httpx.MockTransport(lambda r: httpx.Response(200, text=rss))
    assert refresh_promos(db, transport=tr) == (1, []) and refresh_promos(db, transport=tr) == (0, [])
    _rule(db, type="transfer_bonus", min_savings_pct=90, origins=[], created_at=now() - timedelta(hours=1))
    assert alerts.evaluate(db)["r"] == 1


# ---------- API ----------
def test_api_exige_senha():
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as c:
        for path in ("/api/dashboard", "/api/sources", "/api/rules"):
            assert c.get(path).status_code == 401
        assert c.post("/api/login", json={"password": "errada"}).status_code == 401
        c.cookies.set("viajar_session", "forjado")
        assert c.get("/api/dashboard").status_code == 401
        for _ in range(15):
            c.post("/api/login", json={"password": "x"})
        assert c.post("/api/login", json={"password": "senha-de-teste"}).status_code == 429


def test_nao_sobe_sem_senha(monkeypatch):
    from app import auth
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "app_password", None)
    with pytest.raises(RuntimeError):
        auth.check_startup()


def test_api_rotas(api, db, fx):
    seed()
    r = api.post("/api/search", json={"origins": ["RIO"], "destinations": ["LIS"], "passengers": 3})
    assert r.status_code == 200 and r.json()["rankings"]["overall"]
    for p in ("dashboard", "opportunities", "programs", "bonuses", "promos", "rules", "watches", "notifications",
              "sources", "settings", "history/routes", "history?origin=GIG&destination=LIS", "places?q=lisb"):
        assert api.get(f"/api/{p}").status_code == 200, p
    txt = json.dumps([api.get("/api/sources").json(), api.get("/api/dashboard").json()])
    for secret in ("tp-token", "duffel_live_x", "sa-key", "tg-token", "senha-de-teste"):
        assert secret not in txt
    d = api.get("/api/awards/smiles-GIG-LIS-0").json()
    assert d["trips"][0]["taxes"] == 45 and len(d["links"]) == 1


def test_api_validacao(api):
    bad = [("search", {"origins": ["ZZZZ"]}), ("search", {"date_from": "2030-01-10", "date_to": "2030-01-01"}),
           ("search", {"passengers": 0}), ("rules", {"name": "x", "type": "fare"}),
           ("bonuses", {"from_program": "livelo", "to_program": "livelo", "bonus_pct": 10}),
           ("bonuses", {"from_program": "livelo", "to_program": "smiles", "bonus_pct": 10, "source_url": "javascript:1"}),
           ("strategies", {"origins": ["GIG"]})]
    for path, body in bad:
        r = api.post(f"/api/{path}", json=body)
        assert r.status_code == 422 and isinstance(r.json()["detail"], str), (path, r.text)
    assert api.post("/api/logout", content="x", headers={"content-type": "text/plain"}).status_code == 200


def test_api_crud_e_csrf(api, db):
    w = api.post("/api/watches", json={"name": "Orlando", "origins": ["RIO"], "destinations": ["MCO"]}).json()
    assert api.put(f"/api/watches/{w['id']}", json={"name": "O", "origins": ["GIG"], "active": False}).json()["active"] is False
    assert api.request("DELETE", f"/api/watches/{w['id']}", json={}).status_code == 200
    assert api.post("/api/rules", content='{"name":"x"}', headers={"content-type": "text/plain"}).status_code == 415


def test_multidestinos(api, fx):
    r = api.post("/api/search/multi", json={"passengers": 2, "legs": [
        {"origin": "GIG", "destination": "LIS", "date": str(T + timedelta(days=20))},
        {"origin": "LIS", "destination": "MAD", "date": str(T + timedelta(days=25))}]}).json()
    assert len(r["legs"]) == 2 and r["single"]["total_brl"] == 5000
    if all(r["legs"]):
        assert r["separate_total_brl"] == pytest.approx(sum(x["total_brl"] for x in r["legs"]))


def test_uso_registrado(db, fx):
    search.search(db, query(), "cash")
    assert db.scalar(select(func.count()).select_from(SourceCall).where(SourceCall.source == "travelpayouts")) > 0


def test_janela_e_paradas(db, fx):
    r = search.search(db, replace(query(), max_stops=0, min_nights=9, max_nights=11), "cash")
    assert all(c["stops"] == 0 for c in r["rankings"]["cash"])
