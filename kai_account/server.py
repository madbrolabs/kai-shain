"""KAIアカウントの受け口（コア）：1つ作れば KAI の全部のアプリで使えるアカウント。

★原点（社長・2026-11-30）
  「…KAI のさ、アカウントを作ってさ、それを登録すれば、もうあと他のアプリに全部利用できるってやり方がいいんじゃないかな。」
  「後ほどさ、お金とかでさ、還元するってなった時にさ、Google アカウント登録とかもさしといた方がいいのかな。」
  「じゃあ、あれかな、とりあえずさ、その会員アカウントで、登録させて、お金を受け取るときに Google アカウントで登録してもらう感じにするかね。」
  「様々な用途で使えるっていうふうにしといて、使用許諾を取っといた方が逆に二石二鳥なんじゃねえの？」

入り方：メールを書く → そのメールに6桁の番号が届く（会社の Google の Apps Script から・送り主 KAI Lab・6言葉）→ 番号を入れると入れる。
        パスワードは無い。番号は10分で切れる・5回まちがえたら作り直し・同じメールへの送りは1分に1回まで。
kai_id は受け口が作る中身の無い番号（k_＋16字）。確かめたメール1つに kai_id 1つ。

動かし方: pythonw -I -X utf8 server.py                    （127.0.0.1 の口で聞く・窓は出さない。門番 mon の /kai/… から中継される）
          python  -I -X utf8 server.py app_kagi <アプリ>   （アプリのサーバー用の鍵を作り、内緒の場所の secret に置く。値は画面に出さない）
外の道（門番が中継）：
  POST /kai/mail      {mail, kotoba}               → 番号をメールで送る
  POST /kai/hairu     {mail, bangou, app?}         → {kai_fuda, kai_id, exp, atarashii, hajime_zumi, beta}（アプリが自分の画面で入る時）
  GET  /kai/hajime?modori=&kotoba=&kagi=           → 共通の1画面（メール→番号→初めての人だけ呼び名・性別・言葉・承認）。
                                                      済むと modori#kari=<1回きりの引換券> へ戻る（kagi＝アプリの合言葉の sha256）
  POST /kai/kawasu    {kari, himitsu}              → 引換券と合言葉で KAI の札（引換券を横取りされても、合言葉が無ければ使えない）
  GET  /kai/kagi      KAI の札を確かめる公開の鍵（JWKS・Ed25519）。アプリのサーバーは手元で確かめる
  GET  /kai/watashi   （札）呼び名・性別・言葉・年代・承認・ベータの印・結んだアプリ
  POST /kai/watashi   （札）{yobina, seibetsu, kotoba, nendai, shounin:{kyouryoku}}
  POST /kai/watashi/musubu （札＋アプリの鍵）{app, uid} … そのアプリの今の uid を kai_id に結ぶ（アプリのサーバーが呼ぶ）
  GET  /kai/watashi/dare?app=&uid= （アプリの鍵）その uid に結ばれた kai_id
お金の受け取り先は、今は持たない（還元を始める時に Google アカウントを1回だけ結ぶ欄を足す）。
メールは字のままは残さない（確かめた印＝塩つきハッシュだけ）。番号も残さない（受け口の手元に、印だけを10分）。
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

DOUI_V = 1                          # 承認の文の版（文を変えたら上げる。版1＝2026-11-30 社長の決めの文）
KOTOBA = ["ja", "en", "zh", "ko", "es", "vi"]
SEIBETSU = ["otoko", "onna", "sonota", "kotaenai"]
NENDAI = ["", "10", "20", "30", "40", "50", "60", "70"]
APP_NA = re.compile(r"^[a-z][a-z0-9_-]{1,30}$")
MAIL_OK = re.compile(r"^[a-z0-9][a-z0-9._%+'-]*@[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*\.[a-z]{2,}$")

BANGOU_BYOU = 600        # 番号は10分で切れる
BANGOU_MACHIGAI = 5      # 5回まちがえたら作り直し
OKURI_KANKAKU = 60       # 同じメールへの送りは1分に1回まで
KARI_BYOU = 180          # 引換券は3分

KITEI = {
    "port": 8811,
    "fuda_hi": 365,                  # KAI の札の長持ち（日）
    "modori_ok": ["https://kailab.co.jp/", "https://shain.kailab.co.jp/", "jp.madbro.", "jp.madbrolab.",
                  "http://localhost:", "http://127.0.0.1:"],
    "beta": True,                    # 初めて入った時にベータの受付の表を見る
    "beta_shiken_fairu": "",         # 試験の時だけ：表の代わりに読む JSON（{mail: {apps, ...}}）
    "mail_shiken_fairu": "",         # 試験の時だけ：メールを送らずに、このファイルへ1行ずつ書く
    "apps": {},                      # {アプリ: {"kagi_h": 鍵の sha256}}（server.py app_kagi で作る）
    "renda": 30,                     # 同じ所（IP）から 10分に何回まで（番号の送り・入る）
    "mail_ip_jikan": 10,             # 同じ所（IP）から 1時間に何通まで番号を送るか
    "mail_jikan": 5,                 # 同じメールへ 1時間に何通まで
    "mail_nichi": 300,               # 全体で 1日に何通まで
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
    """署名の種と、メールの印を作る塩。無ければ作る（値はどこにも出さない）。"""
    h = rj(HIMITSU, None)
    if not h:
        h = {"seed": secrets.token_hex(32), "shio": secrets.token_hex(32), "furui": [], "tsukutta": ima_iso()}
        wj(HIMITSU, h)
        log("署名の鍵を新しく作った")
    return h


def mail_seiri(m) -> str:
    m = str(m or "").strip().lower()
    return m if 6 <= len(m) <= 254 and MAIL_OK.match(m) else ""


class Kazoe:
    """決まった時間の中で何回あったかを数える（覚えるのは手元だけ）。"""

    def __init__(self):
        self.d: dict[str, list[float]] = {}

    def ok(self, k: str, kai: int, byou: int) -> bool:
        ima = time.time()
        l = [t for t in self.d.get(k, []) if ima - t < byou]
        if len(l) >= kai:
            self.d[k] = l
            return False
        l.append(ima)
        self.d[k] = l
        if len(self.d) > 20000:
            self.d = {a: b for a, b in self.d.items() if b and ima - b[-1] < 3600}
        return True


class Uke:
    def __init__(self):
        self.s = settei()
        self.h = himitsu()
        self.seed = bytes.fromhex(self.h["seed"])
        self.shio = bytes.fromhex(self.h["shio"])
        self.kagi = [fuda.jwk_of(self.seed)] + [k for k in self.h.get("furui", []) if isinstance(k, dict)]
        self.lock = asyncio.Lock()
        self.d = rj(KOUZA, None) or {"hito": {}, "mail": {}, "app_uid": {}}
        self.kazoe = Kazoe()
        self.bangou: dict[str, dict] = {}   # メールの印 → {h: 番号の印, exp, machigai}
        self.kari: dict[str, dict] = {}     # 引換券の印 → {kai_id, kagi, exp}
        self.okutta: dict[str, float] = {}  # メールの印 → 最後に番号を送った時（使い終わっても1分は送らない）
        self.nichi = ["", 0]

    # ── 印 ──
    def mail_h(self, mail: str) -> str:
        return hmac.new(self.shio, ("mail:" + mail).encode(), hashlib.sha256).hexdigest()

    def bangou_h(self, mh: str, b: str) -> str:
        return hmac.new(self.shio, f"bangou:{mh}:{b}".encode(), hashlib.sha256).hexdigest()

    def hozon(self) -> None:
        wj(KOUZA, self.d)

    def ip(self, req: web.Request) -> str:
        return req.headers.get("Cf-Connecting-IP") or req.headers.get("X-KAI-IP") or (req.remote or "")

    # ── 番号のメール ──
    def mail_okuru(self, mail: str, bangou: str, kotoba: str) -> str:
        """番号をメールで送る。戻り＝"" なら送れた、それ以外は理由。"""
        f = self.s.get("mail_shiken_fairu")
        if f:
            with open(f, "a", encoding="utf-8") as fp:
                fp.write(json.dumps({"mail": mail, "bangou": bangou, "kotoba": kotoba}) + "\n")
            return ""
        uke = NAISHO / "beta_uketsuke"
        try:
            u = "https://script.google.com/macros/s/" + (uke / "deploy_id.txt").read_text().strip() + "/exec"
            key = json.loads((uke / "himitsu.json").read_text(encoding="utf-8"))["kanri_key"]
            body = json.dumps({"a": "kanri", "key": key, "cmd": "kai_bangou", "mail": mail, "bangou": bangou, "kotoba": kotoba}).encode()
            r = json.loads(urllib.request.urlopen(urllib.request.Request(u, data=body, headers={"Content-Type": "text/plain"}),
                                                  timeout=60).read().decode("utf-8"))
            return "" if r.get("ok") else str(r.get("err") or "okurenai")
        except Exception as e:
            log(f"番号のメールを送れない {type(e).__name__}")
            return "okurenai"

    # ── ベータの印 ──
    def beta_sagasu(self, mail: str) -> dict | None:
        """ベータの受付の表にそのメールがあれば {aru, apps, kikai, l, tameshi}。見られなければ None（次に入った時にやり直す）。"""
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

    # ── 人 ──
    def hito_tsukuru(self, mh: str, app: str) -> tuple[str, bool]:
        """確かめたメールの人を kai_id に。戻り＝(kai_id, 新しく作ったか)。ロックの中で呼ぶ。"""
        d = self.d
        kid = d["mail"].get(mh)
        atarashii = False
        if kid not in d["hito"]:
            kid = "k_" + base64.b32encode(secrets.token_bytes(10)).decode().lower()
            while kid in d["hito"]:
                kid = "k_" + base64.b32encode(secrets.token_bytes(10)).decode().lower()
            d["hito"][kid] = {"tsukutta": ima_iso(), "mail_h": mh, "yobina": "", "seibetsu": "", "kotoba": "", "nendai": "",
                              "shounin": None, "beta": None, "beta_mita": False, "apps": {}, "hiraita": []}
            d["mail"][mh] = kid
            atarashii = True
            log(f"{kid} を作った")
        h = d["hito"][kid]
        if app and APP_NA.match(app) and app not in h["hiraita"]:
            h["hiraita"].append(app)
        h["saigo"] = ima_iso()
        return kid, atarashii

    async def beta_tsunagu(self, kid: str, mail: str) -> None:
        h = self.d["hito"][kid]
        if not self.s.get("beta") or h.get("beta_mita"):
            return
        b = await asyncio.to_thread(self.beta_sagasu, mail)
        if b is None:
            return
        async with self.lock:
            h["beta_mita"] = True
            if b.get("aru"):
                h["beta"] = {"shoki_tester": True, "apps": [a for a in b.get("apps", []) if APP_NA.match(str(a))],
                             "tameshi": bool(b.get("tameshi")), "hiduke": ima_iso()}
                if not h["kotoba"] and b.get("l") in KOTOBA:
                    h["kotoba"] = b["l"]
                log(f"{kid} にベータの印を引き継いだ")
            self.hozon()

    def mise(self, kid: str) -> dict:
        h = self.d["hito"][kid]
        return {"kai_id": kid, "yobina": h["yobina"], "seibetsu": h["seibetsu"], "kotoba": h["kotoba"], "nendai": h["nendai"],
                "shounin": h["shounin"], "beta": h["beta"], "apps": {a: v.get("uid") for a, v in h["apps"].items()},
                "hiraita": h["hiraita"], "hajime_zumi": self.hajime_zumi(kid), "tsukutta": h["tsukutta"]}

    def hajime_zumi(self, kid: str) -> bool:
        h = self.d["hito"][kid]
        return bool(h["yobina"] and h["shounin"] and h["shounin"].get("doui_v") == DOUI_V)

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
        return self.kazoe.ok("ip:" + self.ip(req), int(self.s.get("renda", 30)), 600)

    def modori_ok(self, u: str) -> bool:
        if not u or len(u) > 500 or any(c in u for c in "\r\n\t <>\"'\\`"):
            return False
        return any(u.startswith(p) for p in self.s.get("modori_ok", []))

    def fuda_dasu(self, kid: str, atarashii: bool) -> dict:
        tok, exp = fuda.kai_fuda_tsukuru(self.seed, kid, int(self.s.get("fuda_hi", 365)))
        m = self.mise(kid)
        return {"ok": True, "kai_fuda": tok, "kai_id": kid, "exp": exp, "atarashii": atarashii,
                "hajime_zumi": m["hajime_zumi"], "beta": m["beta"]}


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

    async def mail(req):
        """番号をメールで送る。"""
        if not U.renda_ok(req):
            return kotae({"ok": False, "err": "renda"}, 429)
        d = await yomu(req)
        m = mail_seiri(d.get("mail"))
        if not m:
            return kotae({"ok": False, "err": "mail"}, 400)
        k = str(d.get("kotoba", ""))
        k = k if k in KOTOBA else "ja"
        mh = U.mail_h(m)
        ima = time.time()
        t0 = U.okutta.get(mh, 0)
        if ima - t0 < OKURI_KANKAKU:
            return kotae({"ok": False, "err": "mada", "ato": int(OKURI_KANKAKU - (ima - t0)) + 1}, 429)
        if not U.kazoe.ok("mail:" + mh, int(U.s.get("mail_jikan", 5)), 3600) or \
                not U.kazoe.ok("mip:" + U.ip(req), int(U.s.get("mail_ip_jikan", 10)), 3600):
            return kotae({"ok": False, "err": "renda"}, 429)
        kyou = dt.datetime.now(JST).strftime("%Y%m%d")
        if U.nichi[0] != kyou:
            U.nichi = [kyou, 0]
        if U.nichi[1] >= int(U.s.get("mail_nichi", 300)):
            return kotae({"ok": False, "err": "kyou"}, 429)
        b = f"{secrets.randbelow(1000000):06d}"
        U.bangou[mh] = {"h": U.bangou_h(mh, b), "exp": ima + BANGOU_BYOU, "machigai": 0}
        U.okutta[mh] = ima
        try:
            err = await asyncio.to_thread(U.mail_okuru, m, b, k)
        except Exception as e:
            log(f"番号のメールを送れない {type(e).__name__}")
            err = "okurenai"
        del b
        if err:
            U.bangou.pop(mh, None)
            U.okutta.pop(mh, None)
            return kotae({"ok": False, "err": err}, 503 if err in ("okurenai", "google") else 429)
        U.nichi[1] += 1
        if len(U.bangou) > 5000:
            U.bangou = {a: v for a, v in U.bangou.items() if v["exp"] > ima}
            U.okutta = {a: v for a, v in U.okutta.items() if ima - v < OKURI_KANKAKU}
        return kotae({"ok": True, "byou": BANGOU_BYOU})

    def bangou_miru(m: str, b: str) -> str:
        """番号を確かめる。戻り＝"" なら通った、それ以外は理由。"""
        mh = U.mail_h(m)
        x = U.bangou.get(mh)
        if not x:
            return "bangou_nai"
        if x["exp"] < time.time():
            U.bangou.pop(mh, None)
            return "kireta"
        if not re.fullmatch(r"[0-9]{6}", b) or not hmac.compare_digest(U.bangou_h(mh, b), x["h"]):
            x["machigai"] += 1
            if x["machigai"] >= BANGOU_MACHIGAI:
                U.bangou.pop(mh, None)
                return "tsukurinaoshi"
            return "chigau"
        U.bangou.pop(mh, None)   # 1回きり
        return ""

    async def hairu_naka(d: dict, req) -> tuple[str, bool, str]:
        m = mail_seiri(d.get("mail"))
        if not m:
            return "", False, "mail"
        err = bangou_miru(m, str(d.get("bangou", "")).strip())
        if err:
            return "", False, err
        async with U.lock:
            kid, atarashii = U.hito_tsukuru(U.mail_h(m), str(d.get("app", "")))
            U.hozon()
        await U.beta_tsunagu(kid, m)
        return kid, atarashii, ""

    async def hairu(req):
        """アプリが自分の画面で入る時：メールと番号 → KAI の札。"""
        if not U.renda_ok(req):
            return kotae({"ok": False, "err": "renda"}, 429)
        d = await yomu(req)
        kid, atarashii, err = await hairu_naka(d, req)
        if err:
            return kotae({"ok": False, "err": err, "nokori": nokori(d)}, 400 if err == "mail" else 401)
        return kotae(U.fuda_dasu(kid, atarashii))

    def nokori(d: dict) -> int:
        m = mail_seiri(d.get("mail"))
        x = U.bangou.get(U.mail_h(m)) if m else None
        return BANGOU_MACHIGAI - x["machigai"] if x else 0

    async def gamen_hairu(req):
        """共通の画面から：メールと番号 → 札（画面の中だけで使う）。引換券は画面が済んだ時に /kai/gamen/kari で作る。"""
        if not U.renda_ok(req):
            return kotae({"ok": False, "err": "renda"}, 429)
        d = await yomu(req)
        kid, atarashii, err = await hairu_naka(d, req)
        if err:
            return kotae({"ok": False, "err": err, "nokori": nokori(d)}, 400 if err == "mail" else 401)
        return kotae(U.fuda_dasu(kid, atarashii))

    async def gamen_kari(req):
        """共通の画面が済んだ時：札（画面が持っている）と kagi → 1回きりの引換券。"""
        try:
            kid = U.fuda_kara(req)
        except fuda.Dame as e:
            return kotae({"ok": False, "err": str(e)}, 401)
        d = await yomu(req)
        kagi = str(d.get("kagi", ""))
        if not re.fullmatch(r"[0-9a-f]{64}", kagi):
            return kotae({"ok": False, "err": "kagi"}, 400)
        kari = secrets.token_urlsafe(24)
        ima = time.time()
        U.kari = {a: v for a, v in U.kari.items() if v["exp"] > ima}
        U.kari[hashlib.sha256(kari.encode()).hexdigest()] = {"kai_id": kid, "kagi": kagi, "exp": ima + KARI_BYOU}
        return kotae({"ok": True, "kari": kari})

    async def kawasu(req):
        """アプリ：引換券＋合言葉 → KAI の札。"""
        if not U.renda_ok(req):
            return kotae({"ok": False, "err": "renda"}, 429)
        d = await yomu(req)
        x = U.kari.pop(hashlib.sha256(str(d.get("kari", "")).encode()).hexdigest(), None)
        if not x or x["exp"] < time.time():
            return kotae({"ok": False, "err": "kari"}, 401)
        if not hmac.compare_digest(hashlib.sha256(str(d.get("himitsu", "")).encode()).hexdigest(), x["kagi"]):
            return kotae({"ok": False, "err": "himitsu"}, 401)
        return kotae(U.fuda_dasu(x["kai_id"], False))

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
                if isinstance(sh.get("kyouryoku"), bool):
                    h["shounin"] = {"kyouryoku": sh["kyouryoku"], "doui_v": DOUI_V, "hiduke": ima_iso()}
                    log(f"{kid} 承認 協力={sh['kyouryoku']} 版{DOUI_V}")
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
        kg = req.query.get("kagi", "")
        kg = kg if re.fullmatch(r"[0-9a-f]{64}", kg) else ""
        a = req.query.get("app", "")
        a = a if APP_NA.match(a) else ""
        h = hajime_html.replace("__SETTEI__", json.dumps({"modori": m, "kotoba": k, "kagi": kg, "app": a, "doui_v": DOUI_V}).replace("<", "\\u003c"))
        r = web.Response(text=h, content_type="text/html")
        r.headers["Cache-Control"] = "no-store"
        r.headers["X-Frame-Options"] = "DENY"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers["Content-Security-Policy"] = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                                "connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        return r

    async def genki(req):
        return kotae({"ok": True, "hito": len(U.d["hito"]), "mail": "shiken" if U.s.get("mail_shiken_fairu") else "gas"})

    app.router.add_post("/kai/mail", mail)
    app.router.add_post("/kai/hairu", hairu)
    app.router.add_get("/kai/hairu/genki", genki)
    app.router.add_post("/kai/kawasu", kawasu)
    app.router.add_get("/kai/kagi", kagi)
    app.router.add_route("GET", "/kai/watashi", watashi)
    app.router.add_route("POST", "/kai/watashi", watashi)
    app.router.add_post("/kai/watashi/musubu", musubu)
    app.router.add_get("/kai/watashi/dare", dare)
    app.router.add_get("/kai/hajime", hajime)
    app.router.add_get("/kai/hajime/", hajime)
    app.router.add_post("/kai/hajime/hairu", gamen_hairu)
    app.router.add_post("/kai/hajime/kari", gamen_kari)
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
