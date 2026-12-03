# -*- coding: utf-8 -*-
"""DF-F09 C2 · 联读与仓管齐套灯：退染档不得涂成可封样，判级详情须对色差档。

期望当前代码跑红：dye_gate.stage_matrix 只看色卡状态就判「出厂色卡」绿，
即退染批一旦有已封样影子行就误报可封（假绿属 card_svc / grade_svc / dye_gate）。
"""
from __future__ import annotations

import db
from services import card_svc, dye_gate, grade_svc


def _force_rogue_seal(lot_no: str) -> None:
    """模拟旧写口遗留的退染已封样影子行（读层必须把它挡在外面）。"""
    with db.connect() as conn:
        conn.execute("UPDATE shade_card SET status='已封样' WHERE lot_no=?", (lot_no,))
        conn.commit()


def test_retreat_stage_not_green(fresh):
    seal = dye_gate.can_seal_card("LOT-秋香03")
    assert seal["ok"] is False

    _force_rogue_seal("LOT-秋香03")
    stages = {s["stage"]: s for s in dye_gate.stage_matrix("LOT-秋香03")}
    assert stages["出厂色卡"]["status"] == "已封样"
    # 色差档退染 → 出厂色卡不得判 ok（当前假绿）
    assert stages["出厂色卡"]["ok"] is False


def test_grade_detail_matches_rank(fresh):
    _force_rogue_seal("LOT-秋香03")
    assert grade_svc.shade_rank("LOT-秋香03") == "退染"
    verdict = grade_svc.seal_verdict("LOT-秋香03")
    assert verdict["ok"] is False
    assert "退染" in verdict["reason"]
    assert verdict["rank"] == "退染"


def test_warehouse_light_not_sealable(fresh):
    _force_rogue_seal("LOT-秋香03")
    lights = {x["lot_no"]: x for x in dye_gate.seal_lights()}
    assert lights["LOT-秋香03"]["sealable"] is False, "仓管齐套灯不得把退染档涂成可封"
    assert "退染" in lights["LOT-秋香03"]["reason"]
    # 正式封样簿剔除退染
    assert all(r["lot_no"] != "LOT-秋香03" for r in card_svc.formal_sealed())


def test_warehouse_view_agrees_with_grade(fresh):
    view = dye_gate.warehouse_view("LOT-秋香03")
    assert view["seal"]["ok"] is False
    assert view["grade"]["rank"] == "退染"
    assert "退染" in view["reject_reason"]
    assert view["card_sealed"] is False
