"""アドオン：CM の見本と感想（社外秘・2026-11-30 社長「作った動画のサンプルをさ　社員ページに張ってほしいな　んで、感想書くコーナーがあるといいな。
あと、特許が絡んでるから　社外秘　ですって大きく書いておいて。」）。kai.py（ID とパスワードの入口）の中に付ける。

道：
  /kai/cm/                 … 見本の頁（入っている人だけ。入っていなければ 401 で中身を出さない）
  /kai/cm/v/<id>.mp4       … 動画（入っている人だけ。途中から読む Range に対応＝iPhone で再生できる）
  /kai/cm/api/ichiran      … 動画の一覧と感想（全部の人の分・名前と日時つき）
  /kai/cm/api/kaku         … 感想を書く（POST {v, bun}・印 X-KAI が要る）
置き場（内緒の場所・公開の倉庫や kailab.co.jp には置かない）：
  cm_mihon/ichiran.json … 並べる動画の表（1行足すと並ぶ）
  cm_mihon/v/           … 動画のファイル
  cm_mihon/kansou.jsonl … 感想（1行1件：id・t（日本時間）・v・dai・kai_id・na・bun）。広報課はここを読む。
iri（kai_id_settei.json）が切れていれば全部 404。
"""
from __future__ import annotations

import datetime as dt
import json
import re
import secrets
import threading
import time
from pathlib import Path

import kai

LOCK = threading.Lock()
BUN_MAX = 2000
HTML = Path(__file__).resolve().parent / "cm_mihon.html"
V_ID = re.compile(r"[a-z0-9_]{1,40}")


def d() -> Path:
    return kai.naisho() / "cm_mihon"


def ichiran() -> list[dict]:
    try:
        xs = json.loads((d() / "ichiran.json").read_text(encoding="utf-8")).get("douga") or []
    except Exception:
        return []
    out = []
    for x in xs:
        if isinstance(x, dict) and V_ID.fullmatch(str(x.get("id", ""))) and str(x.get("fairu", "")).lower().endswith(".mp4"):
            p = (d() / "v" / Path(str(x["fairu"])).name)
            if p.is_file():
                out.append({"id": x["id"], "dai": str(x.get("dai") or x["id"]), "setsumei": str(x.get("setsumei") or ""), "p": p})
    return out


def kansou_yomu() -> list[dict]:
    out = []
    try:
        for l in (d() / "kansou.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                x = json.loads(l)
            except Exception:
                continue
            if isinstance(x, dict):
                out.append(x)
    except FileNotFoundError:
        pass
    return out


def kansou_tasu(x: dict) -> None:
    with LOCK:
        d().mkdir(parents=True, exist_ok=True)
        with open(d() / "kansou.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")


RENDA: dict[str, list[float]] = {}


def renda_ok(k: str, kaisuu: int, haba: int) -> bool:
    now = time.time()
    xs = [t for t in RENDA.get(k, []) if now - t < haba]
    if len(xs) >= kaisuu:
        RENDA[k] = xs
        return False
    RENDA[k] = xs + [now]
    return True


def tsukeru(app) -> None:
    from aiohttp import web

    def nai():
        return web.Response(status=404, text="404 Not Found")

    def kabuse(r):
        r.headers["Cache-Control"] = "no-store"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers["X-Robots-Tag"] = "noindex, nofollow"
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["X-Frame-Options"] = "SAMEORIGIN"
        return r

    def jres(o, status=200):
        return kabuse(web.json_response(o, status=status, dumps=lambda v: json.dumps(v, ensure_ascii=False)))

    async def page(req):
        if not kai.iri():
            return nai()
        if not req.path.endswith("/"):
            raise web.HTTPFound("/kai/cm/")
        if not kai.hito(req):   # 入っていない人には中身（動画の名前も）を出さない
            r = web.Response(status=401, content_type="text/html",
                             text='<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                                  '<title>KAI</title><p style="font:16px/1.7 system-ui;margin:40px 16px">社員ページに入ってから開いてください。'
                                  '<br><a href="/kai/shain/">社員ページの入口へ</a></p>')
            return kabuse(r)
        r = web.Response(text=HTML.read_text(encoding="utf-8"), content_type="text/html")
        kabuse(r)
        r.headers["Content-Security-Policy"] = "frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
        return r

    async def douga(req):
        if not kai.iri():
            return nai()
        a = kai.hito(req)
        if not a:
            return kabuse(web.Response(status=401, text="401"))
        x = next((v for v in ichiran() if v["id"] == req.match_info["id"]), None)
        if not x:
            return nai()
        r = web.FileResponse(x["p"], headers={"Content-Type": "video/mp4", "Content-Disposition": "inline"})   # Range（途中から読む）は FileResponse が受ける
        r.headers["Cache-Control"] = "private, no-store"
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["X-Robots-Tag"] = "noindex, nofollow"
        r.headers["Referrer-Policy"] = "no-referrer"
        return r

    async def api_ichiran(req):
        if not kai.iri():
            return nai()
        if not kai.hito(req):
            return jres({"ok": False}, 401)
        ks = kansou_yomu()
        return jres({"ok": True, "douga": [{"id": v["id"], "dai": v["dai"], "setsumei": v["setsumei"],
                                            "kansou": [{"t": k.get("t", ""), "na": k.get("na", ""), "bun": k.get("bun", "")} for k in ks if k.get("v") == v["id"]]}
                                           for v in ichiran()]})

    async def api_kaku(req):
        if not kai.iri():
            return nai()
        a = kai.hito(req)
        if not a:
            return jres({"ok": False, "naze": "入り直してください"}, 401)
        if req.headers.get("X-KAI") != "1":
            return jres({"ok": False, "naze": "印がありません"}, 403)
        try:
            x = await req.json()
        except Exception:
            return jres({"ok": False, "naze": "形が違います"}, 400)
        v = next((v for v in ichiran() if v["id"] == str(x.get("v", ""))), None)
        if not v:
            return jres({"ok": False, "naze": "その動画はありません"}, 404)
        bun = "\n".join(l.rstrip() for l in str(x.get("bun", "")).replace("\r", "").strip().splitlines())[:BUN_MAX]
        if not bun:
            return jres({"ok": False, "naze": "感想を書いてください"}, 400)
        if not renda_ok(a["id"], 20, 600):
            return jres({"ok": False, "naze": "続けて送りすぎです。少し待ってください"}, 429)
        k = {"id": "C" + dt.datetime.now(kai.JST).strftime("%Y%m%d%H%M%S") + secrets.token_hex(2), "t": kai.ima(), "v": v["id"], "dai": v["dai"],
             "kai_id": a["id"], "na": a["namae"], "bun": bun}
        kansou_tasu(k)
        kai.log(f"CM の見本に感想 {k['id']}（{v['id']}・{a['id']}・{len(bun)}字）")
        return jres({"ok": True, "t": k["t"], "na": k["na"]})

    r = app.router
    r.add_get("/kai/cm", page)
    r.add_get("/kai/cm/", page)
    r.add_get(r"/kai/cm/v/{id:[a-z0-9_]{1,40}}.mp4", douga)
    r.add_get("/kai/cm/api/ichiran", api_ichiran)
    r.add_post("/kai/cm/api/kaku", api_kaku)
