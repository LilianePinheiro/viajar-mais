import json
import re

import pytest
from sqlalchemy import select

from app import daily
from app.config import get_settings
from app.models import AppSetting, Notification
from app.seed import run as seed


@pytest.fixture(autouse=True)
def curto(monkeypatch):
    monkeypatch.setattr(daily, "POPULAR", ["LIS", "MIA"])
    monkeypatch.setattr(daily, "WINDOW_DAYS", 170)


def test_resumo_diario_envia_e_nao_repete(db, up):
    seed()
    assert daily.main() == 0
    text = "\n".join(up["telegram"])
    assert text.count("Conferir preço") >= 3 and "R$" in text and "confira antes de comprar" in text
    assert all(len(m) <= 4096 for m in up["telegram"])
    assert not re.search(r"&(?!amp;|lt;|gt;|quot;|#)", text)  # HTML bem formado para o Telegram
    keys = db.scalars(select(Notification.dedupe_key)).all()
    assert len(keys) == len(set(keys)) == text.count("Conferir preço")
    up["telegram"].clear()
    assert daily.main() == 0
    db.expire_all()
    again = db.scalars(select(Notification.dedupe_key)).all()
    assert len(again) == len(set(again))  # rota já avisada não volta pelo mesmo preço


def test_preco_que_cai_volta_a_ser_avisado(db, up):
    seed()
    daily.main()
    before = len(db.scalars(select(Notification.id)).all())
    up["factor"] = 0.8
    daily.main()
    db.expire_all()
    keys = db.scalars(select(Notification.dedupe_key)).all()
    assert len(keys) > before and len(set(keys)) < len(keys)


def test_falha_da_fonte_avisa_no_telegram(up):
    seed()
    up["fail"].update({"tp", "travelpayouts", "seats", "seats_aero"})
    assert daily.main() == 1
    assert len(up["telegram"]) == 1 and "falhou" in up["telegram"][0]


def test_descobre_a_conversa_sozinho(db, up, monkeypatch):
    monkeypatch.setattr(get_settings(), "telegram_chat_id", None)
    seed()
    assert daily.main() == 1 and not up["telegram"]  # ninguém falou com o bot
    up["chats"] = [42, 7]
    assert daily.main() == 1 and not up["telegram"]  # ambíguo: não escolhe por conta própria
    up["chats"] = [42]
    assert daily.main() == 0 and up["telegram"]
    assert db.get(AppSetting, "telegram_chat").value == {"id": "42", "group": False}
    up["chats"] = [7]
    assert daily.chat_id(db) == "42"  # um estranho não desvia as mensagens
    up["chats"] = [7, -100]
    assert daily.chat_id(db) == "-100"  # criou o grupo da família: passa a usar o grupo
    up["chats"] = [-200]
    assert daily.chat_id(db) == "-100"


def test_pagina_da_familia(up, tmp_path, monkeypatch):
    monkeypatch.setenv("PAGE_DIR", str(tmp_path))
    seed()
    up["fail"].add("telegram")
    assert daily.main() == 1  # o Telegram falhou, mas a página saiu
    data = json.loads((tmp_path / "ofertas.json").read_text())
    assert data["ofertas"] and all(o["preco"] > 0 and 3 <= o["noites"] <= 30 for o in data["ofertas"])
    dates = [o["ida"] for o in data["ofertas"] if (o["o"], o["d"]) == ("GIG", "LIS")]
    assert len(dates) == daily.DATES_PER_ROUTE and len({d[:7] for d in dates}) > 2  # só a busca detalhada traz tantas


def test_datas_da_rota_cobrem_todos_os_meses():
    rows = [{"depart_date": f"2027-01-{d:02}", "price_brl": 100 + d} for d in range(1, 29)]
    rows.append({"depart_date": "2027-07-10", "price_brl": 900})
    out = daily._dates(rows)
    assert len(out) == daily.DATES_PER_ROUTE and rows[-1] in out and rows[0] in out
