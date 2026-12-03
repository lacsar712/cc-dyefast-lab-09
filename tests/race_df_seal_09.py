#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DF-F09 双路抢封脚本 · race_df_seal_09

对运行中的染厂台发起两路并发封样，验证：
  1. 退染批两端同时点封样 → 两端全拒，已封样行数不增（不得双成）。
  2. 合格批两端同时点封样 → 恰好一端成功，封样簿同批只落一行（不得双写）。

用法:
  python race_df_seal_09.py --base http://127.0.0.1:13408 \
      --user dispatcher --password dyefast --lot LOT-秋香03
"""
from __future__ import annotations

import argparse
import http.cookiejar
import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor


def _opener() -> urllib.request.OpenerDirector:
    jar = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def _request(opener, method: str, url: str, body: dict | None = None, cookie: str = "") -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with opener.open(req, timeout=15) as resp:
            set_cookie = resp.headers.get("set-cookie") or ""
            out = json.loads(resp.read() or b"{}")
            return resp.status, out, set_cookie.split(";", 1)[0] if set_cookie else ""
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read() or b"{}"), ""
        except Exception:
            return exc.code, {}, ""


def _login(base: str, user: str, password: str):
    """返回 (opener, cookie)。会话 Cookie 带 Secure，http 下 jar 不发送，故显式透传。"""
    opener = _opener()
    code, _, cookie = _request(opener, "POST", f"{base}/api/login", {"username": user, "password": password})
    if code != 200:
        raise SystemExit(f"登录失败: {code}")
    return opener, cookie


def _find_draft(session, base: str, lot: str) -> dict:
    code, data, _ = _request(session[0], "GET", f"{base}/api/cards", cookie=session[1])
    for item in data.get("items", []):
        if item.get("lot_no") == lot and item.get("status") == "草稿色卡":
            return item
    raise SystemExit(f"{lot} 无草稿色卡可抢")


def _sealed_count(session, base: str) -> int:
    _, data, _ = _request(session[0], "GET", f"{base}/api/cards/sealed", cookie=session[1])
    return len(data.get("items", []))


def _post_seal(base: str, user: str, password: str, card_id: int) -> int:
    session = _login(base, user, password)
    code, _, _ = _request(session[0], "POST", f"{base}/api/cards/{card_id}/status", {"status": "已封样"}, cookie=session[1])
    return code


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:13408")
    ap.add_argument("--user", default="dispatcher")
    ap.add_argument("--password", default="dyefast")
    ap.add_argument("--lot", default="LOT-秋香03")
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()
    base = args.base.rstrip("/")

    admin = _login(base, args.user, args.password)
    card = _find_draft(admin, base, args.lot)
    before = _sealed_count(admin, base)
    _, rep, _ = _request(admin[0], "GET", f"{base}/api/dye/report/{urllib.parse.quote(args.lot)}", cookie=admin[1])
    rank = (rep.get("snapshot", {}).get("grade") or {}).get("rank") or rep.get("grade_gate", {}).get("rank")
    print(f"批次 {args.lot} · 色卡#{card['id']} · 色差档={rank} · 抢封前已封样={before}")

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        codes = list(pool.map(lambda _: _post_seal(base, args.user, args.password, card["id"]), range(args.workers)))

    after = _sealed_count(admin, base)
    ok = sum(1 for c in codes if c == 200)
    print(f"并发结果 HTTP: {codes} · 成功={ok} · 已封样 {before}→{after}")

    if rank == "退染":
        good = ok == 0 and after == before
        print("判定:", "通过（退染两端全拒且行数不增）" if good else "失败（退染被双成/行数上涨）")
    else:
        good = ok == 1 and before + 1 == after
        print("判定:", "通过（合格批恰好一端成功且单写入）" if good else "失败（同批双写或零成功）")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
