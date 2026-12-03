# -*- coding: utf-8 -*-
"""DF-F09 C3 · 双路抢封：同一退染批两端同时点封样不得双成；同批封样不得双写。

期望当前代码跑红：两条并发 update_status('已封样') 对退染批双双成功（双成）。
"""
from __future__ import annotations

import threading

import db
from services import card_svc


def _draft_card(lot_no: str) -> dict:
    rows = [c for c in card_svc.list_items(500) if c["lot_no"] == lot_no and c["status"] == "草稿色卡"]
    assert rows, f"{lot_no} 无草稿色卡"
    return rows[0]


def _race(card_id: int, actors: list[str]) -> list[str]:
    barrier = threading.Barrier(len(actors))
    results: list[str] = []
    lock = threading.Lock()

    def worker(actor: str) -> None:
        barrier.wait()
        try:
            card_svc.update_status(card_id, "已封样", actor)
            out = "ok"
        except ValueError:
            out = "refused"
        with lock:
            results.append(out)

    threads = [threading.Thread(target=worker, args=(a,)) for a in actors]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def test_retreat_race_no_double_success(fresh):
    """两名色卡仓管同时抢同一退染批封样：不得双成，不得新增已封样行。"""
    card = _draft_card("LOT-秋香03")
    h0 = db.table_status_histogram("shade_card").get("已封样", 0)
    results = _race(card["id"], ["keeper-1", "keeper-2"])
    assert results.count("ok") == 0, "退染批不得有任一端封样成功"
    assert card_svc.get_item(card["id"])["status"] == "草稿色卡"
    assert db.table_status_histogram("shade_card").get("已封样", 0) == h0


def test_valid_race_single_winner_no_double_write(valid_lot):
    """合格批两端抢封：只能一端成功，封样簿同批只落一行。"""
    card = valid_lot("LOT-RACE-77", "DG-RACE-77", "SC-RACE-77")
    results = _race(card["id"], ["keeper-1", "keeper-2"])
    assert results.count("ok") == 1, f"应恰好一端成功，实际 {results}"
    assert results.count("refused") == 1
    sealed_rows = [r for r in card_svc.formal_sealed() if r["lot_no"] == "LOT-RACE-77"]
    assert len(sealed_rows) == 1, "同批封样不得双写"


def test_valid_race_many_workers_single_writer(valid_lot):
    """加大并发压力：多端同时抢封合格批，仍只能落一行、只一个成功。"""
    card = valid_lot("LOT-RACE-88", "DG-RACE-88", "SC-RACE-88")
    actors = [f"keeper-{i}" for i in range(6)]
    results = _race(card["id"], actors)
    assert results.count("ok") <= 1, f"最多一端成功，实际 {results}"
    sealed_rows = [r for r in card_svc.formal_sealed() if r["lot_no"] == "LOT-RACE-88"]
    assert len(sealed_rows) == 1, "同批封样不得双写"
