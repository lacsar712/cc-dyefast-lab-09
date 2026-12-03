# -*- coding: utf-8 -*-
"""DF-F09 C1 · 色卡席封样闸：退染不得封样、正式封样簿剔除退染、已封样拒回刷。

夹具为「退染偷封样」：退染批经色卡写口封样必须被拒，且已封样行数不增。
期望当前代码跑红（退染能封成已封样）。
"""
from __future__ import annotations

import pytest

import db
from services import card_svc, grade_svc


def _draft_card(lot_no: str) -> dict:
    rows = [c for c in card_svc.list_items(500) if c["lot_no"] == lot_no and c["status"] == "草稿色卡"]
    assert rows, f"{lot_no} 无草稿色卡"
    return rows[0]


def test_retreat_card_seal_refused(fresh):
    """色卡席点封样：LOT-秋香03 色差档为退染，必须拒绝，已封样行数不增。"""
    card = _draft_card("LOT-秋香03")
    h0 = db.table_status_histogram("shade_card")
    assert h0.get("已封样", 0) == 1  # 种子里仅 LOT-靛蓝07 已封样

    with pytest.raises(ValueError) as ei:
        card_svc.update_status(card["id"], "已封样", "keeper-a")
    assert "退染" in str(ei.value)

    h1 = db.table_status_histogram("shade_card")
    assert h1.get("已封样", 0) == h0.get("已封样", 0), "已封样行数不得上涨"
    assert card_svc.get_item(card["id"])["status"] == "草稿色卡"
    # 判级详情仍对色差档 = 退染
    assert grade_svc.shade_rank("LOT-秋香03") == "退染"


def test_reseal_sealed_card_refused(fresh):
    """已封样色卡再点封样必须拒回刷，不得双写。"""
    sealed = [c for c in card_svc.list_items(500) if c["lot_no"] == "LOT-靛蓝07" and c["status"] == "已封样"]
    assert sealed, "LOT-靛蓝07 应有已封样种子卡"
    with pytest.raises(ValueError):
        card_svc.update_status(sealed[0]["id"], "已封样", "keeper-b")


def test_formal_seal_book_excludes_retreat(fresh):
    """即使存在退染批的已封样影子行，正式封样簿也必须剔除退染。"""
    with db.connect() as conn:
        conn.execute("UPDATE shade_card SET status='已封样' WHERE lot_no='LOT-秋香03'")
        conn.commit()

    rows = card_svc.formal_sealed()
    assert all(r["lot_no"] != "LOT-秋香03" for r in rows), "封样簿不得并入退染行"
    assert any(r["lot_no"] == "LOT-靛蓝07" for r in rows)
