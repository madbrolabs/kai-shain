"""アドオン：プロジェクトページ（参加する人・リーダー・社長が同じ1枚を使う。2026-12-28 社長「この形で作って」）。kai.py（ID とパスワードの入口）の中に付ける。

流れ：好きなソフトを選ぶ →「参加する」→ 説明1枚を自分の AI に渡す → AI が「こう変えてみました」（仮の更新＝PR）を出す
      → 主任の AI が中身を読んで確かめる（kenpin.py）→ リーダーが試して、採用・見送り・ひとこと → 本人の LINE の部屋へ弁天が知らせる。
はじめに練習（自分の名簿の1枚を足す）を1回。形が合えば機械が見て通す。アイディアに「やってみたい」と手を挙げて OK が出ると、空の倉庫とページが出来る。

道（どれも ID で入っている人だけ・書く口は印 X-KAI が要る）：
  /kai/project/                       … 頁（project.html）
  /kai/project/api/ichiran            … その人に見せる全部
  /kai/project/api/setsumei/{pid}     … 自分の AI に渡す説明
  /kai/project/api/rireki/{pid}       … 更新の歴の全部（一覧には新しい5件だけ入る。rireki.py）
  /kai/project/api/{shu}（POST）      … hairu na_kettei saiyou miokuri hitokoto torikesu leader kikaku yaru yaru_kettei shimau
  /kai/project/e/{pid}.jpg ・ /kai/project/an/{pid}/{n}/{mae|ato}.jpg … 絵
  /kai/project/tamesu/{pid}/{n}       … 試す（n=0 は今の版）。別の住所（hyou.json の tameshi_url）へ飛ばす
試しの別の住所：人が作った画面を社員ページと同じ住所で動かすと、見た人（社長）の入った状態で何でも出来てしまう。だから別の住所で、
  ファイルを配るだけ（プログラムは動かさない）・外への送信は止める（CSP）。主任が見た版だけ。

置き場（内緒の場所/project/）：
  hyou.json   … ソフトの表 {"tameshi_url","project":[{id,na,hito,repo,j,ate,hoshii,tameshi,hajime,fuda,renshuu,jiyuu,moto}]}
                koukai＝公開先の倉庫 {"repo","eda"}（変わったら、すぐ写し直す）。e_moto＝表紙の絵の、会社のサイトでの住所（hyoushi.py）。anken＝仕事の歴での案件の名前
                j＝ok（参加できる）/ junbi（準備中）/ tsukuru（新しい企画の倉庫を用意している途中。出来るまで集める係が続ける）
                moto＝本物の倉庫と、写しに入れる物（utsushi.py が使う）。hoshii＝ほしい案・chuui＝AI に伝える気をつける事。jiyuu＝新しい企画（本物はこの倉庫。リーダーは直に入れてよい）
  kumi.json   … {pid:{"leader":ID,"sanka":[ID],"yobu":{ID:知らせの種類}（これから招く人）,"hazushita":[ID]（社長が外した人）}}
  hito.json   … {ID:{"github","mada":本人が入れたまま社長がまだ確かめていない,"chigau":社長が違うと言った,"renshuu":練習が済んだ時刻}}
  an.json     … {"pid#番号":{mita,kotoba,kettei,kimeta,hi,torikeshi,ireta,e,oshita（決めを GitHub へ伝える前の控え）}}   kikaku.json … 頁から足したアイディア（形はアイディア帳の札と同じ）
  honryuu.json … {倉庫:{"t","id"：ここまで見た,"shiraseta"}}  本流に、採用を通らずに入った物の見張り
                （hyou.json の kakusu＝アイディアの並びに出さない札の id）
  rireki.json … 更新の歴（rireki.py）
  kiroku.jsonl … だれの案が、いつ、だれの決めで採用されたか（足すだけ・消さない）
決める人：そのソフトのリーダー。リーダー本人の案は社長。採用の取り消しとリーダーを替えるのは社長だけ。
GitHub の名前は本人が入れ、社長が「合っている」を押すまでは練習の倉庫にしか招かない（打ち間違い・乗っ取りで、中身がよその人へ渡らないように）。
採用で入るのは「参加用の写し」（新しい企画は、その倉庫）だけ。本物へは主任が入れ、kenpin.py ireta で記す。公開・お金・特許は、この頁では何も起きない。
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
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
import unicodedata
import zipfile
from pathlib import Path
from urllib.parse import quote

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
        return json.loads(M.yomu(d() / na))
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


def todokanai(dare: str, hon: str) -> None:
    """LINE の部屋の登録が無くて届かなかった知らせ。黙って消さず、頼み帳へ。"""
    M.oshiraseru(f"{dare}に LINE が届いていません（部屋の登録がありません）。送るはずだった文：{M.hito_no(hon, 600)}" + M.HITO_CHUUI)


def heya_e(i: str, hon: str) -> bool:
    """その人へ知らせる。社長は1対1の LINE、ほかの人は登録してある LINE の部屋。戻り＝届いたか。"""
    if i == shachou():
        M.shachou_shiraseru("プロジェクトページ", hon)
        return True
    g = (_y("hito.json", {}).get(i) or {}).get("github", "")
    kekka = M.heya_shiraseru(g, hon) if g else ""
    if not kekka:
        todokanai(na(i), hon)
    return kekka == "ok"


def honnin_e(x: dict, hon: str) -> None:
    """案を出した本人へ。ID とまだ結んでいない人でも、LINE の部屋の登録があれば届く。"""
    i = github_no(x.get("dare", ""))
    if i:
        heya_e(i, f"{na(i)}、{hon}")
    elif x.get("dare") and not M.heya_shiraseru(x["dare"], hon):
        todokanai(M.hito_no(x["dare"], 40), hon)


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


TOOSU: set = set()  # いま GitHub へ伝えている最中の案（二重に決めない・拾い直しと重ならない）


def toosu(repo: str, n: int, k: str, kimeta: str, sha: str) -> str:
    """決めを GitHub へ伝える前に：もう決まっていれば、わけを返す。決まっていなければ「押した」と控える（途中で止まっても、次に集める時に続きが出来る）。"""
    p = pj_repo(repo)
    i = kid(p["id"], n)
    with JOU:
        rec = _y("an.json", {}).get(i) or {}
        if i in TOOSU or rec.get("kettei"):
            return "この案は、もう決まっています。画面を開き直してください。"
        o = rec.get("oshita") or {}
        if o and o["k"] != k and o["hi"] >= M.rj(M.JOUTAI, {}).get("tsukutta", ""):  # 前に押した分が GitHub で済んだか、まだ集め直していない
            return "前に押した分を確かめています。3分ほどして、画面を開き直してください。"
        TOOSU.add(i)
        try:
            an_kaku(p["id"], n, oshita={"k": k, "kimeta": kimeta or shachou(), "sha": sha, "hi": M.ima()})
        except BaseException:
            TOOSU.discard(i)
            raise
    return ""


def tooshita(repo: str, n: int, dame: bool) -> None:
    """伝え終わった。dame＝門番が GitHub へ伝える前に断ったので、控えを消す。GitHub のエラーでは消さない（中では済んでいる事があり、次に集めた時に続きをする）。"""
    p = pj_repo(repo)
    try:
        if dame:
            an_kaku(p["id"], n, oshita=None)
    finally:
        TOOSU.discard(kid(p["id"], n))


def tsutawatta(x: dict, rec: dict) -> str:
    """決めを押したが、控えが途中で止まった案で、GitHub では済んでいる時の決め（saiyou / miokuri）。本人が自分で入れた・別の版が入った物は違う。"""
    o = rec.get("oshita") or {}
    return o["k"] if o and o["k"] == x["joutai"] and (o["k"] == "miokuri" or o["sha"] == x.get("sha") and x.get("ireta_hito") in (None, "", M.OWNER)) else ""


def jou(p: dict, x: dict, rec: dict, zumi: bool) -> str:
    """案の今：kakunin（主任が見ている）machi（返事待ち）naoshi（直しの途中）saiyou miokuri torikeshi
    torisage（だれも決めていないのに閉じた＝本人の取り下げ）soto（だれも決めていないのに、本人が本流へ入れた・ほかの案と一緒に入った）"""
    if rec.get("torikeshi"):
        return "torikeshi"
    if rec.get("kettei"):
        return rec["kettei"]
    if x["joutai"] != "kari":
        if tsutawatta(x, rec):
            return x["joutai"]
        if x["joutai"] == "miokuri":
            return "torisage"
        ireta_ = x.get("ireta_hito")
        if ireta_ in (None, "", M.OWNER):  # 見ていない版が会社の手で入った＝枝がつながった別の案の採用で、一緒に入った
            return "saiyou" if zumi else "soto"
        return "saiyou" if jiyuu_leader(p["repo"], ireta_) else "soto"
    if (rec.get("kotoba") or [{}])[-1].get("sha") == x.get("sha"):
        return "naoshi"
    return "machi" if zumi else "kakunin"


def ima_no(p: dict, x: dict, rec: dict) -> tuple[str, bool]:
    """（案の今, 決めてよいか）。決めてよいのは、いまの版を主任が見終わっている時だけ（ひとことの後でも、決めてよい）。"""
    zumi = M.kenpin_zumi(p["repo"], x["n"], x.get("sha", ""), x)
    j = jou(p, x, rec, zumi)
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
            "issho": j == "soto" and x.get("ireta_hito") == M.OWNER, "modoshi": j == "saiyou" and bool(rec.get("modoshi")),
            "torikesu": a["kubun"] == "shachou" and j == "saiyou" and not p.get("renshuu") and not rec.get("modoshi")}


# ---------- 見せる物 ----------
def reki():
    """更新の歴の部品（rireki.py）。"""
    import rireki
    rireki.tsunagu(M)
    return rireki


def e_ban(pid: str) -> int:
    """表紙の絵の版（新しい絵に替わったら、見ている人の画面でも替わるように）。無ければ 0。"""
    try:
        return int((d() / "e" / f"{pid}.jpg").stat().st_mtime)
    except OSError:
        return 0


def rireki_zenbu(pid: str) -> dict:
    p = pj(pid)
    if not p:
        raise ValueError("見つかりません。")
    return {"ok": True, "reki": reki().miseru(p)}


def ichiran(a: dict) -> dict:
    boku, sh = a["id"], a["kubun"] == "shachou"
    j, kumi, hito, an = M.rj(M.JOUTAI, {}), _y("kumi.json", {}), _y("hito.json", {}), _y("an.json", {})
    ore = hito.get(boku) or {}
    shoutai = {(s["repo"], s["github"].lower()): s for s in j.get("shoutai", [])}
    ps, ans, R = [], [], reki()
    for p in hyou():
        xs = prs(p, j) if p.get("j") == "ok" else []
        try:
            rk = R.miseru(p, xs)
        except (OSError, ValueError, KeyError) as e:  # 歴だけが読めなくても、ページは出す
            M.log(f"更新の歴を読めませんでした {p['id']} {e!r}")
            rk = []
        l, ku = leader(p["id"]), kumi.get(p["id"]) or {}
        sanka = [i for i in ku.get("sanka", []) if i != l and ikiteru(i)]
        s = shoutai.get((p.get("repo"), ore.get("github", "").lower())) or {}
        matte = bool(ore.get("mada")) and boku in ku.get("yobu", {})  # 社長が GitHub の名前を確かめるのを待っている
        haitta = (boku in sanka or boku == l and not sh) and bool(ore.get("github")) and not matte
        ps.append({"id": p["id"], "na": p["na"], "hito": p.get("hito", ""), "e": e_ban(p["id"]), "leader": na(l), "leader_id": l,
                   "boku_leader": l == boku, "naka": [na(i) for i in sanka], "j": p.get("j", "junbi"), "renshuu": bool(p.get("renshuu")),
                   "jiyuu": bool(p.get("jiyuu")), "hoshii": p.get("hoshii", []), "haitta": haitta,
                   "reki": rk[:R.MIERU], "reki_motto": len(rk) > R.MIERU, "koushin": rk[0]["hi"] if rk else "",
                   "matte": matte, "asobu": p.get("j") == "ok" and p.get("tameshi") == "shizuka",
                   "shoutai": s.get("joutai", "nai") if haitta and s.get("joutai") != "haitta" else ""})  # 倉庫にまだ入っていない人には、いつでも招待を出し直せるように
        for x in xs:
            rec = an.get(kid(p["id"], x["n"])) or {}
            ans.append(an_misete(a, p, x, rec, *ima_no(p, x, rec)))
    o = {"ok": True, "ore": {"id": boku, "na": na(boku), "shachou": sh, "github": ore.get("github", ""), "mada": bool(ore.get("mada")), "chigau": bool(ore.get("chigau")), "renshuu": bool(ore.get("renshuu")) or sh},
         "project": ps, "an": ans, "idea": idea(a), "te": te(a), "tsukutta": j.get("tsukutta", "")}
    if sh:
        o["hito"] = [{"id": i, "na": na(i)} for i in kai.hyou() if ikiteru(i)]
        o["na_machi"] = [{"id": i, "na": na(i), "github": x["github"]} for i, x in hito.items() if x.get("mada") and ikiteru(i)]
    return o


# ---------- アイディアと、新しい企画 ----------
def fuda_misete() -> list[dict]:
    """人に見せてよい札だけ・見せてよい中身だけ（社員の箱 data_shain.json と、この頁から足した物）。"""
    hako = (M.rj(M.NAISHO / "out" / "data_shain.json", {}).get("hoka") or {}).get("yaritai") or {}
    return list(_y("kikaku.json", {}).get("fuda", [])) + [f for f in hako.get("fuda", []) if f.get("id")]


KAKITSUKE = re.compile(r"^(?:\s*(?:【[^】]{1,40}】|[（(][^（）()]{0,24}(?:磨き|社長|調べ|総務部|つながり|直し)[^（）()]{0,24}[）)]|磨き(?:[（(][^（）()]{0,24}[）)])?[：:]))+\s*")
DASANAI = re.compile(r"データ協力|置き場の候補|声の\s*AI\s*を作る材料|社内だけ|総務部|利益|原価|稼|分け前|歌声が集まる|賢くなったか|使わせる範囲|有料|値段|月額|課金|先着|売りに出|預け[^。]*ポイント|ポイント[^。]*預け|(?:高く|文字を)[^。]{0,4}(?:買|売)|社長の(?:決め|払い|手が)|社長が(?:決め|使った)")
KAKI_HI = re.compile(r"[（(][^（）()]*社長[^（）()]*\d[^（）()]*[）)]|[（(][^（）()]*[a-z]_[a-z][^（）()]*[）)]|[^。]*\.md[^。]*。?")  # 「（社長 2026-11-30）」・札の番号・社内の紙の名前


def dekiru(f: dict) -> list[str]:
    """札の「出来る事」から、社内の書き付け（磨き・決・だれが言ったか）の名札を外す。中身は残す。"""
    out = []
    for l in f.get("dekiru") or []:
        t = re.sub(r"[（(][^（）()]*社長[^（）()]*[）)]", "", KAKITSUKE.sub("", str(l))).strip()
        if t and not DASANAI.search(str(l)):
            out.append(KAKI_HI.sub("", t).strip())
    return [x for x in out if x and not re.search(r"[a-z]_[a-z]", x)]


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
        out.append({"id": i, "dai": f["daimei"], **{k: KAKI_HI.sub("", str(f.get(m) or "")).strip() for k, m in (("hito", "hitokoto"), ("imamade", "imamade"), ("korekara", "korekara"))},
                    "dekiru": dekiru(f), "dare": na(kata) if kata else "", "te": te_.get(i, ""),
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
    """手を挙げた人への社長の返事（管理画面の OK も、ここを通る）。始める方を先に済ませ、返事の控えは後（途中で止まっても手は「待ち」のまま残り、押し直せば続く）。"""
    t = next((x for x in kai._yaritai_te() if x["id"] == tid), None)
    if not t or t["joutai"] != "machi" or kettei not in ("ok", "miokuri"):
        raise ValueError("この手挙げは、もう返事が済んでいます。画面を開き直してください。")
    f = kai._yaritai_genpon().get(t["fuda"])
    if kettei == "ok":
        if not f or not ikiteru(t["kai_id"]):
            raise ValueError("この札は、いま出ていないので始められません。" if not f else "その人の ID は、いま止まっています。")
        p = hajimeru(t["fuda"], t["kai_id"])
        kai.yaritai_kettei({"id": tid, "kettei": kettei})
        return {"ok": True, "p": p}
    kai.yaritai_kettei({"id": tid, "kettei": kettei})
    return {"ok": True, "todoita": heya_e(t["kai_id"], f"「{M.kirei((f or {}).get('daimei'), 40)}」は、今回は見送りになりました。手を挙げてくださって、ありがとうございます。\n{TOBI}")}


def hajimeru(fuda: str, dare: str) -> str:
    """アイディアをプロジェクトにする（始めた人がリーダー。もう始まっていれば、参加）。表に載せるまでがここ。倉庫づくりは tsuzuki() が、出来るまで続ける。"""
    with JOU:
        h = _y("hyou.json", {"project": []})
        p = next((p for p in h["project"] if p.get("fuda") == fuda), None)
        if not p:
            f = next((f for f in fuda_misete() if str(f["id"]) == fuda), None)
            if not f:
                raise ValueError("この札は、いま出ていないので始められません。")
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
            if dare != shachou():
                x.setdefault("yobu", {})[dare] = "hajimari"
        x["hazushita"] = [i for i in x.get("hazushita", []) if i != dare]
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
    naka = "\n".join("- " + M.kirei(x, 200) for x in dekiru(f))
    return (f"# {p['na']}\n\n{p.get('hito', '')}\n" + (f"\n## はじめの形で出来る事\n\n{naka}\n" if naka else "")
            + "\n## 決まり\n\n- 開いて試せる物は、`index.html` から始まる形にします（プロジェクトページの「試す」で開きます）。\n"
              "- 鍵・パスワード・お客様の物・ほかの人の連絡先は入れません。\n- 世に出す事・お金・特許は、社長が決めます。\n")


TSUZUKI = threading.Lock()


def tsuzuki() -> None:
    """用意の途中の企画を進める：非公開の倉庫 → はじめのファイル → 待っている人の招待。どこで止まっても、次に初めから通してよい。"""
    if not TSUZUKI.acquire(blocking=False):
        return
    try:
        for p in [p for p in hyou() if p.get("j") == "tsukuru"]:
            try:
                _tsukuru(p)
            except Exception as e:
                M.log(f"企画の倉庫 {p['id']} は、まだ用意できていません {e!r}")
        yobu()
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
    shikake_kiru(R)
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
    l = leader(p["id"])
    M.oshiraseru(f"プロジェクトページで、新しい企画が始まりました：{M.hito_no(p['na'], 40)}（リーダー {na(l)}・倉庫 {p['repo']}）。アイディア帳の札 {p['fuda']} の段階を「作業中（プロジェクトページ）」に直してください。"
                 + ("\nリーダーは社長です。作る主任を決めて、作り始めてください（中身は倉庫の README にあります）。" if l == shachou() else "") + M.HITO_CHUUI, "アイディア帳")


def shikake_kiru(R: str) -> None:
    """招いた人が送った自動の仕掛け（GitHub Actions）が、会社の枠で動かないように切る。切れなければ止める（何も入れない・招かない）。"""
    g = M.gh("api", "-X", "PUT", f"repos/{R}/actions/permissions", "-F", "enabled=false")
    if g.returncode:
        raise RuntimeError("自動の仕掛けを切れませんでした：" + g.stderr.strip()[-160:])


def yobu() -> None:
    """これから招く人（kumi.json の yobu）を1人ずつ招いて、知らせる。つまずいた人は残して、次の集めでもう一度。GitHub の名前を社長がまだ確かめていない人は、待つ。"""
    for p in [p for p in hyou() if p.get("j") == "ok"]:
        for i, shu in ((_y("kumi.json", {}).get(p["id"]) or {}).get("yobu") or {}).items():
            ore, naze = _y("hito.json", {}).get(i) or {}, ""
            if ikiteru(i) and (ore.get("mada") or not ore.get("github")):
                if shu == "hajimari":  # 始まった事だけ、先に知らせる
                    with JOU:
                        k = _y("kumi.json", {})
                        k[p["id"]]["yobu"][i] = ""
                        _k("kumi.json", k)
                    heya_e(i, f"「{p['na']}」が始まりました。" + ("リーダーをお願いします。" if i == leader(p["id"]) else "") + f"\nここから始められます：{TOBI}#p={p['id']}")
                continue
            try:
                if ikiteru(i):
                    shoutai_suru(p, ore["github"])
            except Exception as e:
                naze = str(e)[:200] or repr(e)
                M.log(f"招待でつまずき {p['id']} {i} {e!r}")
            with JOU:
                k = _y("kumi.json", {})
                x = k[p["id"]]
                mae, x["yobu_naze"] = x.get("yobu_naze", ""), naze
                if not naze:
                    x["yobu"].pop(i, None)
                    if i not in x["sanka"] and ikiteru(i):
                        x["sanka"].append(i)
                _k("kumi.json", k)
            if naze:
                if naze != mae:
                    M.oshiraseru(f"プロジェクトページの招待が出せませんでした：{na(i)}（{p['repo']}）{naze}\n3分ごとに、もう一度やってみます。")
            elif shu and ikiteru(i):
                l = leader(p["id"])
                heya_e(i, f"「{p['na']}」" + ("が始まりました。" if shu == "hajimari" else "に参加できるようになりました。") + ("リーダーをお願いします。" if i == l else f"リーダーは{na(l)}です。")
                       + f"\nここから始められます：{TOBI}#p={p['id']}")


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


def kesu_github(github: str, repos: list[str]) -> list[str]:
    """その GitHub の名前を、倉庫の招待と参加者から外す。戻り＝外せなかった倉庫。"""
    dame = []
    for r in repos if github and github.lower() != M.OWNER else []:
        R = f"repos/{M.OWNER}/{r}"
        try:
            g = M.gh("api", f"{R}/invitations?per_page=100")
            ok = g.returncode == 0
            for x in json.loads(g.stdout or "[]") if ok else []:
                if ((x.get("invitee") or {}).get("login") or "").lower() == github.lower():
                    ok = M.gh("api", "-X", "DELETE", f"{R}/invitations/{x['id']}").returncode == 0 and ok
            g = M.gh("api", "-X", "DELETE", f"{R}/collaborators/{github}")
            ok = ok and (g.returncode == 0 or "404" in g.stderr + g.stdout)
        except Exception as e:
            M.log(f"倉庫から外せませんでした {r} {e!r}")
            ok = False
        if not ok:
            dame.append(r)
    return dame


def hazusu(i: str) -> list[str]:
    """ID を止めた人を、全部の倉庫から外す（管理画面の「止める」から）。戻した時は、本人がまた「参加する」を押せる。戻り＝外せなかった倉庫。"""
    with JOU:
        k = _y("kumi.json", {})
        for x in k.values():
            x["sanka"] = [j for j in x.get("sanka", []) if j != i]
            x.get("yobu", {}).pop(i, None)
        _k("kumi.json", k)
    g = (_y("hito.json", {}).get(i) or {}).get("github", "")
    dame = kesu_github(g, M.shoutai_saki())
    M.log(f"全部の倉庫から外した {i}" + (f"（外せなかった：{'、'.join(dame)}）" if dame else ""))
    if dame:
        M.oshiraseru(f"ID を止めましたが、GitHub の倉庫から外せませんでした：{na(i)}（{'、'.join(dame)}）。管理画面の「招いた人の今」から外してください。")
    return dame


def kanri_shoutai(repo: str, github: str, dashita: bool) -> None:
    """管理画面で、招待を出し直した／倉庫から外した。外した人は、社長がもう一度 OK するまで、自分では入り直せない。"""
    p, i = pj_repo(repo), github_no(github)
    if not p or not i:
        return
    with JOU:
        k = _y("kumi.json", {})
        x = k.setdefault(p["id"], {"leader": "", "sanka": []})
        x["hazushita"] = [j for j in x.get("hazushita", []) if j != i] + ([] if dashita else [i])
        x.get("yobu", {}).pop(i, None)
        x["sanka"] = [j for j in x["sanka"] if j != i] + ([i] if dashita else [])
        _k("kumi.json", k)


def hairu(a: dict, pid: str, github: str = "", kakunin: bool = False) -> dict:
    """参加する・招待を出し直す・（社長が確かめる前なら）GitHub の名前を直す。"""
    p = pj(pid)
    if not p or p.get("j") != "ok":
        raise ValueError("このソフトは、いま準備中です。")
    i = a["id"]
    if a["kubun"] == "shachou":
        raise ValueError("社長は、参加しなくても全部見られます。")
    ore, ku = _y("hito.json", {}).get(i) or {}, _y("kumi.json", {}).get(pid) or {}
    ima_, mada = ore.get("github", ""), bool(ore.get("mada"))
    if i in ku.get("hazushita", []):
        M.oshiraseru(f"倉庫から外した人が、もう一度「参加する」を押しました：{na(i)}（{p['repo']}）。入れてよければ、管理画面の「招待を出し直す」を。")
        raise ValueError("このソフトには、いま参加できません。加藤さんに聞いてください。")
    github = str(github or "").strip().lstrip("@")
    if not github or ima_ and ore.get("renshuu"):  # 練習が済んだ名前は、本人は替えられない（それまでは直せる。直したら、社長がもう一度確かめる）
        github = ima_
    if not github:
        return {"ok": False, "github": True, "naze": "GitHub の名前を入れてください。"}
    if not (p.get("renshuu") or p.get("jiyuu") or ore.get("renshuu")):
        raise ValueError("はじめに、練習を1回お願いします。")
    atarashii = github.lower() != ima_.lower()
    if atarashii:
        if not M.GITHUB_NA.fullmatch(github) or github.lower() == M.OWNER:
            return {"ok": False, "github": True, "naze": "GitHub の名前は、英語の字と数字とハイフンだけです。"}
        if github_no(github):
            return {"ok": False, "github": True, "naze": "その GitHub の名前は、ほかの人が使っています。"}
        g = M.gh("api", f"users/{github}", "--jq", ".type")
        if g.returncode or g.stdout.strip() != "User":
            return {"ok": False, "github": True, "naze": "その名前は GitHub に見つかりません。つづりを確かめてください。"}
        if not kakunin:
            return {"ok": False, "tashika": github, "naze": ""}
    kekka = ""
    if p.get("renshuu") or not (atarashii or mada):  # 社長が名前を確かめるまでは、練習の倉庫だけ
        try:
            kekka = shoutai_suru(p, github)
        except ValueError as e:
            M.oshiraseru(f"プロジェクトページの招待が出せませんでした：{na(i)}（{p['repo']}）{e}")
            raise
    if atarashii:
        with JOU:
            h = _y("hito.json", {})
            if github_no(github):
                raise ValueError("その GitHub の名前は、ほかの人が使っています。")
            h[i] = {"github": github, "mada": True}
            _k("hito.json", h)
        dame = kesu_github(ima_, M.shoutai_saki())
        M.log(f"GitHub の名前 {i} {ima_ or '（無し）'} → {github}")
        M.oshiraseru(f"{na(i)}が、GitHub の名前を {github} と入れました" + (f"（前は {ima_}" + (f"・外せなかった倉庫 {'、'.join(dame)}" if dame else "") + "）" if ima_ else "") + "。社長がプロジェクトページで確かめるまで、招くのは練習の倉庫だけです。")
        M.shachou_shiraseru("プロジェクトページ", f"{na(i)}が、GitHub の名前を「{github}」と入れました。\n本人に聞いて、合っていたら「合っている」を押してください：{TOBI}")
    with JOU:
        k = _y("kumi.json", {})
        x = k.setdefault(pid, {"leader": "", "sanka": []})
        hajimete = i not in x["sanka"]
        if not kekka:
            x.setdefault("yobu", {})[i] = "sanka"
        elif hajimete:
            x["sanka"].append(i)
        _k("kumi.json", k)
    M.log(f"参加 {pid} {i} → {kekka or '名前の確かめ待ち'}")
    if hajimete and kekka:
        M.oshiraseru(f"プロジェクトページで「参加する」が押されました：{na(i)}（{p['na']}・{p['repo']}・GitHub {github}）。招待は自動で出しました。")
    return {"ok": True, "shoutai": kekka or "matte"}


def na_kettei(a: dict, i: str, github: str, k: str) -> dict:
    """本人が入れた GitHub の名前を、社長が確かめる。合っていれば、待っていた招待が出る。"""
    if a["kubun"] != "shachou":
        raise PermissionError("名前を確かめるのは、社長だけが出来ます。")
    with JOU:
        h = _y("hito.json", {})
        x = h.get(i) or {}
        if not x.get("mada") or x.get("github", "").lower() != github.lower() or k not in ("ok", "chigau"):
            raise ValueError("名前が変わっています。画面を開き直してください。")
        if k == "ok":
            x.pop("mada")
        else:
            h[i] = {"chigau": True}
        _k("hito.json", h)
    M.log(f"GitHub の名前 {i} {github} → {k}")
    if k == "ok":
        if x.get("renshuu") and not any(i in y.get("yobu", {}) for y in _y("kumi.json", {}).values()):
            heya_e(i, f"GitHub の名前を確かめました。好きなソフトに参加できます。\n{TOBI}")
        threading.Thread(target=tsuzuki, daemon=True).start()
        return {"ok": True}
    dame = hazusu_na(i, github)
    return {"ok": True, "todoita": heya_e(i, f"GitHub の名前が違ったようです。もう一度入れてください。\n{TOBI}")} if not dame else {"ok": True}


def hazusu_na(i: str, github: str) -> list[str]:
    """違った名前を倉庫から外し、その人の参加も初めからに戻す。"""
    dame = kesu_github(github, M.shoutai_saki())
    with JOU:
        k = _y("kumi.json", {})
        for p in hyou():
            x = k.get(p["id"]) or {}
            if i in x.get("sanka", []) and p.get("renshuu"):
                x["sanka"].remove(i)
        _k("kumi.json", k)
    if dame:
        M.oshiraseru(f"違っていた GitHub の名前 {github} を、倉庫から外せませんでした：{'、'.join(dame)}。管理画面の「招いた人の今」から外してください。")
    return dame


def setsumei(a: dict, pid: str, n: int = 0) -> str:
    """自分の AI に渡す説明1枚。n＝ひとことが来た自分の案の番号（説明の後ろに、いま直す事を足す）。"""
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
    if n:
        _, x, rec, _, _ = an_ima(pid, n)
        if github_no(x.get("dare", "")) != a["id"] or not rec.get("kotoba"):
            raise ValueError("この案には、まだひとことが来ていません。")
        R, k = f"{M.OWNER}/{p['repo']}", rec["kotoba"][-1]
        t = t.strip() + (f"\n\n## いま頼む事\n使い手が出した案 {n} 番（{M.hito_no(x['daimei'], 80)}）に、{na(k['d'])}からひとことが来ました。「1. 用意」がまだなら先に済ませ、同じ枝で直します。新しい PR は作りません。\n\n"
                         f"```\ngh pr view {n} --repo {R} --comments\ngh pr checkout {n} --repo {R}\n```\n\nひとこと：\n\n" + "\n".join("> " + l for l in k["b"].splitlines())
                         + "\n\n直して試したら、変えた後の写真（_an/ato.png）も撮り直し、同じ枝に commit して push します。\n")
    return t.strip() + "\n"


# ---------- 決める ----------
async def kettei(a: dict, pid: str, n, sha: str, k: str) -> tuple[dict, int]:
    p, x, _, _, yoi = await asyncio.to_thread(an_ima, pid, n)
    dare = github_no(x.get("dare", ""))
    if kimeru(pid, dare) != a["id"]:
        return {"ok": False, "naze": f"この案は{na(kimeru(pid, dare))}が決めます。"}, 403
    if not yoi:
        return {"ok": False, "naze": "この案は、いま返事待ちではありません。画面を開き直してください。"}, 409
    if k == "saiyou":
        await asyncio.to_thread(katazuke_zenbu, p)
    try:
        o, s = await M.kettei_suru({"soft": sid(p), "n": x["n"], "kettei": k, "sha": sha, "kimeta": a["id"]})
    except subprocess.TimeoutExpired:
        M.log(f"決めの返事が時間切れ {pid}#{n} {k}")
        return {"ok": False, "naze": "GitHub の返事が遅れています。3分ほどして、画面を開き直してください。"}, 503
    return ({"ok": True} if o.get("ok") else {"ok": False, "naze": _wakari(o.get("err", ""), bool(await asyncio.to_thread(nokori, p)))}), s


def _wakari(e: str, kataduke: bool = False) -> str:
    """GitHub の英語の断りを、人に分かる文に。"""
    if re.search(r"not mergeable|merge conflict|cannot be cleanly|Conflict", e, re.I):
        if kataduke:  # どの案も写真の名前が同じなので、前の案の写真が残っている間はぶつかる
            return "前に採用した案の写真を片付けています。3分ほどして、もう一度押してください。"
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
        M.oshiraseru(f"{na(kim)}が採用しました：{p['na']} の案 {n} 番 {M.hito_no(x['daimei'])}。{p['na']}の主任は、本物へ入れてください（写し {p['repo']} には入っています。{p['na']}の部屋が無ければ、社員ページの主任が見届ける）。\n"
                     f"差分の出し方：gh pr diff {n} --repo {M.OWNER}/{p['repo']}（_an/ の写真は要りません）\n本物に入れて、世に出した後に：rireki.py noseru {pid} \"<使う人に見える違いを1行>\" --an {n}（プロジェクトページの「更新の歴」に、出した人の名前つきで載ります）"
                     + ("\n参加用の写しは、出してある版に留めてあります。もう一度公開したら、社員ページの主任へ知らせてください（写す版を替えます）" if (p.get("koukai") or {}).get("ban") else "") + M.HITO_CHUUI, p.get("ate", ""))
        M.okosu(p.get("ate", ""), "採用された案があります。", "本物へ入れてください。")


def kiroku(p: dict, n: int, x: dict, dare: str, kim: str, shu: str) -> None:
    with JOU, open(d() / "kiroku.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"hi": M.ima(), "shu": shu, "p": p["id"], "na": p["na"], "n": int(n), "dai": x["daimei"], "dare": dare, "dare_na": na(dare) if dare else "",
                            "github": x.get("dare", ""), "kimeta": kim, "url": x.get("url", "")}, ensure_ascii=False) + "\n")
    try:  # 更新の歴。ここでつまずいても、決めた事は済んでいる
        if shu == "torikeshi":
            reki().an_hazusu(p["id"], n)
        elif shu == "saiyou" and p.get("jiyuu"):
            reki().an_shirase(p, n)
    except Exception as e:
        M.log(f"更新の歴でつまずき {p['id']}#{n} {e!r}")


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
    if rec.get("modoshi"):
        raise ValueError("主任に、戻すよう知らせてあります。")
    R = f"{M.OWNER}/{p['repo']}"
    try:
        g = _modosu(R, x["n"])
    except subprocess.TimeoutExpired as e:  # GitHub では戻っているかもしれない
        g = subprocess.CompletedProcess(e.cmd, 1, "", "時間切れ")
    if g.returncode:
        an_kaku(pid, n, modoshi=M.ima())
        M.log(f"取り消せませんでした {R}#{n} {g.stderr.strip()[-200:]}")
        M.oshiraseru(f"社長が採用を取り消しましたが、自動では戻せたか分かりません：{p['na']} の案 {x['n']} 番（{p['repo']}）。写しの本流を見て、まだ入っていれば手で戻し、戻ったら次を押してください：kenpin.py torikeshi {p['repo']} {x['n']}", p.get("ate", ""))
        M.okosu(p.get("ate", ""), "社長が採用を取り消しました。", "写しから戻してください。")
        raise ValueError("自動では戻せませんでした。主任の AI に、戻すよう知らせました。")
    torikeshi_kaku(p, x, rec, a["id"])
    return {"ok": True}


def _modosu(R: str, n: int):
    """入れた分を打ち消す更新を作って、入れる。"""
    g = M.gh("pr", "view", str(n), "--repo", R, "--json", "id", "--jq", ".id")
    if g.returncode == 0:
        g = M.gh("api", "graphql", "-f", "query=mutation($i:ID!,$t:String!){revertPullRequest(input:{pullRequestId:$i,title:$t}){revertPullRequest{number}}}", "-f", "i=" + g.stdout.strip(),
                 "-f", f"t=取り消し：{n} 番", "--jq", ".data.revertPullRequest.revertPullRequest.number")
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
    return g


def torikeshi_kaku(p: dict, x: dict, rec: dict, dare_shi: str) -> None:
    """取り消しが済んだ、と記して知らせる。"""
    n, gyou = x["n"], []
    with contextlib.suppress(Exception):  # 歴の紙が読めなくても、取り消しは済ませる
        gyou = reki().an_gyou(p["id"], n)
    an_kaku(p["id"], n, torikeshi=M.ima(), modoshi="")
    kiroku(p, n, x, github_no(x.get("dare", "")), dare_shi, "torikeshi")
    honnin_e(x, f"{p['na']}の「{M.kirei(x['daimei'], 60)}」は、採用を一度取り消しました。\n{an_url(p['id'], n)}")
    if p.get("moto") or gyou:
        M.oshiraseru(f"社長が採用を取り消しました：{p['na']} の案 {n} 番。" + ("" if not p.get("moto") else "本物からも外してください。" if rec.get("ireta") else "まだ本物に入れていなければ、入れないでください。")
                     + (f"\n更新の歴の {'と '.join(gyou)}も消しました。ほかの直しも入っていた行なら、rireki.py noseru で書き直してください。" if gyou else ""), p.get("ate", ""))


def modoshita(p: dict, n: int) -> str:
    """社長が取り消した案を、主任が手で戻した後（kenpin.py torikeshi から）。"""
    _, x, rec, _, _ = an_ima(p["id"], n)
    if not rec.get("modoshi"):
        raise ValueError("社長が取り消しを押した案ではありません")
    torikeshi_kaku(p, x, rec, shachou())
    return "取り消し済みと記して、本人へ知らせました"


def ireru_yoi(p: dict, n: int) -> dict:
    """本物に入れてよい（採用になっている）案か。違えば ValueError。"""
    rec = _y("an.json", {}).get(kid(p["id"], n)) or {}
    if rec.get("kettei") != "saiyou" or rec.get("torikeshi"):
        raise ValueError(f"案 {n} 番は、採用になっている案ではありません")
    if rec.get("modoshi"):
        raise ValueError(f"案 {n} 番は、社長が取り消した案です。写しから戻して、kenpin.py torikeshi を押してください")
    return rec


def ireta(p: dict, n: int) -> str:
    """採用された案を、主任が本物に入れて出した後（rireki.py noseru と kenpin.py ireta から）。"""
    if not p.get("moto"):
        raise ValueError(f"{p['na']}は、採用した時に本物に入っています")
    if ireru_yoi(p, n).get("ireta"):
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
        if i != shachou() and i not in x["sanka"]:  # まだ入っていない人には、招待も出す
            x.setdefault("yobu", {})[i] = ""
        x["hazushita"] = [j for j in x.get("hazushita", []) if j != i]
        _k("kumi.json", k)
    M.log(f"リーダー {pid} {mae} → {i}")
    todoita = mae == i or i == shachou() or heya_e(i, f"{p['na']}のリーダーをお願いします。届いた案の採用と見送りを決めてください。\n{TOBI}#p={pid}")
    threading.Thread(target=tsuzuki, daemon=True).start()
    return {"ok": True, "todoita": todoita}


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
    heya_e(dare, "練習はこれで終わりです。おつかれさまでした。\n次は、やってみたいソフトを選んでください。" + ("加藤さんが GitHub の名前を確かめると、招待が届きます。" if h[dare].get("mada") else "") + f"\n{TOBI}")


def meibo_ok(f: dict, login: str) -> bool:
    """練習で足した名簿の1枚（meibo/<自分の GitHub の名前>.md）が、直した後も全部で1〜3行の短い物か。見えない字・リンク・長い文・番号があれば、機械は通さない。
    次に練習する人の AI も読む倉庫なので、指図の置き場にさせない。"""
    if f.get("filename", "").lower() != f"meibo/{login.lower()}.md" or f.get("status") not in ("added", "modified") or not 1 <= f.get("additions", 0) <= 3 or f.get("deletions", 0) > 3:
        return False
    patch = f.get("patch") or ""
    tasu = [l[1:].removesuffix("\r") for l in patch.split("\n")[1:] if l.startswith("+")]
    if not re.match(r"@@ -\d+(?:,\d+)? \+1(?:,[1-3])? @@", patch) or len(tasu) != f["additions"] or not any(l.strip() for l in tasu):
        return False
    return not any(len(l) > 60 or any(unicodedata.category(c)[0] == "C" or unicodedata.category(c) in ("Zl", "Zp") for c in l)
                   or re.search(r"https?:|www\.|[<>\[\]`@]|\d{4,}", re.sub(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", "", l)) for l in tasu)


def renshuu_jidou(repo: str, p: dict) -> bool:
    """練習の更新が「自分の名簿の1枚に、短い1〜3行を足すだけ」なら、機械が見て通す。それ以外は主任が見る。入れたら True。"""
    try:
        x, login = pj_repo(repo), (p.get("author") or {}).get("login", "")
        if not x or not x.get("renshuu") or p.get("state") != "OPEN" or login == M.OWNER:
            return False
        n, sha, R = str(p["number"]), p.get("headRefOid", ""), f"{M.OWNER}/{repo}"
        if (_y("an.json", {}).get(kid(x["id"], n)) or {}).get("kikai_ng") == sha:  # この版は、もう機械が見て通さなかった
            return False
        g = M.gh("pr", "view", n, "--repo", R, "--json", "changedFiles,headRefOid,baseRefName")
        f = M.gh("api", f"repos/{R}/pulls/{n}/files?per_page=10")
        if g.returncode or f.returncode:
            raise RuntimeError((g.stderr + f.stderr).strip()[-160:])
        v, fs = json.loads(g.stdout), json.loads(f.stdout)
        if v["headRefOid"] != sha:
            return False
        if v["baseRefName"] != M.honryuu(repo) or v["changedFiles"] != 1 or len(fs) != 1 or not meibo_ok(fs[0], login):
            an_kaku(x["id"], n, kikai_ng=sha)
            return False
        if honryuu_mada(repo) or toosu(repo, int(n), "saiyou", "shunin", sha):
            return False
        try:
            g = M.gh("pr", "merge", n, "--repo", R, "--merge", "--match-head-commit", sha)
            if g.returncode:
                M.log(f"練習の更新を入れられませんでした {repo}#{n} {g.stderr.strip()[-160:]}")
                an_kaku(x["id"], n, kikai_ng=sha)
                return False
            an_kaku(x["id"], n, mita="名簿に足せました。")
            kimatta({"project": x["id"], "namae": x["na"], "repo": repo}, int(n), {"daimei": p["title"], "dare": login, "url": p.get("url", "")}, "saiyou", "shunin")
        finally:
            tooshita(repo, int(n), False)
    except Exception as e:
        M.log(f"練習の更新を機械で見られませんでした {e!r}")
        return False
    M.log(f"練習の更新を通した {repo}#{n}")
    return True


def jiyuu_leader(repo: str, login: str) -> bool:
    """新しい企画のリーダーは、自分の倉庫の本流へ直に入れてよい（「勝手に入れた」と知らせない）。"""
    p = pj_repo(repo)
    i = github_no(login)
    return bool(p and p.get("jiyuu") and i and leader(p["id"]) == i)


def honryuu_ugoki(repo: str) -> list[dict]:
    """本流が動いた記録（新しい順）。読めなければ RuntimeError。"""
    g = M.gh("api", f"repos/{M.OWNER}/{repo}/activity?ref=main&per_page=100")
    if g.returncode:
        raise RuntimeError(f"{repo} の本流の動きを読めませんでした：" + g.stderr.strip()[-160:])
    return json.loads(g.stdout or "[]")


def honryuu_mada(repo: str, xs: list[dict] | None = None) -> list[dict]:
    """採用も主任の目も通らずに、人が本流へ入れた物（非公開の倉庫の本流には、いまの契約では守りを付けられないので、見張る）。主任が読んだら kenpin.py main で控える。
    残っている間は、検品・「今の版を試す」・写しの更新を止める（次の案の差分には出ないので、気づかずに通ってしまう）。"""
    k = _y("honryuu.json", {}).get(repo) or {}
    return [x for x in (honryuu_ugoki(repo) if xs is None else xs) if (x["timestamp"], x["id"]) > (k.get("t", ""), k.get("id", 0))
            and (x.get("actor") or {}).get("login") != M.OWNER and not jiyuu_leader(repo, (x.get("actor") or {}).get("login", ""))]


def honryuu_yonda(repo: str, xs: list[dict]) -> None:
    """ここまでは見た、と控える。"""
    if xs:
        t, i = max((x["timestamp"], x["id"]) for x in xs)
        with JOU:
            h = _y("honryuu.json", {})
            if (h.get(repo) or {}).get("id") != i:
                h[repo] = {"t": t, "id": i}
                _k("honryuu.json", h)


def main_ban(repo: str) -> str:
    """本流の今の版。GitHub に名前で聞く（このPCの写しは枝の大文字と小文字を見分けないので、Main という枝を送られると取り違える）。"""
    g = M.gh("api", f"repos/{M.OWNER}/{repo}/git/ref/heads/main", "--jq", ".object.sha")
    if g.returncode or not re.fullmatch(r"[0-9a-f]{40}", g.stdout.strip()):
        raise RuntimeError(f"{repo} の本流の版を聞けませんでした：" + g.stderr.strip()[-160:])
    return g.stdout.strip()


def soto_shiraseru(repo: str) -> int:
    """本流を主任が読み終わった時：返事の前に自分で入れた案の本人へ、出し直しを1回だけ頼む。"""
    p, kazu = pj_repo(repo), 0
    for x in prs(p):
        rec = _y("an.json", {}).get(kid(p["id"], x["n"])) or {}
        if x.get("ireta_hito") != M.OWNER and not rec.get("soto") and ima_no(p, x, rec)[0] == "soto":
            an_kaku(p["id"], x["n"], soto=M.ima())
            honnin_e(x, f"{p['na']}の「{M.kirei(x['daimei'], 60)}」は、返事の前に本流へ入っていました。お手数ですが、新しい枝から、もう一度送ってください。\nGitHub の画面の緑の「Merge」のボタンは、押さなくて大丈夫です。\n{an_url(p['id'], x['n'])}")
            kazu += 1
    return kazu


def honryuu_miru(p: dict) -> None:
    """集める係から：人が直に入れた物があれば、1回だけ知らせる。"""
    xs = honryuu_ugoki(p["repo"])
    w = honryuu_mada(p["repo"], xs)
    if not w:
        return honryuu_yonda(p["repo"], xs)
    with JOU:
        h = _y("honryuu.json", {})
        x = h.setdefault(p["repo"], {})
        if x.get("shiraseta") == w[0]["id"]:
            return
        x["shiraseta"] = w[0]["id"]
        _k("honryuu.json", h)
    R = f"{M.OWNER}/{p['repo']}"
    M.oshiraseru(f"{p['na']}の本流に、採用を通らずに入った物があります（{p['repo']}・{'、'.join(dict.fromkeys((y.get('actor') or {}).get('login', '') for y in w))}）。中身を読み、いったん元に戻してください（検品を通っていないため）。\n"
                 f"中身：gh api repos/{R}/compare/{w[-1]['before']}...main\n読み終わったら：kenpin.py main {p['repo']} <いまの本流の版>\nそれまで、このソフトの検品・「今の版を試す」・写しの更新は止まります。押すと、本人へ「もう一度、枝から送ってください」と知らせます。", p.get("ate", ""))
    M.okosu(p.get("ate", ""), "本流に、採用を通らずに入った物があります。", "中身を読んでください。")


def kenpin_go(repo: str, n: int, mita: str, dai: str, login: str) -> str:
    """主任が見終わった時（kenpin.py sumi から）。確かめた事を載せて、決める人へ知らせる。戻り＝だれに知らせたか。"""
    p = pj_repo(repo)
    an_kaku(p["id"], n, mita=M.kirei(mita, 300))
    i, url = github_no(login), an_url(p["id"], n)
    dare, k = na(i) if i else "参加者", kimeru(p["id"], i)
    if heya_e(k, f"{dare}の練習が届いています。中身は主任の AI が見ました。\n「採用する」を押すと、練習が終わります：{url}" if p.get("renshuu") else
              f"{dare}から、{p['na']}の案が届いています。\n「{M.kirei(dai, 60)}」\n試して、採用か見送りを決めてください：{url}"):
        return f"{na(k)}へ知らせました"
    M.shachou_shiraseru("プロジェクトページ", f"{p['na']}の案が、{na(k)}の返事を待っています。{na(k)}には LINE が届かないので、声をかけてください。\n{url}")
    return f"{na(k)}の LINE へは届いていません。社長へ、声をかけてもらうよう知らせました"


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


KATA = threading.Lock()


def nokori(p: dict) -> list[int]:
    """採用したが、説明用の写真がまだ本流に残っているかもしれない案。"""
    return [int(k.split("#")[1]) for k, x in _y("an.json", {}).items() if k.startswith(p["id"] + "#") and x.get("nokori")]


def katazuke(p: dict, n: int) -> None:
    """採用の後片付け：説明用の写真（_an/）を本流から外す（どの案も同じ名前なので、残っていると次の案とぶつかる）。消しきれなければ、次の集めでもう一度。"""
    with KATA:
        if n not in nokori(p):
            return
        R = f"repos/{M.OWNER}/{p['repo']}/contents/_an"
        g = M.gh("api", R)
        if g.returncode and "404" not in g.stderr + g.stdout:
            raise RuntimeError(g.stderr.strip()[-120:])
        for f in json.loads(g.stdout) if g.returncode == 0 else []:
            if f.get("type") == "file":
                g = M.gh("api", "-X", "DELETE", f"{R}/{quote(f['name'])}", "-f", "message=説明用の写真を片付ける", "-f", f"sha={f['sha']}")
                if g.returncode:
                    raise RuntimeError(g.stderr.strip()[-120:])
        an_kaku(p["id"], n, nokori=False)


def katazuke_zenbu(p: dict) -> None:
    for n in nokori(p):
        try:
            katazuke(p, n)
        except Exception as e:
            M.log(f"写真を片付けられませんでした {p['id']}#{n} {e!r}")


def hirou(j: dict) -> None:
    """拾い直し：決めを GitHub へ伝えた所で止まった案（時間切れ・門番の起こし直し）の続き。見送りの後に本人が開き直した案は、決めを空に戻す。"""
    furui = {s["id"] for s in j.get("soft", []) if s.get("furui")}  # 一覧を読めず、前の物を使い回している倉庫
    for p in [p for p in hyou() if p.get("j") == "ok" and sid(p) not in furui]:
        for x in prs(p, j):
            i, zumi = kid(p["id"], x["n"]), M.kenpin_zumi(p["repo"], x["n"], x.get("sha", ""), x)
            hiraita, dare_ireta = False, github_no(x.get("ireta_hito", ""))
            with JOU:
                rec = _y("an.json", {}).get(i) or {}
                if i in TOOSU:
                    continue
                if rec.get("kettei"):
                    if rec["kettei"] == "miokuri" and x["joutai"] == "kari" and rec.get("hi", "9") < j["tsukutta"]:  # 決めた後に集めた一覧で、まだ開いている＝開き直した
                        an_kaku(p["id"], x["n"], kettei="", kimeta="", oshita=None, hiraita=M.ima())
                        M.log(f"見送った案が開き直された {i}")
                        hiraita = zumi
                    if not hiraita:
                        continue
                elif tsutawatta(x, rec):
                    k, dare = x["joutai"], rec["oshita"]["kimeta"]
                elif x["joutai"] == "saiyou" and x.get("ireta_hito") == M.OWNER and zumi and not p.get("renshuu"):  # 主任が GitHub の画面から入れた
                    k, dare = "saiyou", "shunin"
                elif x["joutai"] == "saiyou" and x.get("ireta_hito") == M.OWNER and not rec.get("issho"):  # ほかの案と一緒に入った（検品していないので、採用にしない）
                    an_kaku(p["id"], x["n"], issho=M.ima())
                    M.log(f"ほかの案と一緒に入った {i}")
                    continue
                elif x["joutai"] == "saiyou" and jiyuu_leader(p["repo"], x.get("ireta_hito", "")):  # 新しい企画で、リーダーが入れた。後でリーダーが替わっても、採用のまま
                    k, dare = "saiyou", dare_ireta
                    if x.get("dare") == x["ireta_hito"]:
                        an_kaku(p["id"], x["n"], kettei=k, kimeta=dare, hi=M.ima())
                        kiroku(p, x["n"], x, dare, dare, k)
                        continue
                else:
                    continue
                if not hiraita:
                    TOOSU.add(i)
            if hiraita:  # 中身は前のまま＝検品は済んでいるので、決める人へもう一度知らせる
                kenpin_go(p["repo"], x["n"], rec.get("mita", ""), x["daimei"], x.get("dare", ""))
                continue
            try:
                M.log(f"決めの続きをする {i} {k}")
                kimatta({"project": p["id"], "namae": p["na"], "repo": p["repo"]}, x["n"], x, k, dare)
            finally:
                TOOSU.discard(i)


def naotta(p: dict, x: dict, rec: dict) -> None:
    """一度返した案の、直した版（または開き直した案）が届いた時に、主任へ1回だけ知らせる。まだ読まれていない間の細かい送り直しでは、くり返さない。"""
    moto = "/".join(((M.rj(M.KENPIN, {}).get(f"{p['repo']}#{x['n']}") or {}).get("sha", ""), (rec.get("kotoba") or [{}])[-1].get("sha", ""), rec.get("hiraita", "")))
    if moto == "//" or moto == rec.get("naotta"):
        return
    an_kaku(p["id"], x["n"], naotta=moto)
    M.oshiraseru(f"直した版が届きました：{p['na']} の案 {x['n']} 番 {M.hito_no(x['daimei'])}（{p['repo']}）。もう一度、中身を全部読んで検品してください。" + M.HITO_CHUUI, p.get("ate", ""))
    M.okosu(p.get("ate", ""), "直した版が届きました。")


SAISOKU = 6 * 3600


def atosagyou(j: dict) -> None:
    """集めた後の仕事（門番の集める係から・3分ごと）。1つでつまずいても、次へ進む。"""
    import hyoushi
    import utsushi
    utsushi.tsunagu(M)
    hyoushi.tsunagu(M)
    for f, *a in ((hirou, j), (tsuzuki,), *((honryuu_miru, p) for p in hyou() if p.get("j") == "ok"), (utsushi.sugu, dt.datetime.now(M.JST)), (utsushi.mainichi, dt.datetime.now(M.JST)), (hyoushi.awaseru,)):
        try:
            f(*a)
        except Exception as e:
            M.log(f"プロジェクトの後の仕事でつまずき {f.__name__} {e!r}")
    for p in [p for p in hyou() if p.get("j") == "ok"]:
        for x in prs(p, j):
            rec = _y("an.json", {}).get(kid(p["id"], x["n"])) or {}
            try:
                if rec.get("nokori"):
                    katazuke(p, x["n"])
                if x["joutai"] == "kari" and x.get("sha") and (rec.get("e") or {}).get("sha") != x["sha"]:
                    e_toru(p, x)
                if x["joutai"] == "kari" and ima_no(p, x, rec)[0] == "kakunin":
                    naotta(p, x, rec)
                    m = rec.get("mita_machi") or {}
                    if m.get("sha") != x["sha"]:
                        an_kaku(p["id"], x["n"], mita_machi={"sha": x["sha"], "kara": time.time()})
                    elif not m.get("saisoku") and time.time() - m["kara"] > SAISOKU and 9 <= dt.datetime.now(M.JST).hour < 21:
                        an_kaku(p["id"], x["n"], mita_machi=dict(m, saisoku=True))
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
IMA_BAN: dict = {}  # 「今の版」を続けて開いた時に使い回す（ソフト → (時刻, 置き場)）


def tameshi_dasu(pid: str, n: int) -> str:
    """その版を取り出して、開くアドレスを返す。人の案は、主任が見た版だけ。"""
    p = pj(pid)
    if not p or p.get("j") != "ok" or p.get("tameshi") != "shizuka" or not tameshi_url():
        raise ValueError("この案は、画面では試せません。")
    s = {"repo": p["repo"]}
    x = next((x for x in prs(p) if x["n"] == n), None) if n else None
    if n and (not x or not (M.kenpin_zumi(p["repo"], n, x.get("sha", ""), x))):
        raise ValueError("主任の AI が確かめ終わると、試せるようになります。")
    t, b = IMA_BAN.get(pid, (0, None)) if not n else (time.time(), tameshi_basho(p, x["sha"]))
    if not b or time.time() - t > 60 or not (b / "_yoi").exists():
        if not TORIDASU.acquire(timeout=20):  # 並んで待たせると、門番のほかの仕事まで止まる
            raise ValueError("いま用意しています。少しして、もう一度どうぞ。")
        try:
            sha = x["sha"] if n else main_ban(p["repo"])
            if not n and honryuu_mada(p["repo"]):  # 版を決めた後に聞く（この後に入った物は、出す版には入っていない）
                raise ValueError("今の版は、主任の AI が確かめています。少しして、もう一度どうぞ。")
            m = M.mirror(s)
            r = subprocess.run(["git", "--git-dir", str(m), "rev-parse", "--verify", sha + "^{commit}"], capture_output=True, text=True, creationflags=M.NO_WINDOW, timeout=60)
            if r.returncode or r.stdout.strip() != sha:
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
                for f in [f for f in b.rglob("*") if f.suffix.lower() in (".gz", ".br") and f.is_file() and f.with_suffix("").exists()]:
                    f.unlink()  # 横に a.js.gz があると、aiohttp は a.js の代わりにそちらを渡す（主任が読んだ物と違う中身が開く）
                (b / "_yoi").write_text(M.ima(), encoding="utf-8")
            if not n:
                IMA_BAN[pid] = (time.time(), b)
        finally:
            TORIDASU.release()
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
    if not m or "\\" in m[2] or ":" in m[2] or m[2].startswith("/"):  # よその機械の共有の道を開きに行かせない（kai.py の shizuka と同じ）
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
        n = req.query.get("an", "0")
        return await yomu(req, lambda a: {"ok": True, "md": setsumei(a, req.match_info["pid"], int(n) if re.fullmatch(r"\d{1,6}", n) else 0)})

    async def r_rireki(req):
        return await yomu(req, lambda a: rireki_zenbu(req.match_info["pid"]))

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
            yaru_ = {"hairu": lambda: hairu(a, p, x.get("github", ""), x.get("kakunin") is True), "na_kettei": lambda: na_kettei(a, str(x.get("id", "")), str(x.get("github", "")), str(x.get("kettei", ""))), "hitokoto": lambda: hitokoto(a, p, n, str(x.get("bun", ""))), "torikesu": lambda: torikesu(a, p, n),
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
        except (json.JSONDecodeError, OSError, KeyError, RuntimeError, subprocess.TimeoutExpired) as e:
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
        a = kai.hito(req)
        if not a:
            raise web.HTTPFound("/kai/project/")
        if kai.tomari("tamesu:" + a["id"], 10, 60, 30):
            return kabuse(web.Response(status=429, text="続けて開きすぎです。少し待ってください。"))
        kai.sippai("tamesu:" + a["id"])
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
    r.add_get("/kai/project/api/rireki/{pid}", r_rireki)
    r.add_post("/kai/project/api/{shu}", kaku)
    r.add_get("/kai/project/e/{pid}.jpg", gazou)
    r.add_get(r"/kai/project/an/{pid}/{n:\d{1,6}}/{na:mae|ato}.jpg", gazou)
    r.add_get(r"/kai/project/tamesu/{pid}/{n:\d{1,6}}", tamesu)
