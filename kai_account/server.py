"""KAIアカウントの受け口（コア）：1つ作れば KAI の全部のアプリで使えるアカウント。

★原点（社長・2026-11-30）「…KAI のさ、アカウントを作ってさ、それを登録すれば、もうあと他のアプリに全部利用できるってやり方がいいんじゃないかな。」
                          「後ほどさ、お金とかでさ、還元するってなった時にさ、Google アカウント登録とかもさしといた方がいいのかな。」

動かし方: pythonw -I -X utf8 server.py              （127.0.0.1 の口で聞く・窓は出さない。門番 mon の /kai/… から中継される）
          python  -I -X utf8 server.py app_kagi <アプリ>  （アプリのサーバー用の鍵を作り、内緒の場所の secret に置く。値は画面に出さない）
外の道（門番が中継）：
  POST /kai/hairu     {id_token, saki: google|apple|shiken, nonce?, app?} → {kai_fuda, kai_id, exp, hajime_zumi}
  GET  /kai/kagi      KAI の札を確かめる公開の鍵（JWKS・Ed25519）。アプリのサーバーは手元で確かめる
  GET  /kai/watashi   （札）呼び名・性別・言葉・年代・承認・ベータの印・結んだアプリ
  POST /kai/watashi   （札）{yobina, seibetsu, kotoba, nendai, shounin:{ai_gakushuu, kangen}}
  POST /kai/watashi/musubu （札＋アプリの鍵）{app, uid} … そのアプリの今の uid を kai_id に結ぶ（アプリのサーバーが呼ぶ）
  GET  /kai/watashi/dare?app=&uid= （アプリの鍵）その uid に結ばれた kai_id
  GET  /kai/hajime?modori=…&kotoba=…#fuda=…  初めての時の1画面（6か国語）。済んだら modori へ戻る
お金の受け取り先は、今は持たない（還元を始める時に1回だけ聞く欄を足す）。メールは確かめの印（ハッシュ）だけ持ち、字のままでは残さない。
"""
from __future__ import annotations

import asyncio
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import sys
import time
import urllib.request
from pathlib import Path

KOKO = Path(__file__).resolve().parent
sys.path.insert(0, str(KOKO))
import fuda  # noqa: E402

from aiohttp import web  # noqa: E402

NAISHO = Path(os.environ.get("KAI_NAISHO", r"C:\cl\kai_shain_private"))
OKIBA = NAISHO / "kai_account"
SETTEI = OKIBA / "settei.json"
KOUZA = OKIBA / "kouza.json"
HIMITSU = OKIBA / "secret" / "kai_sign.json"
LOG = OKIBA / "kai_account.log"
JST = dt.timezone(dt.timedelta(hours=9))

SHOUNIN_HAN = "2026-11-30"          # 承認の文の版（文を変えたら上げる）
KOTOBA = ["ja", "en", "zh", "ko", "es", "vi"]
SEIBETSU = ["otoko", "onna", "sonota", "kotaenai"]
NENDAI = ["", "10", "20", "30", "40", "50", "60", "70"]
APP_NA = re.compile(r"^[a-z][a-z0-9_-]{1,30}$")

KITEI = {
    "port": 8811,
    "fuda_hi": 365,                  # KAI の札の長持ち（日）
    "saki": {},                      # 確かめ先の差し替え（fuda.KITEI_SAKI に上書き）
    "modori_ok": ["https://kailab.co.jp/", "https://shain.kailab.co.jp/", "jp.madbro.", "jp.madbrolab.",
                  "http://localhost:", "http://127.0.0.1:"],
    "beta": True,                    # 初めて入った時にベータの受付の表を見る
    "beta_shiken_fairu": "",         # 試験の時だけ：表の代わりに読む JSON（{mail: {apps, ...}}）
    "apps": {},                      # {アプリ: {"kagi_h": 鍵の sha256}}（server.py app_kagi で作る）
    "renda": 30,                     # 同じ人（IP）から 10分に何回まで入れるか
}


def ima_iso() -> str:
    return dt.datetime.now(JST).isoformat(timespec="seconds")


def log(s: str) -> None:
    try:
        OKIBA.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{ima_iso()} {s}\n")
    except OSError:
        pass


def rj(p: Path, d):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return d


def wj(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_suffix(p.suffix + ".tmp")
    t.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    if p.exists():
        shutil.copy2(p, p.with_suffix(p.suffix + ".1"))   # 1つ前を残す
    os.replace(t, p)


def settei() -> dict:
    s = dict(KITEI)
    s.update(rj(SETTEI, {}))
    return s


def himitsu() -> dict:
    """署名の種と、kai_id・メールの印を作る塩。無ければ作る（値はどこにも出さない）。"""
    h = rj(HIMITSU, None)
    if not h:
        h = {"seed": secrets.token_hex(32), "shio": secrets.token_hex(32), "furui": [], "tsukutta": ima_iso()}
        wj(HIMITSU, h)
        log("署名の鍵を新しく作った")
    return h


class Uke:
    def __init__(self):
        self.s = settei()
        self.h = himitsu()
        self.seed = bytes.fromhex(self.h["seed"])
        self.shio = bytes.fromhex(self.h["shio"])
        self.saki = fuda.saki_tsukuru(self.s)
        self.kagi = [fuda.jwk_of(self.seed)] + [k for k in self.h.get("furui", []) if isinstance(k, dict)]
        self.lock = asyncio.Lock()
        self.d = rj(KOUZA, None) or {"hito": {}, "iri": {}, "mail": {}, "app_uid": {}}
        self.renda: dict[str, list[float]] = {}

    # ── 印 ──
    def kai_id_tsukuru(self, iri: str) -> str:
        b = hmac.new(self.shio, ("id:" + iri).encode(), hashlib.sha256).digest()
        return "k_" + base64.b32encode(b[:10]).decode().lower()

    def mail_h(self, mail: str) -> str:
        return hmac.new(self.shio, ("mail:" + mail).encode(), hashlib.sha256).hexdigest()

    def hozon(self) -> None:
        wj(KOUZA, self.d)

    # ── ベータの印 ──
    def beta_sagasu(self, mail: str) -> dict | None:
        """ベータの受付の表にそのメールがあれば {apps, kikai, l, tameshi}。無ければ {}。見られなければ None（次に入った時にやり直す）。"""
        f = self.s.get("beta_shiken_fairu")
        if f:
            x = rj(Path(f), {}).get(mail)
            return dict(x, aru=True) if x else {"aru": False}
        uke = NAISHO / "beta_uketsuke"
        try:
            u = "https://script.google.com/macros/s/" + (uke / "deploy_id.txt").read_text().strip() + "/exec"
            key = json.loads((uke / "himitsu.json").read_text(encoding="utf-8"))["kanri_key"]
            body = json.dumps({"a": "kanri", "key": key, "cmd": "kai_sagasu", "mail": mail}).encode("utf-8")
            r = json.loads(urllib.request.urlopen(urllib.request.Request(u, data=body, headers={"Content-Type": "text/plain"}),
                                                  timeout=30).read().decode("utf-8"))
            return r if r.get("ok") else None
        except Exception as e:
            log(f"ベータの表を見られない {type(e).__name__}")
            return None

    # ── 入る ──
    def musubu_hito(self, kekka: dict, app: str) -> tuple[str, bool]:
        """確かめが通った人を kai_id に。戻り＝(kai_id, 新しく作ったか)。ロックの中で呼ぶ。"""
        iri = f"{kekka['saki']}:{kekka['sub']}"
        mh = self.mail_h(kekka["mail"]) if kekka["mail"] else ""
        d = self.d
        kid = d["iri"].get(iri)
        atarashii = False
        if not kid and mh and d["mail"].get(mh) in d["hito"]:
            kid = d["mail"][mh]                       # 同じ確かめ済みのメール＝同じ人（Google と Apple を結ぶ）
            log(f"{kid} に {kekka['saki']} を結んだ（同じメール）")
        if not kid:
            kid = self.kai_id_tsukuru(iri)
            while kid in d["hito"]:                   # 起きないはずだが念のため
                kid = self.kai_id_tsukuru(iri + secrets.token_hex(4))
            d["hito"][kid] = {"tsukutta": ima_iso(), "iri": [], "mail_h": [], "yobina": "", "seibetsu": "", "kotoba": "",
                              "nendai": "", "shounin": None, "beta": None, "beta_mita": False, "apps": {}, "hiraita": []}
            atarashii = True
            log(f"{kid} を作った（{kekka['saki']}）")
        h = d["hito"][kid]
        d["iri"][iri] = kid
        if iri not in h["iri"]:
            h["iri"].append(iri)
        if mh and mh not in h["mail_h"] and mh not in d["mail"]:
            h["mail_h"].append(mh)
            d["mail"][mh] = kid
        if app and APP_NA.match(app) and app not in h["hiraita"]:
            h["hiraita"].append(app)
        h["saigo"] = ima_iso()
        return kid, atarashii

    def mise(self, kid: str) -> dict:
        h = self.d["hito"][kid]
        return {"kai_id": kid, "yobina": h["yobina"], "seibetsu": h["seibetsu"], "kotoba": h["kotoba"], "nendai": h["nendai"],
                "shounin": h["shounin"], "beta": h["beta"], "apps": {a: v.get("uid") for a, v in h["apps"].items()},
                "hiraita": h["hiraita"], "iri": sorted({x.split(":", 1)[0] for x in h["iri"]}),
                "hajime_zumi": bool(h["shounin"] and h["yobina"]), "tsukutta": h["tsukutta"]}

    def fuda_kara(self, req: web.Request) -> str:
        a = req.headers.get("Authorization", "")
        if not a.startswith("Bearer "):
            raise fuda.Dame("fuda_nai")
        kid = fuda.kai_fuda_tashikameru(a[7:].strip(), self.kagi)
        if kid not in self.d["hito"]:
            raise fuda.Dame("hito_nai")
        return kid

    def app_kara(self, req: web.Request, app: str) -> bool:
        k = req.headers.get("X-KAI-App-Kagi", "")
        c = (self.s.get("apps") or {}).get(app) or {}
        return bool(k and c.get("kagi_h")) and hmac.compare_digest(hashlib.sha256(k.encode()).hexdigest(), c["kagi_h"])

    def renda_ok(self, req: web.Request) -> bool:
        ip = req.headers.get("Cf-Connecting-IP") or req.headers.get("X-KAI-IP") or (req.remote or "")
        ima = time.time()
        l = [t for t in self.renda.get(ip, []) if ima - t < 600]
        if len(l) >= int(self.s.get("renda", 30)):
            self.renda[ip] = l
            return False
        l.append(ima)
        self.renda[ip] = l
        if len(self.renda) > 5000:
            self.renda.clear()
        return True

    def modori_ok(self, u: str) -> bool:
        if not u or len(u) > 500 or any(c in u for c in "\r\n\t <>\"'\\"):
            return False
        return any(u.startswith(p) for p in self.s.get("modori_ok", []))


def kotae(d: dict, status: int = 200) -> web.Response:
    r = web.json_response(d, status=status, dumps=lambda x: json.dumps(x, ensure_ascii=False))
    r.headers["Cache-Control"] = "no-store"
    return r


@web.middleware
async def cors(req, handler):
    if req.method == "OPTIONS":
        r = web.Response(status=204)
    else:
        try:
            r = await handler(req)
        except web.HTTPException as e:
            e.headers["Access-Control-Allow-Origin"] = "*"
            raise
    # 札は Authorization で運ぶ（クッキーは使わない）ので、どの頁から呼ばれても横取りにはならない
    r.headers["Access-Control-Allow-Origin"] = "*"
    r.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type, X-KAI-App-Kagi"
    r.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    r.headers["Access-Control-Max-Age"] = "600"
    return r


async def yomu(req: web.Request) -> dict:
    try:
        d = await req.json()
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def tsukuru_app(U: Uke | None = None) -> web.Application:
    U = U or Uke()
    app = web.Application(client_max_size=64 * 1024, middlewares=[cors])
    app["U"] = U

    async def hairu(req):
        if not U.renda_ok(req):
            return kotae({"ok": False, "err": "renda"}, 429)
        d = await yomu(req)
        na = str(d.get("saki", ""))
        s = U.saki.get(na)
        if not s:
            return kotae({"ok": False, "err": "saki"}, 400)
        nonce = d.get("nonce")
        try:
            k = await asyncio.to_thread(s.tashikameru, str(d.get("id_token", "")), str(nonce) if nonce else None)
        except fuda.Dame as e:
            log(f"入れない {na} {e}")
            return kotae({"ok": False, "err": str(e)}, 503 if str(e) in ("junbi_mada", "kagi_torenai") else 401)
        async with U.lock:
            kid, atarashii = U.musubu_hito(k, str(d.get("app", "")))
            h = U.d["hito"][kid]
            mail = k["mail"]
            U.hozon()
        if U.s.get("beta") and mail and not h.get("beta_mita"):
            b = await asyncio.to_thread(U.beta_sagasu, mail)
            if b is not None:
                async with U.lock:
                    h["beta_mita"] = True
                    if b.get("aru"):
                        h["beta"] = {"shoki_tester": True, "apps": [a for a in b.get("apps", []) if APP_NA.match(str(a))],
                                     "tameshi": bool(b.get("tameshi")), "hiduke": ima_iso()}
                        if not h["kotoba"] and b.get("l") in KOTOBA:
                            h["kotoba"] = b["l"]
                        log(f"{kid} にベータの印を引き継いだ")
                    U.hozon()
        del mail
        tok, exp = fuda.kai_fuda_tsukuru(U.seed, kid, int(U.s.get("fuda_hi", 365)))
        m = U.mise(kid)
        return kotae({"ok": True, "kai_fuda": tok, "kai_id": kid, "exp": exp, "atarashii": atarashii,
                      "hajime_zumi": m["hajime_zumi"], "beta": m["beta"]})

    async def kagi(req):
        r = kotae({"keys": U.kagi})
        r.headers["Cache-Control"] = "public, max-age=3600"
        return r

    async def watashi(req):
        try:
            kid = U.fuda_kara(req)
        except fuda.Dame as e:
            return kotae({"ok": False, "err": str(e)}, 401)
        if req.method == "GET":
            return kotae(dict(U.mise(kid), ok=True))
        d = await yomu(req)
        mondai = []
        async with U.lock:
            h = U.d["hito"][kid]
            if "yobina" in d:
                y = re.sub(r"[\u0000-\u001f\u007f<>]", "", str(d["yobina"])).strip()[:30]
                if y:
                    h["yobina"] = y
                else:
                    mondai.append("yobina")
            for kagi_na, erabu in (("seibetsu", SEIBETSU), ("kotoba", KOTOBA), ("nendai", NENDAI)):
                if kagi_na in d:
                    if str(d[kagi_na]) in erabu:
                        h[kagi_na] = str(d[kagi_na])
                    else:
                        mondai.append(kagi_na)
            if "shounin" in d:
                sh = d["shounin"] if isinstance(d["shounin"], dict) else {}
                if isinstance(sh.get("ai_gakushuu"), bool) and isinstance(sh.get("kangen"), bool):
                    h["shounin"] = {"ai_gakushuu": sh["ai_gakushuu"], "kangen": sh["kangen"], "han": SHOUNIN_HAN, "hiduke": ima_iso()}
                    log(f"{kid} 承認 学習={sh['ai_gakushuu']} 還元={sh['kangen']}")
                else:
                    mondai.append("shounin")
            U.hozon()
        return kotae(dict(U.mise(kid), ok=not mondai, mondai=mondai), 200 if not mondai else 400)

    async def musubu(req):
        d = await yomu(req)
        app_na, uid = str(d.get("app", "")), str(d.get("uid", ""))[:120]
        if not APP_NA.match(app_na) or not uid:
            return kotae({"ok": False, "err": "app"}, 400)
        if not U.app_kara(req, app_na):
            return kotae({"ok": False, "err": "app_kagi"}, 403)
        try:
            kid = U.fuda_kara(req)
        except fuda.Dame as e:
            return kotae({"ok": False, "err": str(e)}, 401)
        key = f"{app_na}:{uid}"
        async with U.lock:
            moto = U.d["app_uid"].get(key)
            if moto and moto != kid:
                return kotae({"ok": False, "err": "betsu_no_hito"}, 409)
            h = U.d["hito"][kid]
            mae = (h["apps"].get(app_na) or {}).get("uid")
            if mae and mae != uid:
                U.d["app_uid"].pop(f"{app_na}:{mae}", None)   # 同じアプリで uid が替わった時は新しい方に結び直す
            h["apps"][app_na] = {"uid": uid, "hiduke": ima_iso()}
            U.d["app_uid"][key] = kid
            U.hozon()
        log(f"{kid} を {app_na} に結んだ")
        return kotae({"ok": True, "kai_id": kid})

    async def dare(req):
        app_na, uid = req.query.get("app", ""), req.query.get("uid", "")
        if not APP_NA.match(app_na) or not U.app_kara(req, app_na):
            return kotae({"ok": False, "err": "app_kagi"}, 403)
        return kotae({"ok": True, "kai_id": U.d["app_uid"].get(f"{app_na}:{uid}")})

    hajime_html = (KOKO / "hajime.html").read_text(encoding="utf-8")

    async def hajime(req):
        m = req.query.get("modori", "")
        m = m if U.modori_ok(m) else ""
        k = req.query.get("kotoba", "")
        k = k if k in KOTOBA else ""
        h = hajime_html.replace("__SETTEI__", json.dumps({"modori": m, "kotoba": k, "han": SHOUNIN_HAN}).replace("<", "\\u003c"))
        r = web.Response(text=h, content_type="text/html")
        r.headers["Cache-Control"] = "no-store"
        r.headers["X-Frame-Options"] = "DENY"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers["Content-Security-Policy"] = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                                "connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        return r

    async def genki(req):
        return kotae({"ok": True, "saki": {n: s.junbi() for n, s in U.saki.items()}, "hito": len(U.d["hito"])})

    app.router.add_post("/kai/hairu", hairu)
    app.router.add_get("/kai/kagi", kagi)
    app.router.add_route("GET", "/kai/watashi", watashi)
    app.router.add_route("POST", "/kai/watashi", watashi)
    app.router.add_post("/kai/watashi/musubu", musubu)
    app.router.add_get("/kai/watashi/dare", dare)
    app.router.add_get("/kai/hajime", hajime)
    app.router.add_get("/kai/hajime/", hajime)
    app.router.add_get("/kai/hairu/genki", genki)
    return app


def app_kagi(na: str) -> None:
    if not APP_NA.match(na):
        sys.exit("アプリの名前は小文字の英字で（例 kotodama）")
    k = "kak_" + secrets.token_urlsafe(32)
    s = rj(SETTEI, {})
    s.setdefault("apps", {})[na] = {"kagi_h": hashlib.sha256(k.encode()).hexdigest(), "tsukutta": ima_iso()}
    wj(SETTEI, s)
    p = OKIBA / "secret" / f"app_kagi_{na}.txt"
    p.write_text(k, encoding="utf-8")
    print(f"{na} の鍵を作りました（値は {p} に置きました。画面には出しません）。受け口を起こし直すと効きます。")


def main() -> None:
    if len(sys.argv) >= 3 and sys.argv[1] == "app_kagi":
        app_kagi(sys.argv[2])
        return
    s = settei()
    port = int(s.get("port", 8811))
    log(f"受け口を起こした（127.0.0.1:{port}）")
    web.run_app(tsukuru_app(), host="127.0.0.1", port=port, print=None, access_log=None)


if __name__ == "__main__":
    main()
