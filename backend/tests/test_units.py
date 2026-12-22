from datetime import date, timedelta

import pytest

from app.connectors.base import iso_minutes, months_between
from app.connectors.promos import classify
from app.data import geo
from app.models import Offer, now
from app.services.miles import calculate
from app.services.scoring import Facts, score
from app.services.settings_store import DEFAULT_WEIGHTS


def test_valor_das_milhas_na_mao():
    # 50.000 milhas a R$ 15 + R$ 250 de taxas = R$ 1.000; dinheiro R$ 2.000 -> 50% e (2000-250)/50 = R$ 35/milheiro
    v = calculate(50000, 250, 2000, 15, 70)
    assert (v.effective_brl, v.savings_brl, v.savings_pct, v.value_per_k) == (1000, 1000, 50, 35)
    assert v.acquisition_brl == 3750 and v.verdict == "miles"


def test_menos_milhas_nem_sempre_e_melhor():
    barato_em_milhas = calculate(40000, 900, 2000, 24)   # menos milhas, milheiro caro, taxa alta
    mais_milhas = calculate(60000, 100, 2000, 13)
    assert mais_milhas.savings_pct > barato_em_milhas.savings_pct


@pytest.mark.parametrize("kw,falta", [
    ((50000, None, 2000, 15), "taxas de emissão"), ((50000, 100, None, 15), "tarifa em dinheiro equivalente"),
    ((50000, 100, 2000, None), "valor do milheiro deste programa")])
def test_dado_ausente_nunca_vira_zero(kw, falta):
    v = calculate(*kw)
    assert v.savings_pct is None and v.verdict == "insufficient" and falta in v.missing


def test_veredito_dinheiro():
    assert calculate(100000, 200, 1000, 20).verdict == "cash"


def test_geo():
    assert geo.expand(["RIO"]) == ["GIG", "SDU"]
    assert geo.expand(["SAO"]) == ["GRU", "CGH", "VCP"]
    assert geo.expand(["xxx"]) == []
    assert 6600 < geo.distance_km("GIG", "MCO") < 7100
    assert geo.is_national("GIG", "SSA") and not geo.is_national("GIG", "LIS")
    assert geo.search_places("orlando")[0]["code"] in ("MCO", "ORL")
    assert [geo.search_places(x)[0]["code"] for x in ("são paulo", "rio de janeiro", "GRU")] == ["SAO", "RIO", "GRU"]
    assert any(p["type"] == "country" for p in geo.search_places("portug"))
    assert "MIA" in geo.destination_alternatives("MCO")


def test_utilidades():
    assert iso_minutes("PT9H20M") == 560 and iso_minutes("P1DT1H") == 1500 and iso_minutes("x") is None
    assert months_between(date(2026, 11, 5), date(2027, 2, 1)) == ["2026-11", "2026-12", "2027-01", "2027-02"]


def test_classificacao_de_promocoes():
    assert classify("Livelo: transfira para a Smiles com até 80% de bônus") == ("transfer_bonus", ["smiles", "livelo"], 80)
    assert classify("Compre milhas LATAM Pass com 50% de desconto")[0] == "miles_promo"
    assert classify("Passagens para Lisboa a partir de R$ 2.500")[0] == "fare"


def _offer(**kw):
    base = dict(kind="cash", data_status="cached", origin="GIG", destination="LIS", price_brl=3000, stops=0,
                duration_min=600, fetched_at=now(), depart_date=date.today() + timedelta(days=30), airlines=[])
    return Offer(**(base | kw))


def test_nota_renormaliza_criterios_ausentes():
    s = score(Facts(offer=_offer(stops=None, duration_min=None), cost_brl=3000), DEFAULT_WEIGHTS, 3000, 6000)
    assert 0 <= s["total"] <= 100 and s["completeness"] < 100
    assert {c["key"]: c["value"] for c in s["components"]}["stops"] is None


def test_falta_de_dado_essencial_nao_ganha_o_ranking():
    """Regressão: emissão sem taxa, sem preço equivalente e sem valor do milheiro liderava o painel."""
    vazia = _offer(kind="award", price_brl=None, miles=60000, taxes_brl=None)
    a = score(Facts(offer=vazia, similar_dates=8, positioning_brl=0), DEFAULT_WEIGHTS, 3000, 6000)["total"]
    b = score(Facts(offer=_offer(stops=1), cost_brl=4000, savings_pct=15), DEFAULT_WEIGHTS, 3000, 6000)["total"]
    assert a < 45 < b


def test_nota_premia_economia_e_voo_direto():
    f = dict(cost_brl=3000, savings_pct=40)
    a = score(Facts(offer=_offer(), **f), DEFAULT_WEIGHTS, 2000, 6000)["total"]
    b = score(Facts(offer=_offer(stops=2, duration_min=1800), **f), DEFAULT_WEIGHTS, 2000, 6000)["total"]
    assert a > b


def test_travelpayouts_le_o_dia_em_que_o_preco_foi_visto():
    from app.connectors.travelpayouts import _seen_at
    assert _seen_at("/search/SAO1102FLN1?t=G3&search_date=17122026&x=1").isoformat() == "2026-12-17T12:00:00+00:00"
    assert _seen_at("/search/SAO1102FLN1") is None and _seen_at(None) is None and _seen_at("?search_date=zz") is None
