# -*- coding: utf-8 -*-
"""DF-F09 共享夹具：每个用例独立 SQLite 库，避免 /data 只读与串库。"""
from __future__ import annotations

import pathlib
import sys

BACKEND = pathlib.Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import pytest  # noqa: E402

import db  # noqa: E402
from seed import seed_data  # noqa: E402


@pytest.fixture(autouse=True)
def _isolate_db(tmp_path, monkeypatch):
    """所有用例默认落到本用例临时库，杜绝 /data 只读与跨用例串库。"""
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "dyefast.sqlite3")
    yield


@pytest.fixture()
def fresh(tmp_path):
    """灌入种子数据，返回 db 模块。"""
    db.ensure_db()
    seed_data()
    return db


def make_valid_lot(lot_no: str, grade_no: str, card_no: str) -> dict:
    """克隆一条完整放行链（坯布→配方→轧染→三牢度→判级→草稿色卡）。"""
    ts = db.now_iso()
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO cloth_lot(lot_no, fabric, gsm, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (lot_no, "纯棉斜纹", 150.0, "已点收", "race", "test", ts, ts),
        )
        conn.execute(
            "INSERT INTO dye_recipe(recipe_no, lot_no, dye_code, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (f"RC-{lot_no}", lot_no, "RACE", "定方", "race", "test", ts, ts),
        )
        conn.execute(
            "INSERT INTO pad_run(run_no, lot_no, recipe_no, speed_mpm, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (f"PAD-{lot_no}", lot_no, f"RC-{lot_no}", 24.0, "已落布", "race", "test", ts, ts),
        )
        conn.execute(
            "INSERT INTO wash_fast(test_no, lot_no, grade, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (f"WS-{lot_no}", lot_no, 4.0, "达标", "race", "test", ts, ts),
        )
        conn.execute(
            "INSERT INTO rub_fast(test_no, lot_no, dry_grade, wet_grade, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (f"RB-{lot_no}", lot_no, 4.0, 3.5, "达标", "race", "test", ts, ts),
        )
        conn.execute(
            "INSERT INTO light_fast(test_no, lot_no, hours, grade, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (f"LT-{lot_no}", lot_no, 20.0, 4.0, "达标", "race", "test", ts, ts),
        )
        conn.execute(
            "INSERT INTO delta_grade(grade_no, lot_no, de_cmc, rank, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (grade_no, lot_no, 0.4, "A级", "已判", "race", "test", ts, ts),
        )
        cur = conn.execute(
            "INSERT INTO shade_card(card_no, lot_no, grade_no, status, note, actor, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (card_no, lot_no, grade_no, "草稿色卡", "race", "test", ts, ts),
        )
        conn.commit()
        return {"id": int(cur.lastrowid), "lot_no": lot_no}


@pytest.fixture()
def valid_lot(fresh):
    """返回造合格未封样批的工厂函数。"""
    return make_valid_lot
