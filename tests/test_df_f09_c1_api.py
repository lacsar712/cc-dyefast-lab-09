# -*- coding: utf-8 -*-
"""DF-F09 C1 API 冒烟：封样闸经 HTTP 写口同样生效，正式封样簿与仓管屏分离退染。"""
from __future__ import annotations

import falcon
import falcon.testing

from app_factory import create_app
from services import card_svc


def _login_cookie(client: falcon.testing.TestClient, username: str = "dispatcher") -> str:
    r = client.simulate_post("/api/login", json={"username": username, "password": "dyefast"})
    assert r.status_code == 200, r.text
    raw = r.headers.get("set-cookie") or ""
    return raw.split(";", 1)[0]


def test_http_retreat_seal_refused(fresh):
    client = falcon.testing.TestClient(create_app())
    cookie = _login_cookie(client)
    card = [c for c in card_svc.list_items(500) if c["lot_no"] == "LOT-秋香03" and c["status"] == "草稿色卡"][0]
    r = client.simulate_post(
        f"/api/cards/{card['id']}/status", json={"status": "已封样"},
        headers={"Cookie": cookie},
    )
    assert r.status_code == 400, r.text
    assert "退染" in r.json["detail"]
    assert card_svc.get_item(card["id"])["status"] == "草稿色卡"


def test_http_sealed_book_and_warehouse(fresh):
    client = falcon.testing.TestClient(create_app())
    cookie = _login_cookie(client)
    sealed = client.simulate_get("/api/cards/sealed", headers={"Cookie": cookie})
    assert sealed.status_code == 200
    lots = [x["lot_no"] for x in sealed.json["items"]]
    assert "LOT-靛蓝07" in lots
    assert "LOT-秋香03" not in lots

    wh = client.simulate_get("/api/dye/warehouse", params={"lot": "LOT-秋香03"}, headers={"Cookie": cookie})
    assert wh.status_code == 200
    view = wh.json["view"]
    assert view["seal"]["ok"] is False
    assert "退染" in view["reject_reason"]
    assert view["card_sealed"] is False


def test_http_observer_cannot_seal(fresh):
    client = falcon.testing.TestClient(create_app())
    cookie = _login_cookie(client, "observer")
    r = client.simulate_post("/api/cards/1/status", json={"status": "已封样"}, headers={"Cookie": cookie})
    assert r.status_code == 403, r.text


def test_http_unauthenticated_is_401(fresh):
    client = falcon.testing.TestClient(create_app())
    r = client.simulate_get("/api/cards/sealed")
    assert r.status_code == 401, r.text
