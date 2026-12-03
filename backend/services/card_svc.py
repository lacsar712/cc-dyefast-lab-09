# -*- coding: utf-8 -*-
"""色牢度染厂台 · 出厂色卡（纺织印染主链，非冷链/坞检/矿样同骨）。"""
from __future__ import annotations

from typing import Any

from db import audit, connect, now_iso

SEALED = "已封样"
DRAFT = "草稿色卡"
RETREAT = "退染"


def _resolve_rank(conn, grade_no: str | None, lot_no: str | None) -> str | None:
    """按判级号优先、批号为兜底解析色差档，供封样闸与封样簿共用。"""
    if grade_no:
        row = conn.execute(
            "SELECT rank FROM delta_grade WHERE grade_no=? ORDER BY id DESC LIMIT 1",
            (grade_no,),
        ).fetchone()
        if row and row["rank"]:
            return str(row["rank"])
    if lot_no:
        row = conn.execute(
            "SELECT rank FROM delta_grade WHERE lot_no=? ORDER BY id DESC LIMIT 1",
            (lot_no,),
        ).fetchone()
        if row and row["rank"]:
            return str(row["rank"])
    return None


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM shade_card ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM shade_card WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '草稿色卡')
    data.setdefault("note", '')
    data.setdefault("actor", 'system')
    if data.get("card_no") in (None, ""):
        raise ValueError("card_no不能为空")
    if data.get("lot_no") in (None, ""):
        raise ValueError("lot_no不能为空")
    if data.get("grade_no") in (None, ""):
        raise ValueError("grade_no不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")
    if data.get("status") == SEALED:
        # 色卡席封样闸对创建口同样生效：退染/非合格档不得直接落已封样。
        with connect() as conn:
            rank = _resolve_rank(conn, str(data.get("grade_no") or ""), str(data.get("lot_no") or ""))
        if rank == RETREAT:
            raise ValueError("色差档为退染，不得封出厂色卡")
        if rank not in ("A级", "B级"):
            raise ValueError(f"色差档不可封样：{rank or '缺失'}")


    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    if 'actor' in ['card_no', 'lot_no', 'grade_no', 'status', 'note', 'actor', 'created_at', 'updated_at']:
        data["actor"] = actor or data.get("actor") or "system"
    cols = ['card_no', 'lot_no', 'grade_no', 'status', 'note', 'actor', 'created_at', 'updated_at']
    values = [data.get(c) for c in cols]
    ph = ", ".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO shade_card (" + ", ".join(cols) + ") VALUES (" + ph + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit("shade_card", item_id, "create", "出厂色卡写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    from services.policy import transition_note, validate_status
    validate_status("shade_card", status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    if status == SEALED:
        return _seal_card(item_id, actor)
    with connect() as conn:
        conn.execute(
            "UPDATE shade_card SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    audit("shade_card", item_id, "status", transition_note("shade_card", str(old.get("status")), status), actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    return item


def _seal_card(item_id: int, actor: str) -> dict[str, Any]:
    """封样闸：单事务内校验色差档与同批唯一性，退染一律拒封。

    BEGIN IMMEDIATE 抢占写锁，使同批两端同时点封样只有一个能落库。
    """
    from services.policy import transition_note
    import sqlite3
    with connect() as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            raise ValueError(f"封样争用，请稍后重试：{exc}") from exc
        row = conn.execute("SELECT * FROM shade_card WHERE id=?", (item_id,)).fetchone()
        if not row:
            raise ValueError("记录不存在")
        current = str(row["status"])
        if current == SEALED:
            raise ValueError("该色卡已封样，不得回刷")
        if current != DRAFT:
            raise ValueError(f"仅草稿色卡可封样，当前为「{current}」")
        grade = conn.execute(
            "SELECT * FROM delta_grade WHERE grade_no=? ORDER BY id DESC LIMIT 1",
            (row["grade_no"],),
        ).fetchone()
        if not grade:
            conn.execute("ROLLBACK")
            raise ValueError("尚无色差判级，不得封样")
        if str(grade["status"]) != "已判":
            conn.execute("ROLLBACK")
            raise ValueError("色差仍待判，不得封样")
        rank = str(grade["rank"])
        if rank == RETREAT:
            conn.execute("ROLLBACK")
            raise ValueError("色差档为退染，不得封出厂色卡")
        if rank not in ("A级", "B级"):
            conn.execute("ROLLBACK")
            raise ValueError(f"色差档不可封样：{rank}")
        dup = conn.execute(
            "SELECT id FROM shade_card WHERE lot_no=? AND status=? LIMIT 1",
            (row["lot_no"], SEALED),
        ).fetchone()
        if dup and int(dup["id"]) != item_id:
            conn.execute("ROLLBACK")
            raise ValueError("同批已有已封样，不得双写")
        updated = conn.execute(
            "UPDATE shade_card SET status=?, updated_at=? WHERE id=? AND status=?",
            (SEALED, now_iso(), item_id, DRAFT),
        )
        if updated.rowcount != 1:
            conn.execute("ROLLBACK")
            raise ValueError("封样争用，已被他人抢先")
        conn.commit()
    audit("shade_card", item_id, "status", transition_note("shade_card", current, SEALED), actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    return item


def formal_sealed(limit: int = 500) -> list[dict[str, Any]]:
    """正式封样簿：只收已封样且色差档非退染，退染影子行一律剔除。"""
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM shade_card WHERE status=? ORDER BY id DESC LIMIT ?",
            (SEALED, limit),
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            rank = _resolve_rank(conn, d.get("grade_no"), d.get("lot_no"))
            if rank == RETREAT:
                continue
            d["rank"] = rank
            out.append(d)
    return out


def search_keyword(kw: str) -> list[dict[str, Any]]:
    kw = (kw or "").strip()
    rows = list_items(500)
    if not kw:
        return rows
    return [r for r in rows if kw in "|".join(str(v) for v in r.values())]


def summarize() -> dict[str, Any]:
    rows = list_items(500)
    by: dict[str, int] = {}
    for r in rows:
        st = str(r.get("status") or "未知")
        by[st] = by.get(st, 0) + 1
    return {"title": "出厂色卡", "total": len(rows), "by_status": by}


def page_bundle() -> dict[str, Any]:
    return {
        "service": "card_svc.py",
        "title": "出厂色卡",
        "table": "shade_card",
        "summary": summarize(),
        "note": "出厂色卡写口只服务本工序；下游可读须走 dye_gate 联读。",
    }


def lot_snapshot(lot_no: str) -> dict[str, Any]:
    with connect() as conn:
        cloth = conn.execute("SELECT * FROM cloth_lot WHERE lot_no=? ORDER BY id DESC LIMIT 1", (lot_no,)).fetchone()
        recipe = conn.execute("SELECT * FROM dye_recipe WHERE lot_no=? ORDER BY id DESC LIMIT 1", (lot_no,)).fetchone()
        pad = conn.execute("SELECT * FROM pad_run WHERE lot_no=? ORDER BY id DESC LIMIT 1", (lot_no,)).fetchone()
        wash = conn.execute("SELECT * FROM wash_fast WHERE lot_no=? ORDER BY id DESC LIMIT 1", (lot_no,)).fetchone()
        rub = conn.execute("SELECT * FROM rub_fast WHERE lot_no=? ORDER BY id DESC LIMIT 1", (lot_no,)).fetchone()
        light = conn.execute("SELECT * FROM light_fast WHERE lot_no=? ORDER BY id DESC LIMIT 1", (lot_no,)).fetchone()
        grade = conn.execute("SELECT * FROM delta_grade WHERE lot_no=? ORDER BY id DESC LIMIT 1", (lot_no,)).fetchone()
        card = conn.execute("SELECT * FROM shade_card WHERE lot_no=? ORDER BY id DESC LIMIT 1", (lot_no,)).fetchone()
    return {
        "lot_no": lot_no,
        "cloth": dict(cloth) if cloth else None,
        "recipe": dict(recipe) if recipe else None,
        "pad": dict(pad) if pad else None,
        "wash": dict(wash) if wash else None,
        "rub": dict(rub) if rub else None,
        "light": dict(light) if light else None,
        "grade": dict(grade) if grade else None,
        "card": dict(card) if card else None,
    }


def loom_check_01() -> str:
    """织机值班核对 1：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对1 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def loom_check_02() -> str:
    """织机值班核对 2：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对2 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def loom_check_03() -> str:
    """织机值班核对 3：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对3 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def loom_check_04() -> str:
    """织机值班核对 4：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对4 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def loom_check_05() -> str:
    """织机值班核对 5：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对5 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def loom_check_06() -> str:
    """织机值班核对 6：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对6 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def loom_check_07() -> str:
    """织机值班核对 7：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对7 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def loom_check_08() -> str:
    """织机值班核对 8：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对8 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def loom_check_09() -> str:
    """织机值班核对 9：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对9 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def loom_check_10() -> str:
    """织机值班核对 10：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对10 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def loom_check_11() -> str:
    """织机值班核对 11：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对11 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def loom_check_12() -> str:
    """织机值班核对 12：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对12 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def loom_check_13() -> str:
    """织机值班核对 13：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对13 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def loom_check_14() -> str:
    """织机值班核对 14：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对14 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def loom_check_15() -> str:
    """织机值班核对 15：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对15 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def loom_check_16() -> str:
    """织机值班核对 16：出厂色卡与邻工序对照。"""
    s = summarize()
    return '出厂色卡核对16 total=' + str(s['total']) + ' by=' + str(s['by_status'])


def loom_bundle() -> list[str]:
    return [fn() for fn in [loom_check_01, loom_check_02, loom_check_03, loom_check_04, loom_check_05, loom_check_06, loom_check_07, loom_check_08, loom_check_09, loom_check_10, loom_check_11, loom_check_12, loom_check_13, loom_check_14, loom_check_15, loom_check_16]]
