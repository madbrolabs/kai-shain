"""アドオン：プロジェクトページ（参加する人・リーダー・社長が同じ1枚を使う。2026-12-28 社長「この形で作って」）。kai.py（ID とパスワードの入口）の中に付ける。

流れ：好きなソフトを選ぶ →「参加する」→ 説明1枚を自分の AI に渡す → AI が「こう変えてみました」（仮の更新＝PR）を出す
      → 主任の AI が中身を読んで確かめる（kenpin.py）→ リーダーが試して、採用・見送り・ひとこと → 本人の LINE の部屋へ弁天が知らせる。
はじめに練習（名簿に1行足す）を1回。形が合えば機械が見て通す。アイディアに「やってみたい」と手を挙げて OK が出ると、空の倉庫とページが出来る。

道（どれも ID で入っている人だけ・書く口は印 X-KAI が要る）：
  /kai/project/                       … 頁（project.html）
  /kai/project/api/ichiran            … その人に見せる全部
  /kai/project/api/setsumei/{pid}     … 自分の AI に渡す説明
  /kai/project/api/{shu}（POST）      … hairu saiyou miokuri hitokoto torikesu leader kikaku yaru yaru_kettei shimau
  /kai/project/e/{pid}.jpg ・ /kai/project/an/{pid}/{n}/{mae|ato}.jpg … 絵
  /kai/project/tamesu/{pid}/{n}       … 試す（n=0 は今の版）。別の住所（hyou.json の tameshi_url）へ飛ばす
試しの別の住所：人が作った画面を社員ページと同じ住所で動かすと、見た人（社長）の入った状態で何でも出来てしまう。だから別の住所で、
  ファイルを配るだけ（プログラムは動かさない）・外への送信は止める（CSP）。主任が見た版だけ。

置き場（内緒の場所/project/）：
  hyou.json   … ソフトの表 {"tameshi_url","project":[{id,na,hito,repo,j,ate,hoshii,tameshi,hajime,fuda,renshuu,jiyuu,moto}]}
                j＝ok（参加できる）/ junbi（準備中）/ tsukuru（新しい企画の倉庫を用意している途中。出来るまで集める係が続ける）
                moto＝本物の倉庫と、写しに入れる物（utsushi.py が使う）。hoshii＝ほしい案・chuui＝AI に伝える気をつける事。jiyuu＝新しい企画（本物はこの倉庫。リーダーは直に入れてよい）
  kumi.json   … {pid:{"leader":ID,"sanka":[ID]}}      hito.json … {ID:{"github","renshuu":練習が済んだ時刻}}
  an.json     … {"pid#番号":{mita,kotoba,kettei,kimeta,hi,torikeshi,ireta,e}}   kikaku.json … 頁から足したアイディア（形はアイディア帳の札と同じ）
                （hyou.json の kakusu＝アイディアの並びに出さない札の id）
  kiroku.jsonl … だれの案が、いつ、だれの決めで採用されたか（足すだけ・消さない）
決める人：そのソフトのリーダー。リーダー本人の案は社長。採用の取り消しとリーダーを替えるのは社長だけ。
採用で入るのは「参加用の写し」（新しい企画は、その倉庫）だけ。本物へは主任が入れ、kenpin.py ireta で記す。公開・お金・特許は、この頁では何も起きない。
"""
from __future__ import annotations

import asyncio
import base64
import datetime as dt
import hashlib
import hmac
import io
import json
import mimetypes
import msvcrt
import re
import secrets
import shutil
import subprocess
import threading
import time
import zipfile
from pathlib import Path

import kai

M = None  # 門番（mon.py）そのもの。tsukeru()・kenpin.py・試験が入れる（ここで import すると、動いている門番とは別の物が出来る）
HERE = Path(__file__).resolve().parent


class _Jou:
    """紙を書く順番待ち。門番の中だけでなく、主任の道具（kenpin.py＝別のプログラム）とも重ならないようにする。"""
    def __init__(self):
        self.r, self.n, self.f = threading.RLock(), 0, None

    def __enter__(self):
        self.r.acquire()
        try:
            if self.n == 0:
                d().mkdir(parents=True, exist_ok=True)
                self.f = open(d() / ".jou", "a+b")
                for i in range(200):
                    try:
                        self.f.seek(0)
                        msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
                        break
                    except OSError:
                        if i == 199:
                            self.f.close()
                            raise
                        time.sleep(0.05)
            self.n += 1
        except BaseException:
            self.r.release()
            raise

    def __exit__(self, *_):
        self.n -= 1
        if self.n == 0:
            self.f.close()  # 閉じると、札も外れる
        self.r.release()


JOU = _Jou()
TOBI = "https://shain.kailab.co.jp/kai/project/"
PID = re.compile(r"[a-z0-9_]{1,40}")
YARIKAKE = re.compile(r"^(作る|作った|作業中|立ち上げ|試し)")  # もう始まっている札（アイディアの並びには出さない）
E_KATACHI = re.compile(r"(mae|ato)\.(png|jpe?g|webp)", re.I)
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".json": "application/json", ".webmanifest": "application/manifest+json", ".svg": "image/svg+xml", ".wasm": "application/wasm", ".woff2": "font/woff2",
        ".glb": "model/gltf-binary", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".ogg": "audio/ogg", ".wav": "audio/wav", ".webp": "image/webp"}  # Windows の表は .js を違う型で返す事がある


# ---------- 置き場 ----------
def d() -> Path:
    return M.NAISHO / "project"


def _y(na: str, kara):
    """紙を読む。無ければ空。壊れていれば止める（空と取り違えて上書きしない）。"""
    try:
        return json.loads((d() / na).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return kara


def _k(na: str, o) -> None:
    M.wj(d() / na, o)


def hyou() -> list[dict]:
    return _y("hyou.json", {}).get("project", [])


def pj(pid) -> dict | None:
    return next((p for p in hyou() if p["id"] == pid), None)


def pj_repo(repo: str) -> dict | None:
    return next((p for p in hyou() if p.get("repo") == repo), None)


def sid(p: dict) -> str:
    """門番の集めた一覧（mon_joutai.json）での名前。"""
    return "renshuu" if p.get("renshuu") else "p_" + p["id"]


def kaihatsu() -> list[dict]:
    """門番の「載せるソフトの表」に足す分。練習の倉庫は、もともと載っている。"""
    try:
        return [{"id": sid(p), "project": p["id"], "namae": p["na"], "repo": p["repo"], "tameshi": "", "shoutai": True, "utsushi": True, "ate": p.get("ate", "")}
                for p in hyou() if p.get("repo") and p.get("j") == "ok" and not p.get("renshuu")]
    except (OSError, ValueError) as e:
        M.log(f"プロジェクトの表を読めませんでした {e!r}")
        return []


# ---------- 人 ----------
def shachou() -> str:
    return next((i for i, x in kai.hyou().items() if x.get("kubun") == "shachou" and not x.get("teishi")), "shachou")


def na(i: str | None) -> str:
    """画面と知らせに出す名前。"""
    if i == "shunin":
        return "主任の AI"
    x = kai.hyou().get(i or "") or {}
    if x.get("kubun") == "shachou" or i == "shachou":
        return "加藤さん"
    return re.sub(r"(くん|さん|君|様|ちゃん)$", "", str(x.get("namae") or i or "")) + "さん"


def ikiteru(i: str) -> bool:
    x = kai.hyou().get(i)
    return bool(x) and not x.get("teishi")


def github_no(login: str) -> str:
    """GitHub の名前から、社員ページの ID。"""
    return next((i for i, x in _y("hito.json", {}).items() if x.get("github", "").lower() == str(login or "").lower() and login), "")


def leader(pid: str) -> str:
    l = (_y("kumi.json", {}).get(pid) or {}).get("leader") or ""
    return l if l and ikiteru(l) else shachou()


def kimeru(pid: str, dare: str) -> str:
    """その案を決める人。リーダー本人の案は、社長が決める。"""
    l = leader(pid)
    return shachou() if dare and dare == l else l


def heya_e(i: str, hon: str) -> None:
    """その人へ知らせる。社長は1対1の LINE、ほかの人は登録してある LINE の部屋。"""
    if i == shachou():
        M.shachou_shiraseru("プロジェクトページ", hon)
    else:
        g = (_y("hito.json", {}).get(i) or {}).get("github", "")
        if g:
            M.heya_shiraseru(g, hon)


def honnin_e(x: dict, hon: str) -> None:
    """案を出した本人へ。ID とまだ結んでいない人でも、LINE の部屋の登録があれば届く。"""
    i = github_no(x.get("dare", ""))
    if i:
        heya_e(i, f"{na(i)}、{hon}")
    elif x.get("dare"):
        M.heya_shiraseru(x["dare"], hon)


# ---------- 案（仮の更新） ----------
def kid(pid: str, n) -> str:
    return f"{pid}#{int(n)}"


def an_kaku(pid: str, n, **k) -> dict:
    with JOU:
        a = _y("an.json", {})
        x = a.setdefault(kid(pid, n), {})
        x.update(k)
        _k("an.json", a)
        return x


def kotoba_tasu(pid: str, n, dare: str, bun: str, sha: str) -> None:
    with JOU:
        a = _y("an.json", {})
        a.setdefault(kid(pid, n), {}).setdefault("kotoba", []).append({"d": dare, "b": bun, "hi": M.ima(), "sha": sha})
        _k("an.json", a)


def prs(p: dict, j: dict | None = None) -> list[dict]:
    """集めてある仮の更新。会社のアカウントが出した物（取り消しの後始末など）は、案として出さない。"""
    j = j if j is not None else M.rj(M.JOUTAI, {})
    return [x for x in next((s.get("prs", []) for s in j.get("soft", []) if s.get("id") == sid(p)), []) if not x.get("uchi")]


def jou(x: dict, rec: dict, zumi: bool) -> str:
    """案の今：kakunin（主任が見ている）machi（返事待ち）naoshi（直しの途中）saiyou miokuri torikeshi"""
    if rec.get("torikeshi"):
        return "torikeshi"
    if rec.get("kettei") or x["joutai"] != "kari":
        return rec.get("kettei") or x["joutai"]
    if (rec.get("kotoba") or [{}])[-1].get("sha") == x.get("sha"):
        return "naoshi"
    return "machi" if zumi else "kakunin"


def ima_no(p: dict, x: dict, rec: dict) -> tuple[str, bool]:
    """（案の今, 決めてよいか）。決めてよいのは、いまの版を主任が見終わっている時だけ（ひとことの後でも、決めてよい）。"""
    zumi = M.kenpin_zumi(p["repo"], x["n"], x.get("sha", ""), x)
    j = jou(x, rec, zumi)
    return j, zumi and j in ("machi", "naoshi")


def an_ima(pid: str, n) -> tuple[dict, dict, dict, str, bool]:
    """（ソフト, 集めた一覧の1件, 控え, 今, 決めてよいか）。無ければ ValueError。"""
    p = pj(pid)
    x = next((x for x in prs(p) if x["n"] == int(n)), None) if p else None
    if not x:
        raise ValueError("この案は見つかりません。画面を開き直してください。")
    rec = _y("an.json", {}).get(kid(pid, n)) or {}
    return p, x, rec, *ima_no(p, x, rec)


def kaeta(x: dict) -> list[str]:
    """本文の「変えた所：」の下の箇条書き。無ければ「中身：」の1行、それも無ければ初めの1行。"""
    out, naka = [], False
    for l in str(x.get("setsumei") or "").splitlines():
        t = l.strip().strip("#*").strip()
        if t.startswith("変えた所"):
            naka = True
            nokori = t[4:].lstrip("：: ").strip()
            if nokori:
                out.append(nokori)
        elif naka and re.match(r"[-・*＊]\s*\S", l.strip()):
            out.append(l.strip().lstrip("-・*＊ ").strip())
        elif naka and t:
            naka = False
    hitotsu = x.get("naiyou") or next((l.strip("#* ").strip() for l in str(x.get("setsumei") or "").splitlines() if l.strip("#* ").strip()), "")
    return [M.kirei(o, 140) for o in out[:6]] or ([M.kirei(hitotsu, 200)] if hitotsu else [])


def an_url(pid: str, n) -> str:
    return f"{TOBI}#a={pid}.{int(n)}"


def an_misete(a: dict, p: dict, x: dict, rec: dict, j: str, yoi: bool) -> dict:
    dare = github_no(x.get("dare", ""))
    kim, boku = kimeru(p["id"], dare), a["id"]
    e = rec.get("e") if (rec.get("e") or {}).get("sha") == x.get("sha") else {}
    return {"p": p["id"], "n": x["n"], "dai": x["daimei"], "dare": na(dare) if dare else M.kirei(x.get("dare"), 40), "jibun": bool(dare) and dare == boku,
            "nani": kaeta(x), "mita": rec.get("mita", ""), "j": j, "hi": x["hi"], "sha": x.get("sha", ""),
            "kawatta": bool(x.get("kawatta")) and j == "kakunin", "mae": bool(e.get("mae")), "ato": bool(e.get("ato")),
            "kotoba": [{"d": na(k["d"]), "b": k["b"], "hi": k["hi"][5:16].replace("T", " ")} for k in rec.get("kotoba", [])],
            "kimeru": na(kim), "boku": kim == boku and yoi, "kimeta": na(rec["kimeta"]) if rec.get("kimeta") else "",
            "kimeta_hi": str(rec.get("hi", ""))[:10], "ireta": bool(rec.get("ireta")), "honmono": bool(p.get("moto")),
            "tamesu": p.get("tameshi") == "shizuka" and (yoi or j == "saiyou" and M.kenpin_zumi(p["repo"], x["n"], x.get("sha", ""), x)),
            "torikesu": a["kubun"] == "shachou" and j == "saiyou" and not p.get("renshuu")}


# ---------- 見せる物 ----------
def ichiran(a: dict) -> dict:
    boku, sh = a["id"], a["kubun"] == "shachou"
    j, kumi, hito, an = M.rj(M.JOUTAI, {}), _y("kumi.json", {}), _y("hito.json", {}), _y("an.json", {})
    ore = hito.get(boku) or {}
    shoutai = {(s["repo"], s["github"].lower()): s for s in j.get("shoutai", [])}
    ps, ans = [], []
    for p in hyou():
        l = leader(p["id"])
        sanka = [i for i in (kumi.get(p["id"]) or {}).get("sanka", []) if i != l and ikiteru(i)]
        s = shoutai.get((p.get("repo"), ore.get("github", "").lower())) or {}
        haitta = (boku in sanka or boku == l and not sh) and bool(ore.get("github"))
        ps.append({"id": p["id"], "na": p["na"], "hito": p.get("hito", ""), "e": (d() / "e" / f'{p["id"]}.jpg').exists(), "leader": na(l), "leader_id": l,
                   "boku_leader": l == boku, "naka": [na(i) for i in sanka], "j": p.get("j", "junbi"), "renshuu": bool(p.get("renshuu")),
                   "jiyuu": bool(p.get("jiyuu")), "hoshii": p.get("hoshii", []), "haitta": haitta,
                   "asobu": p.get("j") == "ok" and p.get("tameshi") == "shizuka",
                   "shoutai": {"j": s["joutai"], "kigen": s.get("kigen", ""), "url": f'https://github.com/{M.OWNER}/{p["repo"]}/invitations'}
                   if haitta and s.get("joutai") in ("machi", "kigire") else None})
        for x in prs(p, j) if p.get("j") == "ok" else []:
            rec = an.get(kid(p["id"], x["n"])) or {}
            ans.append(an_misete(a, p, x, rec, *ima_no(p, x, rec)))
    o = {"ok": True, "ore": {"id": boku, "na": na(boku), "shachou": sh, "github": ore.get("github", ""), "renshuu": bool(ore.get("renshuu")) or sh},
         "project": ps, "an": ans, "idea": idea(a), "te": te(a), "tsukutta": j.get("tsukutta", "")}
    if sh:
        o["hito"] = [{"id": i, "na": na(i)} for i in kai.hyou() if ikiteru(i)]
    return o


# ---------- アイディアと、新しい企画 ----------
def fuda_misete() -> list[dict]:
    """人に見せてよい札だけ・見せてよい中身だけ（社員の箱 data_shain.json と、この頁から足した物）。"""
    hako = (M.rj(M.NAISHO / "out" / "data_shain.json", {}).get("hoka") or {}).get("yaritai") or {}
    return list(_y("kikaku.json", {}).get("fuda", [])) + [f for f in hako.get("fuda", []) if f.get("id")]


def idea(a: dict) -> list[dict]:
    """まだ始まっていないアイディア。"""
    hajimatta = {p.get("fuda") for p in hyou()} | set(_y("hyou.json", {}).get("kakusu", []))
    genpon = kai._yaritai_genpon()
    te_ = {x["fuda"]: x["joutai"] for x in reversed(kai._yaritai_te()) if x["kai_id"] == a["id"]}
    out = []
    for f in fuda_misete():
        i = str(f["id"])
        dankai = str(genpon.get(i, {}).get("dankai", ""))
        if i in hajimatta or i not in genpon or YARIKAKE.match(dankai) or re.search(r"出願待ち|特許の下書き|BB-002", dankai) or not f.get("daimei"):
            continue
        kata = f.get("dare_id")
        out.append({"id": i, "dai": f["daimei"], "hito": f.get("hitokoto", ""), "imamade": f.get("imamade", ""), "korekara": f.get("korekara", ""),
                    "dekiru": f.get("dekiru") or [], "dare": na(kata) if kata else "", "te": te_.get(i, ""),
                    "shimau": bool(kata) and (a["kubun"] == "shachou" or kata == a["id"])})
    return out


def te(a: dict) -> list[dict]:
    """社長の返事を待っている手（社長だけ）。"""
    if a["kubun"] != "shachou":
        return []
    return [{"id": x["id"], "fuda": x["fuda"], "dai": x["daimei"], "dare": na(x["kai_id"]), "b": x.get("hitokoto", "")} for x in kai.yaritai_kanri()["te"]]


def kikaku(a: dict, dai: str, bun: str, jibun: bool) -> dict:
    """新しいアイディアを置く。自分でやる時は、続けて手を挙げる（社長はそのまま始まる）。"""
    dai, bun = M.kirei(dai, 40), M.kirei(bun, 400)
    if not dai or not bun:
        raise ValueError("名前と、どんな物かを書いてください。")
    with JOU:
        k = _y("kikaku.json", {"fuda": []})
        if any(f["daimei"] == dai and f["dare_id"] == a["id"] for f in k["fuda"]):
            raise ValueError("同じ名前のアイディアが、もう置いてあります。")
        i = "k_" + secrets.token_hex(4)
        k["fuda"].insert(0, {"id": i, "daimei": dai, "hitokoto": bun, "dankai": "アイディア", "dare_id": a["id"], "hi": M.ima()})
        _k("kikaku.json", k)
    M.log(f"新しいアイディア {i}（{a['id']}・{'自分でやる' if jibun else 'だれかに'}）")
    if jibun:
        return dict(yaru(a, i, ""), fuda=i)
    M.oshiraseru(f"プロジェクトページに、新しいアイディアが置かれました：{M.hito_no(dai, 40)}（{na(a['id'])}）\n{M.hito_no(bun, 400)}" + M.HITO_CHUUI, "アイディア帳")
    return {"ok": True, "fuda": i}


def yaru(a: dict, fuda: str, hitokoto: str) -> dict:
    """「やってみたい」。社長が押せばすぐ始まる。ほかの人は、社長の返事を待つ（OK なら、その人がリーダーで始まる）。"""
    if fuda not in {x["id"] for x in idea(a)}:
        raise ValueError("このアイディアは見つかりません。もう始まっているかもしれません。")
    if a["kubun"] == "shachou":
        return {"ok": True, "p": hajimeru(fuda, a["id"])}
    k, f = kai._yaritai_kumi().get(fuda, {}), kai._yaritai_genpon()[fuda]
    l = kai._yaritai_leader(f, k, kai.hyou())
    o, _, bun = kai.yaritai_uketsuke(a, fuda, "sanka" if l else "leader", M.kirei(hitokoto, 200))  # もうリーダーがいる札（社長の札など）には、参加で手を挙げる
    if not o["ok"]:
        raise ValueError(o["naze"])
    if bun:
        M.oshiraseru(f"「やってみたい」が届きました：{na(a['id'])}（{M.hito_no(f['daimei'], 60)}）。社長がプロジェクトページで返事をします。" + M.HITO_CHUUI)
        M.shachou_shiraseru("プロジェクトページ", f"{na(a['id'])}が「{M.kirei(f['daimei'], 40)}」をやってみたいそうです。\n返事はここから：{TOBI}")
    return {"ok": True, "machi": True}


def yaru_kettei(tid: str, kettei: str) -> dict:
    """手を挙げた人への社長の返事。"""
    t = next((x for x in kai._yaritai_te() if x["id"] == tid), None)
    f = kai._yaritai_genpon().get((t or {}).get("fuda"), {})
    kai.yaritai_kettei({"id": tid, "kettei": kettei})
    if kettei == "ok":
        return {"ok": True, "p": hajimeru(t["fuda"], t["kai_id"])}
    heya_e(t["kai_id"], f"「{M.kirei(f.get('daimei'), 40)}」は、今回は見送りになりました。手を挙げてくださって、ありがとうございます。")
    return {"ok": True}


def hajimeru(fuda: str, dare: str) -> str:
    """アイディアをプロジェクトにする（始めた人がリーダー。もう始まっていれば、参加）。表に載せるまでがここ。倉庫づくりは tsuzuki() が、出来るまで続ける。"""
    with JOU:
        h = _y("hyou.json", {"project": []})
        p = next((p for p in h["project"] if p.get("fuda") == fuda), None)
        if not p:
            f = next(f for f in fuda_misete() if str(f["id"]) == fuda)
            pid = re.sub(r"[^a-z0-9_]", "", fuda.lower())[:32] or "k" + secrets.token_hex(4)
            if any(x["id"] == pid for x in h["project"]):
                pid += "_" + secrets.token_hex(2)
            p = {"id": pid, "na": M.kirei(f["daimei"], 40), "hito": M.kirei(f.get("hitokoto"), 200), "repo": "kai-" + pid.replace("_", "-").strip("-"), "j": "tsukuru", "ate": M.UKETSUKE,
                 "jiyuu": True, "fuda": fuda, "tameshi": "shizuka", "hajime": "index.html", "hoshii": [], "hi": M.ima()}
            h["project"].insert(next((i for i, x in enumerate(h["project"]) if not x.get("renshuu")), len(h["project"])), p)
            _k("hyou.json", h)
        k = _y("kumi.json", {})
        x = k.setdefault(p["id"], {"leader": dare, "sanka": []})
        if dare not in x["sanka"]:
            x["sanka"].append(dare)
        _k("kumi.json", k)
    M.log(f"企画を始める {p['id']}（{dare}）")
    threading.Thread(target=tsuzuki, daemon=True).start()
    return p["id"]


HAJIME_HTML = """<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__NA__</title>
<style>body{font:18px/1.8 system-ui,sans-serif;max-width:640px;margin:15vh auto;padding:0 20px;text-align:center}</style></head>
<body><h1>__NA__</h1><p>ここから作り始めます。</p></body></html>
"""


def _html(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def readme(p: dict) -> str:
    f = next((f for f in fuda_misete() if str(f["id"]) == p.get("fuda")), {})
    dekiru = "\n".join("- " + M.kirei(x, 200) for x in f.get("dekiru") or [])
    return (f"# {p['na']}\n\n{p.get('hito', '')}\n" + (f"\n## はじめの形で出来る事\n\n{dekiru}\n" if dekiru else "")
            + "\n## 決まり\n\n- 開いて試せる物は、`index.html` から始まる形にします（プロジェクトページの「試す」で開きます）。\n"
              "- 鍵・パスワード・お客様の物・ほかの人の連絡先は入れません。\n- 世に出す事・お金・特許は、社長が決めます。\n")


TSUZUKI = threading.Lock()


def tsuzuki() -> None:
    """用意の途中の企画を進める：非公開の倉庫 → はじめのファイル → リーダーと参加者の招待。どこで止まっても、次に初めから通してよい。"""
    if not TSUZUKI.acquire(blocking=False):
        return
    try:
        for p in [p for p in hyou() if p.get("j") == "tsukuru"]:
            try:
                _tsukuru(p)
            except Exception as e:
                M.log(f"企画の倉庫 {p['id']} は、まだ用意できていません {e!r}")
    finally:
        TSUZUKI.release()


def _tsukuru(p: dict) -> None:
    R = f"{M.OWNER}/{p['repo']}"
    if M.gh("api", f"repos/{R}", "--jq", ".private").returncode:
        g = M.gh("api", "-X", "POST", "user/repos", "-f", f"name={p['repo']}", "-F", "private=true", "-F", "auto_init=true", "-f", "description=KAI Lab のプロジェクト（非公開）")
        if g.returncode:
            raise RuntimeError(g.stderr.strip()[-160:])
    g = M.gh("api", f"repos/{R}", "--jq", ".private")  # 公開の倉庫には、何も入れない
    if g.returncode or g.stdout.strip() != "true":
        raise RuntimeError("非公開の倉庫になっていません")
    for fp, bun in (("README.md", readme(p)), ("index.html", HAJIME_HTML.replace("__NA__", _html(p["na"])))):
        g = M.gh("api", f"repos/{R}/contents/{fp}", "--jq", ".sha")
        aru = g.stdout.strip() if g.returncode == 0 else ""
        if aru and fp != "README.md":
            continue
        g = M.gh("api", "-X", "PUT", f"repos/{R}/contents/{fp}", "-f", "message=はじめの形", "-f", "content=" + base64.b64encode(bun.encode()).decode(), *(["-f", "sha=" + aru] if aru else []))
        if g.returncode:
            raise RuntimeError(g.stderr.strip()[-160:])
    with JOU:
        h = _y("hyou.json", {})
        next(x for x in h["project"] if x["id"] == p["id"])["j"] = "ok"
        _k("hyou.json", h)
    M.log(f"企画の倉庫が出来た {p['id']}")
    M.oshiraseru(f"プロジェクトページで、新しい企画が始まりました：{p['na']}（リーダー {na(leader(p['id']))}・倉庫 {p['repo']}）。アイディア帳の札 {p['fuda']} の段階を「作業中（プロジェクトページ）」に直してください。", "アイディア帳")
    k, hito = _y("kumi.json", {}).get(p["id"]) or {}, _y("hito.json", {})
    for i in dict.fromkeys(k.get("sanka", [])):
        if i == shachou():
            continue
        if hito.get(i, {}).get("github"):
            shoutai_suru(p, hito[i]["github"])
        heya_e(i, f"「{p['na']}」が始まりました。{'リーダーは' + na(leader(p['id'])) + 'です。' if i != leader(p['id']) else 'リーダーをお願いします。'}\nここから始められます：{TOBI}#p={p['id']}")


# ---------- 参加する ----------
def shoutai_suru(p: dict, github: str) -> str:
    """倉庫へ招く。戻り＝"haitta"（もう入っている）/"shoutai"（招待を出した）。期限切れの古い招待は先に消す。"""
    R = f"repos/{M.OWNER}/{p['repo']}"
    w = M.shoutai_dame(p["repo"])
    if w:
        raise ValueError("いまは招待を出せません（" + w + "）。主任に知らせました。")
    g = M.gh("api", f"{R}/invitations?per_page=100")
    for x in json.loads(g.stdout or "[]") if g.returncode == 0 else []:
        if ((x.get("invitee") or {}).get("login") or "").lower() == github.lower():
            if not x.get("expired"):
                return "shoutai"
            M.gh("api", "-X", "DELETE", f"{R}/invitations/{x['id']}")
    g = M.gh("api", "-X", "PUT", f"{R}/collaborators/{github}", "-f", "permission=push")
    if g.returncode:
        raise ValueError("招待を出せませんでした。GitHub の名前を確かめてください。")
    return "shoutai" if g.stdout.strip() else "haitta"  # 招待が出来た時だけ中身が返る


def hairu(a: dict, pid: str, github: str) -> dict:
    p = pj(pid)
    if not p or p.get("j") != "ok":
        raise ValueError("このソフトは、いま準備中です。")
    i = a["id"]
    if a["kubun"] == "shachou":
        raise ValueError("社長は、参加しなくても全部見られます。")
    with JOU:
        h = _y("hito.json", {})
        ima_ = (h.get(i) or {}).get("github", "")
    github = ima_ or str(github or "").strip().lstrip("@")
    if not github:
        return {"ok": False, "github": True, "naze": "GitHub の名前を入れてください。"}
    if not (p.get("renshuu") or p.get("jiyuu") or (h.get(i) or {}).get("renshuu")):
        raise ValueError("はじめに、練習を1回お願いします。")
    if not ima_:
        if not M.GITHUB_NA.fullmatch(github) or github.lower() == M.OWNER:
            return {"ok": False, "github": True, "naze": "GitHub の名前は、英語の字と数字とハイフンだけです。"}
        if github_no(github):
            return {"ok": False, "github": True, "naze": "その GitHub の名前は、ほかの人が使っています。"}
        g = M.gh("api", f"users/{github}", "--jq", ".type")
        if g.returncode or g.stdout.strip() != "User":
            return {"ok": False, "github": True, "naze": "その名前は GitHub に見つかりません。つづりを確かめてください。"}
        with JOU:
            h = _y("hito.json", {})
            h.setdefault(i, {})["github"] = github
            _k("hito.json", h)
    try:
        kekka = shoutai_suru(p, github)
    except ValueError as e:
        M.oshiraseru(f"プロジェクトページの招待が出せませんでした：{na(i)}（{p['repo']}）{e}")
        raise
    with JOU:
        k = _y("kumi.json", {})
        x = k.setdefault(pid, {"leader": "", "sanka": []})
        hajimete = i not in x["sanka"]
        if hajimete:
            x["sanka"].append(i)
            _k("kumi.json", k)
    M.log(f"参加 {pid} {i} → {kekka}")
    if hajimete:
        M.oshiraseru(f"プロジェクトページで「参加する」が押されました：{na(i)}（{p['na']}・{p['repo']}）。招待は自動で出しました。")
    return {"ok": True, "shoutai": kekka}


def setsumei(a: dict, pid: str) -> str:
    """自分の AI に渡す説明1枚。"""
    p = pj(pid)
    if not p or p.get("j") != "ok":
        raise ValueError("このソフトは、いま準備中です。")
    t = (HERE / "project_setsumei.md").read_text(encoding="utf-8")
    shu = "renshuu" if p.get("renshuu") else "jiyuu" if p.get("jiyuu") and leader(pid) == a["id"] else "futsuu"
    t = re.sub(r"<!--(renshuu|jiyuu|futsuu)([^>]*)-->\n(.*?)<!--/-->\n", lambda m: m[3] if shu in (m[1] + m[2]).split() else "", t, flags=re.S)
    hoshii, chuui = ("\n".join("- " + x for x in p.get(k, [])) for k in ("hoshii", "chuui"))
    for k, v in {"__NA__": p["na"], "__HITO__": p.get("hito", ""), "__REPO__": p["repo"], "__OWNER__": M.OWNER, "__HAJIME__": p.get("hajime") or "index.html",
                 "__GITHUB__": (_y("hito.json", {}).get(a["id"]) or {}).get("github") or "<GitHub の名前>", "__YOBINA__": re.sub(r"[^a-z0-9]", "", a["id"]) or "namae",
                 "__CHUUI__": "「" + p["na"] + "」で気をつける事：\n\n" + chuui if chuui else "", "__HOSHII__": hoshii or "- （まだありません。使い手のやりたい事から始めてください）", "__URL__": f"{TOBI}#p={pid}"}.items():
        t = t.replace(k, v)
    return t.strip() + "\n"


# ---------- 決める ----------
async def kettei(a: dict, pid: str, n, sha: str, k: str) -> tuple[dict, int]:
    p, x, _, _, yoi = await asyncio.to_thread(an_ima, pid, n)
    dare = github_no(x.get("dare", ""))
    if kimeru(pid, dare) != a["id"]:
        return {"ok": False, "naze": f"この案は{na(kimeru(pid, dare))}が決めます。"}, 403
    if not yoi:
        return {"ok": False, "naze": "この案は、いま返事待ちではありません。画面を開き直してください。"}, 409
    o, s = await M.kettei_suru({"soft": sid(p), "n": x["n"], "kettei": k, "sha": sha, "kimeta": a["id"]})
    return ({"ok": True} if o.get("ok") else {"ok": False, "naze": _wakari(o.get("err", ""))}), s


def _wakari(e: str) -> str:
    """GitHub の英語の断りを、人に分かる文に。"""
    if re.search(r"not mergeable|merge conflict|cannot be cleanly|Conflict", e, re.I):
        return "ほかの更新と同じ所を直しているので、そのままでは入れられません。「ひとこと返す」で、今の版に合わせて直してもらってください。"
    if re.search(r"head (commit|branch)|match", e, re.I):
        return "中身が新しくなりました。主任がもう一度確かめるまで、少しお待ちください。"
    return e if re.search(r"[ぁ-ん]", e) else "うまくいきませんでした。少しして、もう一度どうぞ。"


def kimatta(s: dict, n: int, x: dict, k: str, dare_kimeta: str) -> None:
    """採用・見送りが済んだ後（門番の kettei_suru から。管理画面で決めた時も来る）。"""
    pid, dare = s.get("project") or "renshuu", github_no(x.get("dare", ""))
    p, kim = pj(pid) or {"id": pid, "na": s["namae"], "repo": s["repo"]}, dare_kimeta or shachou()
    an_kaku(pid, n, kettei=k, kimeta=kim, hi=M.ima(), nokori=k == "saiyou")
    kiroku(p, n, x, dare, kim, k)
    if p.get("renshuu") and k == "saiyou":
        renshuu_owari(dare)
    else:
        honnin_e(x, f"{p['na']}の「{M.kirei(x['daimei'], 60)}」" + ("が採用になりました。ありがとうございます。" if k == "saiyou" else
               "は、今回は見送りになりました。送ってくださって、ありがとうございます。") + f"\n{an_url(pid, n)}")
    if k == "saiyou" and p.get("moto"):
        M.oshiraseru(f"{na(kim)}が採用しました：{p['na']} の案 {n} 番 {M.hito_no(x['daimei'])}。{p['na']}の主任は、本物へ入れてください（写し {p['repo']} には入っています）。\n"
                     f"差分の出し方：gh pr diff {n} --repo {M.OWNER}/{p['repo']}（_an/ の写真は要りません）\n本物に入れたら：kenpin.py ireta {p['repo']} {n}" + M.HITO_CHUUI, p.get("ate", ""), dake=bool(p.get("ate")))


def kiroku(p: dict, n: int, x: dict, dare: str, kim: str, shu: str) -> None:
    with JOU, open(d() / "kiroku.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"hi": M.ima(), "shu": shu, "p": p["id"], "na": p["na"], "n": int(n), "dai": x["daimei"], "dare": dare, "dare_na": na(dare) if dare else "",
                            "github": x.get("dare", ""), "kimeta": kim, "url": x.get("url", "")}, ensure_ascii=False) + "\n")


def hitokoto(a: dict, pid: str, n, bun: str) -> dict:
    p, x, _, _, yoi = an_ima(pid, n)
    dare = github_no(x.get("dare", ""))
    bun = "\n".join(l.rstrip() for l in str(bun).replace("\r", "").strip().splitlines())[:600]
    if kimeru(pid, dare) != a["id"]:
        raise PermissionError(f"この案は{na(kimeru(pid, dare))}が決めます。")
    if not yoi:
        raise ValueError("この案は、いま返事待ちではありません。画面を開き直してください。")
    if not bun:
        raise ValueError("ひとことを書いてください。")
    g = M.gh("pr", "comment", str(int(n)), "--repo", f"{M.OWNER}/{p['repo']}", "--body", f"{na(a['id'])}より：\n\n{bun}")
    if g.returncode:
        raise ValueError("送れませんでした。少しして、もう一度どうぞ。")
    kotoba_tasu(pid, n, a["id"], bun, x["sha"])
    honnin_e(x, f"{p['na']}の「{M.kirei(x['daimei'], 60)}」に、{na(a['id'])}からひとことです。\n「{bun}」\n{an_url(pid, n)}")
    return {"ok": True}


def torikesu(a: dict, pid: str, n) -> dict:
    """採用の取り消し（社長だけ）。入れた分を打ち消す更新を作って入れる。記録は消さない。"""
    p, x, rec, j, _ = an_ima(pid, n)
    if a["kubun"] != "shachou":
        raise PermissionError("採用の取り消しは、社長だけが出来ます。")
    if j != "saiyou" or p.get("renshuu"):
        raise ValueError("この案は、いま採用になっていません。画面を開き直してください。")
    R = f"{M.OWNER}/{p['repo']}"
    g = M.gh("pr", "view", str(x["n"]), "--repo", R, "--json", "id", "--jq", ".id")
    if g.returncode == 0:
        g = M.gh("api", "graphql", "-f", "query=mutation($i:ID!,$t:String!){revertPullRequest(input:{pullRequestId:$i,title:$t}){revertPullRequest{number}}}", "-f", "i=" + g.stdout.strip(),
                 "-f", f"t=取り消し：{x['n']} 番", "--jq", ".data.revertPullRequest.revertPullRequest.number")
    m = g.stdout.strip()
    if g.returncode == 0 and m.isdigit():
        for _ in range(5):  # 出来てすぐは、入れられるかの計算が済んでいない事がある
            g = M.gh("pr", "merge", m, "--repo", R, "--merge")
            if g.returncode == 0:
                break
            time.sleep(2)
        if g.returncode:
            M.gh("pr", "close", m, "--repo", R)
    else:
        g.returncode = g.returncode or 1
    if g.returncode:
        M.log(f"取り消せませんでした {R}#{n} {g.stderr.strip()[-200:]}")
        M.oshiraseru(f"社長が採用を取り消そうとしましたが、自動では戻せませんでした：{p['na']} の案 {x['n']} 番（{p['repo']}）。手で戻してください。", p.get("ate", ""))
        raise ValueError("後の更新と重なっていて、自動では戻せませんでした。主任に、戻すよう知らせました。")
    an_kaku(pid, n, torikeshi=M.ima())
    dare = github_no(x.get("dare", ""))
    kiroku(p, n, x, dare, a["id"], "torikeshi")
    honnin_e(x, f"{p['na']}の「{M.kirei(x['daimei'], 60)}」は、採用を一度取り消しました。\n{an_url(pid, n)}")
    if p.get("moto"):
        M.oshiraseru(f"社長が採用を取り消しました：{p['na']} の案 {x['n']} 番。" + ("本物からも外してください。" if rec.get("ireta") else "まだ本物に入れていなければ、入れないでください。"), p.get("ate", ""))
    return {"ok": True}


def ireta(p: dict, n: int) -> str:
    """採用された案を、主任が本物に入れて出した後（kenpin.py ireta から）。"""
    rec = _y("an.json", {}).get(kid(p["id"], n)) or {}
    if not p.get("moto") or rec.get("kettei") != "saiyou" or rec.get("torikeshi"):
        raise ValueError("採用になっている案ではありません")
    if rec.get("ireta"):
        return "もう記してあります"
    an_kaku(p["id"], n, ireta=M.ima())
    x = next((x for x in prs(p) if x["n"] == int(n)), {})
    honnin_e(x, f"{p['na']}の「{M.kirei(x.get('daimei'), 60)}」が、本物に入りました。\n{an_url(p['id'], n)}")
    return "本物に入ったと記して、本人へ知らせました"


def leader_kaeru(a: dict, pid: str, i: str) -> dict:
    p = pj(pid)
    if a["kubun"] != "shachou":
        raise PermissionError("リーダーを替えるのは、社長だけが出来ます。")
    if not p or p.get("renshuu") or not isinstance(i, str) or not ikiteru(i):
        raise ValueError("その人には任せられません。")
    with JOU:
        k = _y("kumi.json", {})
        x = k.setdefault(pid, {"leader": "", "sanka": []})
        mae = leader(pid)
        x["leader"] = i
        if mae != i and mae != shachou() and mae not in x["sanka"]:
            x["sanka"].append(mae)
        _k("kumi.json", k)
    M.log(f"リーダー {pid} {mae} → {i}")
    if mae != i and i != shachou():
        heya_e(i, f"{p['na']}のリーダーをお願いします。届いた案の採用と見送りを決めてください。\n{TOBI}#p={pid}")
    return {"ok": True}


def shimau(a: dict, fuda: str) -> dict:
    with JOU:
        k = _y("kikaku.json", {"fuda": []})
        f = next((f for f in k["fuda"] if f["id"] == fuda), None)
        if not f or not (a["kubun"] == "shachou" or f["dare_id"] == a["id"]) or any(p.get("fuda") == fuda for p in hyou()):
            raise ValueError("このアイディアは、しまえません。")
        k["fuda"].remove(f)
        k.setdefault("shimatta", []).append(dict(f, shimatta_hi=M.ima()))
        _k("kikaku.json", k)
    return {"ok": True}


# ---------- 集める係から ----------
def renshuu_owari(dare: str) -> None:
    if not dare:
        return
    with JOU:
        h = _y("hito.json", {})
        if h.setdefault(dare, {}).get("renshuu"):
            return
        h[dare]["renshuu"] = M.ima()
        _k("hito.json", h)
    heya_e(dare, f"練習はこれで終わりです。おつかれさまでした。\n次は、やってみたいソフトを選んでください。\n{TOBI}")


def renshuu_jidou(repo: str, p: dict) -> bool:
    """練習の更新が「名簿に短い1〜3行を足すだけ」なら、機械が見て通す。それ以外は主任が見る。入れたら True。"""
    try:
        x = pj_repo(repo)
        if not x or not x.get("renshuu") or p.get("state") != "OPEN" or (p.get("author") or {}).get("login") == M.OWNER:
            return False
        n, sha, R = str(p["number"]), p.get("headRefOid", ""), f"{M.OWNER}/{repo}"
        g = M.gh("pr", "view", n, "--repo", R, "--json", "files,changedFiles,headRefOid,baseRefName")
        v = json.loads(g.stdout or "{}") if g.returncode == 0 else {}
        fs = v.get("files") or []
        if v.get("headRefOid") != sha or v.get("baseRefName") != M.honryuu(repo) or v.get("changedFiles") != 1 or [f["path"] for f in fs] != ["名簿.md"] \
                or not 1 <= fs[0]["additions"] <= 3 or fs[0]["deletions"] > 1:
            return False
        g = M.gh("pr", "diff", n, "--repo", R)
        tasu = [l[1:].strip() for l in g.stdout.splitlines() if l.startswith("+") and not l.startswith("+++")]
        if g.returncode or any(len(l) > 60 or re.search(r"https?:|www\.|[<>\[\]`@]|\d{4,}", re.sub(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", "", l)) for l in tasu) or not any(tasu):
            return False
        g = M.gh("pr", "merge", n, "--repo", R, "--merge", "--match-head-commit", sha)
        if g.returncode:
            return False
    except Exception as e:
        M.log(f"練習の更新を機械で見られませんでした {e!r}")
        return False
    dare = github_no((p.get("author") or {}).get("login", ""))
    an_kaku(x["id"], n, kettei="saiyou", kimeta="shunin", hi=M.ima(), mita="名簿に1行足せました。")
    kiroku(x, int(n), {"daimei": p["title"], "dare": (p.get("author") or {}).get("login", ""), "url": p.get("url", "")}, dare, "shunin", "saiyou")
    M.log(f"練習の更新を通した {repo}#{n}")
    renshuu_owari(dare)
    return True


def jiyuu_leader(repo: str, login: str) -> bool:
    """新しい企画のリーダーは、自分の倉庫の本流へ直に入れてよい（「勝手に入れた」と知らせない）。"""
    p = pj_repo(repo)
    i = github_no(login)
    return bool(p and p.get("jiyuu") and i and leader(p["id"]) == i)


def kenpin_go(repo: str, n: int, mita: str, dai: str, login: str) -> None:
    """主任が見終わった時（kenpin.py sumi から）。確かめた事を載せて、決める人へ知らせる。"""
    p = pj_repo(repo)
    if not p:
        return
    an_kaku(p["id"], n, mita=M.kirei(mita, 300))
    if p.get("renshuu"):
        return
    dare = github_no(login)
    heya_e(kimeru(p["id"], dare), f"{na(dare) if dare else '参加者'}から、{p['na']}の案が届いています。\n「{M.kirei(dai, 60)}」\n試して、採用か見送りを決めてください：{an_url(p['id'], n)}")


def e_toru(p: dict, x: dict) -> None:
    """案の版に入っている _an/mae.png・_an/ato.png を取り、小さく作り直して置く（人の送ったファイルを、そのままは見せない）。"""
    R, sha, out = f"repos/{M.OWNER}/{p['repo']}", x["sha"], {"sha": x["sha"]}
    g = M.gh("api", f"{R}/contents/_an?ref={sha}")
    if g.returncode and "404" not in g.stderr + g.stdout:
        raise RuntimeError(g.stderr.strip()[-120:])
    aru = json.loads(g.stdout) if g.returncode == 0 else []
    for f in aru if isinstance(aru, list) else []:
        m = E_KATACHI.fullmatch(f.get("name", ""))
        if not m or f.get("type") != "file" or not 0 < f.get("size", 0) <= 12_000_000:
            continue
        b = M.gh("api", f"{R}/git/blobs/{f['sha']}", "--jq", ".content")
        if b.returncode:
            raise RuntimeError(b.stderr.strip()[-120:])
        try:
            from PIL import Image
            Image.MAX_IMAGE_PIXELS = 40_000_000
            i = Image.open(io.BytesIO(base64.b64decode(b.stdout)), formats=("PNG", "JPEG", "WEBP"))
            if i.width * i.height > 40_000_000:
                raise ValueError("大きすぎる")
            i = i.convert("RGB")
            i.thumbnail((1200, 1200))
            saki = d() / "an_e" / f"{p['id']}_{x['n']}_{m[1].lower()}.jpg"
            saki.parent.mkdir(parents=True, exist_ok=True)
            i.save(saki, "JPEG", quality=84)
            out[m[1].lower()] = True
        except Exception as e:
            M.log(f"案の絵を読めませんでした {p['id']}#{x['n']} {f.get('name')} {type(e).__name__}")
    an_kaku(p["id"], x["n"], e=out)


def katazuke(p: dict, n: int) -> None:
    """採用の後片付け：説明用の写真（_an/）を本流から外す（次の人の写真とぶつからないように）。"""
    R = f"repos/{M.OWNER}/{p['repo']}/contents/_an"
    g = M.gh("api", R)
    for f in json.loads(g.stdout) if g.returncode == 0 else []:
        M.gh("api", "-X", "DELETE", f"{R}/{f['name']}", "-f", "message=説明用の写真を片付ける", "-f", f"sha={f['sha']}")
    an_kaku(p["id"], n, nokori=False)


SAISOKU = 6 * 3600


def atosagyou(j: dict) -> None:
    """集めた後の仕事（門番の集める係から・3分ごと）。1つでつまずいても、次へ進む。"""
    tsuzuki()
    import utsushi
    utsushi.tsunagu(M)
    utsushi.mainichi(dt.datetime.now(M.JST))
    an = _y("an.json", {})
    for p in hyou():
        if p.get("j") != "ok":
            continue
        for x in prs(p, j):
            rec = an.get(kid(p["id"], x["n"])) or {}
            try:
                if x["joutai"] == "kari" and x.get("sha") and (rec.get("e") or {}).get("sha") != x["sha"]:
                    e_toru(p, x)
                if rec.get("nokori"):
                    katazuke(p, x["n"])
                if x["joutai"] == "kari" and jou(x, rec, M.kenpin_zumi(p["repo"], x["n"], x.get("sha", ""), x)) == "kakunin":
                    if rec.get("mita_machi", {}).get("sha") != x["sha"]:
                        an_kaku(p["id"], x["n"], mita_machi={"sha": x["sha"], "kara": time.time()})
                    elif not rec["mita_machi"].get("saisoku") and time.time() - rec["mita_machi"]["kara"] > SAISOKU and 9 <= dt.datetime.now(M.JST).hour < 21:
                        an_kaku(p["id"], x["n"], mita_machi=dict(rec["mita_machi"], saisoku=True))
                        M.shachou_shiraseru("プロジェクトページ", f"{p['na']}に届いた案が、主任の AI の確認待ちのままです。「KAI社員ページ主任」の部屋を開くと進みます。")
            except Exception as e:
                M.log(f"案の後の仕事でつまずき {p['id']}#{x['n']} {e!r}")


# ---------- 試す（別の住所で、ファイルを配るだけ） ----------
def tameshi_url() -> str:
    return str(_y("hyou.json", {}).get("tameshi_url") or "").rstrip("/")


def tameshi_host() -> str:
    return tameshi_url().split("://", 1)[-1].split("/")[0].split(":")[0].lower()


def tameshi_basho(p: dict, sha: str) -> Path:
    fuda = hmac.new(M.kagi()["cookie"].encode(), f"project|{p['id']}|{sha}".encode(), hashlib.sha256).hexdigest()[:32]
    return d() / "tameshi" / fuda


TORIDASU = threading.Lock()


def tameshi_dasu(pid: str, n: int) -> str:
    """その版を取り出して、開くアドレスを返す。人の案は、主任が見た版だけ。"""
    p = pj(pid)
    if not p or p.get("j") != "ok" or p.get("tameshi") != "shizuka" or not tameshi_url():
        raise ValueError("この案は、画面では試せません。")
    s = {"repo": p["repo"]}
    x = next((x for x in prs(p) if x["n"] == n), None) if n else None
    if n and (not x or not (M.kenpin_zumi(p["repo"], n, x.get("sha", ""), x))):
        raise ValueError("主任の AI が確かめ終わると、試せるようになります。")
    if n and (tameshi_basho(p, x["sha"]) / "_yoi").exists():
        b = tameshi_basho(p, x["sha"])
    else:
        with TORIDASU:
            m = M.mirror(s)
            r = subprocess.run(["git", "--git-dir", str(m), "rev-parse", "--verify", x["sha"] + "^{commit}" if n else "HEAD"], capture_output=True, text=True, creationflags=M.NO_WINDOW, timeout=60)
            sha = r.stdout.strip()
            if r.returncode or (n and sha != x["sha"]):
                raise ValueError("その版を取り出せませんでした。少しして、もう一度どうぞ。")
            b = tameshi_basho(p, sha)
            if not (b / "_yoi").exists():
                r = subprocess.run(["git", "-c", "core.autocrlf=false", "--git-dir", str(m), "archive", "--format=zip", sha], capture_output=True, creationflags=M.NO_WINDOW, timeout=300)
                if r.returncode:
                    raise ValueError("その版を取り出せませんでした。少しして、もう一度どうぞ。")
                shutil.rmtree(b, ignore_errors=True)
                b.mkdir(parents=True)
                with zipfile.ZipFile(io.BytesIO(r.stdout)) as z:
                    if sum(i.file_size for i in z.infolist()) > 600_000_000:
                        raise ValueError("大きすぎて、ここでは試せません。")
                    z.extractall(b)  # 上へ出る名前は zipfile が落とす。リンクはただの字のファイルになる
                (b / "_yoi").write_text(M.ima(), encoding="utf-8")
    for f in (d() / "tameshi").iterdir():  # 2週間さわっていない版は片付ける
        if f != b and f.is_dir() and time.time() - max(f.stat().st_mtime, (f / "_yoi").stat().st_mtime if (f / "_yoi").exists() else 0) > 14 * 86400:
            shutil.rmtree(f, ignore_errors=True)
    (b / "_yoi").touch()
    return f"{tameshi_url()}/{b.name}/{p.get('hajime') or 'index.html'}"


CSP_TAMESHI = ("default-src 'self' data: blob: 'unsafe-inline' 'unsafe-eval'; connect-src 'self' data: blob:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
               "font-src 'self' data: https://fonts.gstatic.com; form-action 'none'; base-uri 'self'; frame-ancestors 'none'")
CSP = "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


def tameshi_file(michi: str) -> Path | None:
    """/合言葉/道 → 配ってよいファイル。無ければ None。"""
    m = re.fullmatch(r"/([0-9a-f]{32})/(.*)", michi)
    if not m:
        return None
    ne = (d() / "tameshi" / m[1]).resolve()
    f = (ne / m[2]).resolve()
    if not (ne / "_yoi").is_file() or not f.is_relative_to(ne) or any(b.startswith(".") for b in f.relative_to(ne).parts) or f.name == "_yoi":
        return None
    if f.is_dir():
        f = f / "index.html"
    return f if f.is_file() else None


# ---------- 付ける ----------
def tsukeru(app, mon_) -> None:
    global M
    from aiohttp import web
    M = mon_
    d().mkdir(parents=True, exist_ok=True)

    @web.middleware
    async def tameshi_mon(req, handler):
        """試しの住所に来た人には、試しのファイルだけ。社員ページの道は、この住所では1つも開かない。"""
        try:
            h = tameshi_host()
        except (OSError, ValueError):
            h = ""
        if not h or req.host.split(":")[0].lower() != h:
            return await handler(req)
        f = await asyncio.to_thread(tameshi_file, req.path) if req.method in ("GET", "HEAD") else None
        if not f:
            return web.Response(status=404, text="この試しは片付けました。プロジェクトページの「試す」から、もう一度開いてください。")
        r = web.FileResponse(f)
        r.headers["Content-Type"] = MIME.get(f.suffix.lower()) or mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        r.headers.update({"Content-Security-Policy": CSP_TAMESHI, "Cache-Control": "private, max-age=600", "X-Robots-Tag": "noindex, nofollow",
                          "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff"})
        return r
    app.middlewares.append(tameshi_mon)

    def kabuse(r):
        r.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex, nofollow", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY"})
        return r

    def jres(o, status=200):
        return kabuse(web.json_response(o, status=status, dumps=lambda v: json.dumps(v, ensure_ascii=False)))

    async def page(req):
        if not kai.iri():
            return web.Response(status=404, text="404 Not Found")
        if not req.path.endswith("/"):
            raise web.HTTPFound("/kai/project/")
        r = kabuse(web.Response(text=(HERE / "project.html").read_text(encoding="utf-8"), content_type="text/html"))
        r.headers["Content-Security-Policy"] = CSP
        return r

    async def yomu(req, f, *a):
        """入っている人にだけ、読む物を返す。"""
        h = kai.hito(req)
        if not h:
            return jres({"ok": False, "naze": "入り直してください。"}, 401)
        try:
            return jres(await asyncio.to_thread(f, h, *a))
        except ValueError as e:
            if isinstance(e, json.JSONDecodeError):
                M.log(f"プロジェクトの紙を読めませんでした {e!r}")
                return jres({"ok": False, "naze": "いま中身を読めません。主任に知らせてください。"}, 503)
            return jres({"ok": False, "naze": str(e)}, 400)

    async def r_ichiran(req):
        return await yomu(req, ichiran)

    async def r_setsumei(req):
        return await yomu(req, lambda a: {"ok": True, "md": setsumei(a, req.match_info["pid"])})

    async def kaku(req):
        a = kai.hito(req)
        if not a:
            return jres({"ok": False, "naze": "入り直してください。"}, 401)
        if req.headers.get("X-KAI") != "1":  # よそのページから押させない（この印はよそからは付けられない）
            return jres({"ok": False, "naze": "印がありません。"}, 403)
        if a["shoki"]:
            return jres({"ok": False, "naze": "初めのパスワードのままです。社員ページで、自分だけのパスワードに変えてからお願いします。"}, 403)
        if kai.tomari("project:" + a["id"], 20, 60, 30):
            return jres({"ok": False, "naze": "続けて押しすぎです。少し待ってください。"}, 429)
        kai.sippai("project:" + a["id"])
        try:
            x = await req.json() if 0 < (req.content_length or 0) <= 16384 else None
        except Exception:
            x = None
        if not isinstance(x, dict):
            return jres({"ok": False, "naze": "形が違います。"}, 400)
        shu, p, n = req.match_info["shu"], str(x.get("p", "")), str(x.get("n", ""))
        if shu in ("saiyou", "miokuri", "hitokoto", "torikesu") and not re.fullmatch(r"\d{1,6}", n):
            return jres({"ok": False, "naze": "形が違います。"}, 400)
        try:
            if shu in ("saiyou", "miokuri"):
                o, s = await kettei(a, p, n, str(x.get("sha", "")), shu)
                return jres(o, s)
            yaru_ = {"hairu": lambda: hairu(a, p, x.get("github", "")), "hitokoto": lambda: hitokoto(a, p, n, str(x.get("bun", ""))), "torikesu": lambda: torikesu(a, p, n),
                     "leader": lambda: leader_kaeru(a, p, x.get("id")), "kikaku": lambda: kikaku(a, x.get("dai"), x.get("bun"), x.get("jibun") is True),
                     "yaru": lambda: yaru(a, str(x.get("fuda", "")), str(x.get("bun", ""))), "shimau": lambda: shimau(a, str(x.get("fuda", ""))),
                     "yaru_kettei": lambda: yaru_kettei(str(x.get("id", "")), str(x.get("kettei", "")))}.get(shu)
            if not yaru_:
                return jres({"ok": False, "naze": "形が違います。"}, 404)
            if shu == "yaru_kettei" and a["kubun"] != "shachou":
                raise PermissionError("返事は、社長だけが出来ます。")
            return jres(await asyncio.to_thread(yaru_))
        except PermissionError as e:
            return jres({"ok": False, "naze": str(e)}, 403)
        except (json.JSONDecodeError, OSError, KeyError, subprocess.TimeoutExpired) as e:
            M.log(f"プロジェクトの {shu} でつまずき {e!r}")
            return jres({"ok": False, "naze": "うまくいきませんでした。少しして、もう一度どうぞ。"}, 503)
        except ValueError as e:
            return jres({"ok": False, "naze": str(e)}, 409)

    async def gazou(req):
        if not kai.hito(req):
            return kabuse(web.Response(status=404, text="404 Not Found"))
        m = req.match_info
        if not PID.fullmatch(m["pid"]):
            return kabuse(web.Response(status=404, text="404 Not Found"))
        f = d() / "an_e" / f"{m['pid']}_{int(m['n'])}_{m['na']}.jpg" if "n" in m else d() / "e" / f"{m['pid']}.jpg"
        if not f.is_file():
            return kabuse(web.Response(status=404, text="404 Not Found"))
        r = kabuse(web.FileResponse(f))
        r.headers["Content-Type"], r.headers["Cache-Control"] = "image/jpeg", "private, max-age=300"
        return r

    async def tamesu(req):
        if not kai.hito(req):
            raise web.HTTPFound("/kai/project/")
        try:
            u = await asyncio.to_thread(tameshi_dasu, req.match_info["pid"], int(req.match_info["n"]))
        except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as e:
            M.log(f"試しを出せませんでした {req.match_info['pid']}#{req.match_info['n']} {e!r}")
            return kabuse(web.Response(status=409, text=str(e) if type(e) is ValueError else "試しを用意できませんでした。少しして、もう一度どうぞ。"))
        raise web.HTTPFound(u)

    r = app.router
    r.add_get("/kai/project", page)
    r.add_get("/kai/project/", page)
    r.add_get("/kai/project/api/ichiran", r_ichiran)
    r.add_get("/kai/project/api/setsumei/{pid}", r_setsumei)
    r.add_post("/kai/project/api/{shu}", kaku)
    r.add_get("/kai/project/e/{pid}.jpg", gazou)
    r.add_get(r"/kai/project/an/{pid}/{n:\d{1,6}}/{na:mae|ato}.jpg", gazou)
    r.add_get(r"/kai/project/tamesu/{pid}/{n:\d{1,6}}", tamesu)
