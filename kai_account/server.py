"""KAIアカウントの受け口（コア）：1つ作れば KAI の全部のアプリで使えるアカウント。

★原点（社長・2026-11-30）
  「…KAI のさ、アカウントを作ってさ、それを登録すれば、もうあと他のアプリに全部利用できるってやり方がいいんじゃないかな。」
  「後ほどさ、お金とかでさ、還元するってなった時にさ、Google アカウント登録とかもさしといた方がいいのかな。」
  「じゃあ、あれかな、とりあえずさ、その会員アカウントで、登録させて、お金を受け取るときに Google アカウントで登録してもらう感じにするかね。」
  「様々な用途で使えるっていうふうにしといて、使用許諾を取っといた方が逆に二石二鳥なんじゃねえの？」

入り方：ID＝メール＋パスワード（8字以上）。パスワードは scrypt（塩つき）の印だけを残す。5回まちがえたら15分待ち。同じメールで2つ目は作れない。
        ブラウザ・アプリにパスワードを覚えさせて、次からはほぼ自動で入る。
        忘れた時だけ、メールに届く6桁の番号（会社の Google の Apps Script から・送り主 KAI Lab・6言葉）→ 新しいパスワード。
入りっぱなし：短い札（Ed25519・既定1時間・各アプリのサーバーが手元で確かめる）＋長持ちの更新の札（端末だけが持つ）。
        更新の札は使うたびに新しい物に替わり、古い物は効かない。古い物がもう一度来たら（盗まれた印）その人の更新の札を全部止める。
        使うたびに期限が延び、使わなくても2年は残る。「出る」とパスワードの作り直しで、その人の更新の札を全部止める。
kai_id は受け口が作る中身の無い番号（k_＋16字）。メール1つに kai_id 1つ。

動かし方: pythonw -I -X utf8 server.py                    （127.0.0.1 の口で聞く・窓は出さない。門番 mon の /kai/… から中継される）
          python  -I -X utf8 server.py app_kagi <アプリ>   （アプリのサーバー用の鍵を作り、内緒の場所の secret に置く。値は画面に出さない）
          python  -I -X utf8 server.py kura_kagi           （声の倉庫の鍵を作り、secret/kura_kagi.txt に置く）
外の道（門番が中継）：
  POST /kai/tsukuru   {mail, password, app?, kotoba?}   → {kai_fuda, koushin, kai_id, exp, atarashii, hajime_zumi, beta}
  POST /kai/hairu     {mail, password, app?}            → 同じ（違えば chigau・待ちは matsu）
  POST /kai/koushin   {koushin, app?}                   → 新しい短い札と新しい更新の札（人には何も見せずに部品が呼ぶ）
  POST /kai/deru      {koushin} か 札                    → その人の更新の札を全部止める
  POST /kai/taikai    札＋{password}                     → 退会：台帳からその人を消す（更新の札・アプリとの結びも全部）
  POST /kai/mail      {mail, kotoba}                     → 忘れた時の6桁の番号をメールで送る（アカウントがある時だけ・答えはいつも同じ）
  POST /kai/naosu     {mail, bangou, password}           → 新しいパスワード（更新の札は全部止め、新しい札を返す）
  GET  /kai/hajime?modori=&kagi=&app=&kotoba=           → 共通の1画面（入る／作る／忘れた・初めての人だけ呼び名など）。済むと modori#kari= へ
  POST /kai/kawasu    {kari, himitsu}                    → 引換券と合言葉で札（短い札＋更新の札）
  GET  /kai/kagi      KAI の札を確かめる公開の鍵（JWKS・Ed25519）
  GET/POST /kai/watashi（札）・POST /kai/watashi/musubu（札＋アプリの鍵）・GET /kai/watashi/dare（アプリの鍵）
内の道（127.0.0.1 だけ・門番には載せない）：GET /kura/hito?kazu=&tsugi=・GET /kura/hito/<kai_id>（声の倉庫の鍵 X-Kura-Kagi）
  （/kai/tsukuru・/kai/hairu・/kai/naosu に koushin:false を付けると更新の札を出さない＝共通の画面の中だけで使う時）
お金の受け取り先は、今は持たない（還元を始める時に Google アカウントを1回だけ結ぶ欄を足す）。
パスワード・番号・更新の札は字のままは残さない（印だけ）。メールは暗号化した台帳の中に元の字で持つ（探すのは HMAC の印）。
台帳（kouza.kai）は AES-256-GCM で暗号化して置く。鍵は secret の鍵ファイルに別置き（PC に縛らない・kakushi.py）。中にはメールの元の字も持つ。
毎日の控えは hikae.py（暗号化のまま G: へ・7世代。鍵の控えは別のフォルダ）。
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
import kakushi  # noqa: E402

from aiohttp import web  # noqa: E402

NAISHO = Path(os.environ.get("KAI_NAISHO", r"C:\cl\kai_shain_private"))
OKIBA = NAISHO / "kai_account"
SETTEI = OKIBA / "settei.json"
KOUZA = OKIBA / "kouza.kai"                          # 台帳（AES-256-GCM で暗号化・kakushi.py）
KOUZA_MOTO = OKIBA / "kouza.json"                    # 前の形（平文）。あれば読んで、次に書く時に暗号化へ移して消す
DAICHOU_KAGI = OKIBA / "secret" / "daichou_kagi.txt"  # 台帳の鍵ファイル（PC に縛らない・控えは hikae.py が別のフォルダへ）
HIMITSU = OKIBA / "secret" / "kai_sign.json"
LOG = OKIBA / "kai_account.log"
JST = dt.timezone(dt.timedelta(hours=9))

DOUI_V = 1                          # 承認の文の版（文を変えたら上げる。版1＝2026-11-30 社長の決めの文）
KOTOBA = ["ja", "en", "zh", "ko", "es", "vi"]
SEIBETSU = ["otoko", "onna", "sonota", "kotaenai"]
NENDAI = ["", "10", "20", "30", "40", "50", "60", "70"]
APP_NA = re.compile(r"^[a-z][a-z0-9_-]{1,30}$")
MAIL_OK = re.compile(r"^[a-z0-9][a-z0-9._%+'-]*@[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*\.[a-z]{2,}$")

PW_MIN, PW_MAX = 8, 200
BANGOU_BYOU = 600        # 忘れた時の番号は10分で切れる
BANGOU_MACHIGAI = 5      # 5回まちがえたら作り直し
OKURI_KANKAKU = 60       # 同じメールへの送りは1分に1回まで
KARI_BYOU = 180          # 引換券は3分
TSUKATTA_BYOU = 7 * 86400  # 使い終えた更新の札の印は、使い回しを見つけるために1週間残す

KITEI = {
    "port": 8811,
    "fuda_byou": 3600,               # 短い札の長さ（秒）
    "koushin_hi": 730,               # 更新の札：最後に使ってから何日残すか（使うたびに延びる）
    "machigai_kai": 5,               # パスワードを何回まちがえたら待たせるか
    "machigai_byou": 900,            # 待ち（秒）
    "scrypt_n": 2 ** 15,             # パスワードの印の重さ（試験だけ軽くする）
    "modori_ok": ["https://kailab.co.jp/", "https://shain.kailab.co.jp/", "jp.madbro.", "jp.madbrolab.",
                  "http://localhost:", "http://127.0.0.1:"],
    "beta": True,                    # 作った時・入った時にベータの受付の表を見る（見られたら以後は見ない）
    "beta_shiken_fairu": "",         # 試験の時だけ：表の代わりに読む JSON（{mail: {apps, ...}}）
    "mail_shiken_fairu": "",         # 試験の時だけ：メールを送らずに、このファイルへ1行ずつ書く
    "apps": {},                      # {アプリ: {"kagi_h": 鍵の sha256}}（server.py app_kagi で作る）
    "kura": {},                      # 声の倉庫の鍵 {"kagi_h": 鍵の sha256}（server.py kura_kagi で作る）
    "renda": 30,                     # 同じ所（IP）から 10分に何回まで（入る・作る・番号・作り直し）
    "tsukuru_ip_nichi": 20,          # 同じ所（IP）から 1日に何人まで作れるか
    "mail_jikan": 5,                 # 同じメールへ 1時間に何通まで
    "mail_ip_jikan": 10,             # 同じ所（IP）から 1時間に何通まで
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


def pw_ok(p) -> str:
    p = p if isinstance(p, str) else ""
    return p if PW_MIN <= len(p) <= PW_MAX else ""


def pw_in(pw: str, n: int) -> dict:
    """パスワードの印（scrypt・塩つき）。パスワードそのものは残さない。"""
    shio = secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode("utf-8"), salt=shio, n=n, r=8, p=1, maxmem=128 * 1024 * 1024, dklen=32)
    return {"k": "scrypt", "n": n, "r": 8, "p": 1, "s": shio.hex(), "h": h.hex()}


def pw_au(pw: str, x: dict) -> bool:
    try:
        h = hashlib.scrypt(pw.encode("utf-8"), salt=bytes.fromhex(x["s"]), n=int(x["n"]), r=int(x["r"]), p=int(x["p"]),
                           maxmem=128 * 1024 * 1024, dklen=32)
        return hmac.compare_digest(h.hex(), str(x["h"]))
    except Exception:
        return False


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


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
            self.d = {a: b for a, b in self.d.items() if b and ima - b[-1] < 86400}
        return True


class Uke:
    def __init__(self):
        self.s = settei()
        self.h = himitsu()
        self.seed = bytes.fromhex(self.h["seed"])
        self.shio = bytes.fromhex(self.h["shio"])
        self.kagi = [fuda.jwk_of(self.seed)] + [k for k in self.h.get("furui", []) if isinstance(k, dict)]
        self.lock = asyncio.Lock()
        self.daichou = kakushi.Daichou(KOUZA, DAICHOU_KAGI, KOUZA_MOTO)
        try:
            self.d = self.daichou.yomu() or {}   # 開けない時は起きない（空の台帳で上書きしないため）
        except Exception as e:
            log(f"台帳を開けないので止まった {type(e).__name__} {e}")
            raise
        if self.daichou.utsushi == "utsushita":
            log("台帳の鍵を DPAPI の形から鍵ファイルの形へ移した（前の台帳と鍵は _bak に残した）")
            try:
                import hikae
                hikae.OKIBA = OKIBA
                hikae.hikae(hikae.basho())
                log("G: の鍵の控えを新しい形（鍵ファイル）に書き直した")
            except Exception as e:
                log(f"鍵の控えを書き直せなかった {type(e).__name__}（次の毎日の控えでもう一度）")
        elif self.daichou.utsushi == "dame":
            log("台帳の鍵を鍵ファイルの形へ移せなかったので、元の形（DPAPI）のまま動く")
        for k in ("hito", "mail", "app_uid", "koushin"):
            self.d.setdefault(k, {})
        self.kazoe = Kazoe()
        self.machigai: dict[str, list] = {}  # メールの印 → [まちがい回数, 待ちが明ける時]
        self.bangou: dict[str, dict] = {}   # メールの印 → {h: 番号の印, exp, machigai}（忘れた時）
        self.okutta: dict[str, float] = {}  # メールの印 → 最後に番号を送った時
        self.kari: dict[str, dict] = {}     # 引換券の印 → {kai_id, kagi, exp}
        self.nichi = ["", 0]

    # ── 印 ──
    def mail_h(self, mail: str) -> str:
        return hmac.new(self.shio, ("mail:" + mail).encode(), hashlib.sha256).hexdigest()

    def bangou_h(self, mh: str, b: str) -> str:
        return hmac.new(self.shio, f"bangou:{mh}:{b}".encode(), hashlib.sha256).hexdigest()

    def hozon(self) -> None:
        self.daichou.kaku(self.d)   # 暗号化した一時ファイル → 1つ前を .1 に → os.replace（平文はディスクに書かない）

    def ip(self, req: web.Request) -> str:
        return req.headers.get("Cf-Connecting-IP") or req.headers.get("X-KAI-IP") or (req.remote or "")

    # ── 外（Apps Script）──
    def gas(self, d: dict, byou: int) -> dict | None:
        uke = NAISHO / "beta_uketsuke"
        try:
            u = "https://script.google.com/macros/s/" + (uke / "deploy_id.txt").read_text().strip() + "/exec"
            key = json.loads((uke / "himitsu.json").read_text(encoding="utf-8"))["kanri_key"]
            body = json.dumps(dict(d, a="kanri", key=key)).encode("utf-8")
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, data=body, headers={"Content-Type": "text/plain"}),
                                                     timeout=byou).read().decode("utf-8"))
        except Exception as e:
            log(f"Apps Script に届かない {d.get('cmd')} {type(e).__name__}")
            return None

    def mail_okuru(self, mail: str, bangou: str, kotoba: str) -> str:
        """忘れた時の番号をメールで送る。戻り＝"" なら送れた、それ以外は理由。"""
        f = self.s.get("mail_shiken_fairu")
        if f:
            with open(f, "a", encoding="utf-8") as fp:
                fp.write(json.dumps({"mail": mail, "bangou": bangou, "kotoba": kotoba}) + "\n")
            return ""
        r = self.gas({"cmd": "kai_bangou", "mail": mail, "bangou": bangou, "kotoba": kotoba}, 60)
        return "okurenai" if r is None else ("" if r.get("ok") else str(r.get("err") or "okurenai"))

    def beta_sagasu(self, mail: str) -> dict | None:
        """ベータの受付の表にそのメールがあれば {aru, apps, kikai, l, tameshi}。見られなければ None（次に入った時にやり直す）。"""
        f = self.s.get("beta_shiken_fairu")
        if f:
            x = rj(Path(f), {}).get(mail)
            return dict(x, aru=True) if x else {"aru": False}
        r = self.gas({"cmd": "kai_sagasu", "mail": mail}, 30)
        return r if r and r.get("ok") else None

    # ── 人 ──
    def hito_tsukuru(self, mh: str, pw_shirushi: dict, app: str, kotoba: str, mail: str = "") -> str:
        """ロックの中で呼ぶ。"""
        d = self.d
        kid = "k_" + base64.b32encode(secrets.token_bytes(10)).decode().lower()
        while kid in d["hito"]:
            kid = "k_" + base64.b32encode(secrets.token_bytes(10)).decode().lower()
        d["hito"][kid] = {"tsukutta": ima_iso(), "mail": mail, "mail_h": mh, "pw": pw_shirushi,
                          "yobina": "", "seibetsu": "", "kotoba": kotoba if kotoba in KOTOBA else "", "nendai": "",
                          "shounin": None, "beta": None, "beta_mita": False, "apps": {}, "hiraita": []}
        d["mail"][mh] = kid
        self.hiraku(kid, app)
        log(f"{kid} を作った")
        return kid

    def hiraku(self, kid: str, app: str) -> None:
        h = self.d["hito"][kid]
        if app and APP_NA.match(app) and app not in h["hiraita"]:
            h["hiraita"].append(app)
        h["saigo"] = ima_iso()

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

    # ── 札 ──
    def fuda_kara(self, req: web.Request) -> str:
        a = req.headers.get("Authorization", "")
        if not a.startswith("Bearer "):
            raise fuda.Dame("fuda_nai")
        kid = fuda.kai_fuda_tashikameru(a[7:].strip(), self.kagi)
        if kid not in self.d["hito"]:
            raise fuda.Dame("hito_nai")
        return kid

    def koushin_dasu(self, kid: str, fam: str = "") -> str:
        """新しい更新の札を作る（ロックの中で呼ぶ）。台帳には印だけ。"""
        t = "kak1." + secrets.token_urlsafe(32)
        self.d["koushin"][sha(t)] = {"kai_id": kid, "fam": fam or secrets.token_hex(8), "tsukatta": False,
                                     "exp": int(time.time()) + int(self.s["koushin_hi"]) * 86400, "hiduke": ima_iso()}
        return t

    def koushin_tomeru(self, kid: str) -> int:
        """その人の更新の札を全部止める（ロックの中で呼ぶ）。"""
        ks = [k for k, v in self.d["koushin"].items() if v["kai_id"] == kid]
        for k in ks:
            del self.d["koushin"][k]
        return len(ks)

    def koushin_soji(self) -> None:
        ima = time.time()
        self.d["koushin"] = {k: v for k, v in self.d["koushin"].items() if v["exp"] > ima}

    def fuda_dasu(self, kid: str, atarashii: bool, koushin: str | None) -> dict:
        tok, exp = fuda.kai_fuda_tsukuru(self.seed, kid, int(self.s["fuda_byou"]))
        m = self.mise(kid)
        r = {"ok": True, "kai_fuda": tok, "kai_id": kid, "exp": exp, "atarashii": atarashii,
             "hajime_zumi": m["hajime_zumi"], "beta": m["beta"]}
        if koushin:
            r["koushin"] = koushin
        return r

    # ── 声の倉庫の読む口 ──
    def kura_kara(self, req: web.Request) -> bool:
        """127.0.0.1 から・中継の印が無く・倉庫の鍵が合う時だけ。"""
        if (req.remote or "") not in ("127.0.0.1", "::1") or req.headers.get("Cf-Connecting-IP") or req.headers.get("X-KAI-IP"):
            return False
        k = req.headers.get("X-Kura-Kagi", "")
        c = self.s.get("kura") or {}
        return bool(k and c.get("kagi_h")) and hmac.compare_digest(sha(k), c["kagi_h"])

    def kura_mise(self, kid: str) -> dict:
        """倉庫へ渡す1人分。パスワードの印・更新の札・HMAC の印は出さない。"""
        h = self.d["hito"][kid]
        apps = [{"app": a, "musunda": (h["apps"].get(a) or {}).get("hiduke")} for a in h.get("hiraita", [])]
        apps += [{"app": a, "musunda": v.get("hiduke")} for a, v in h.get("apps", {}).items() if a not in h.get("hiraita", [])]
        sh = h.get("shounin")
        return {"kai_id": kid, "mail": h.get("mail", ""), "yobina": h.get("yobina", ""), "seibetsu": h.get("seibetsu", ""),
                "nendai": h.get("nendai", ""), "kotoba": h.get("kotoba", ""), "apps": apps,
                "shounin": {"kyouryoku": sh["kyouryoku"], "doui_v": sh["doui_v"], "hiduke": sh["hiduke"]} if sh else None,
                "tsukutta": h.get("tsukutta", ""), "saigo": h.get("saigo", "")}

    def app_kara(self, req: web.Request, app: str) -> bool:
        k = req.headers.get("X-KAI-App-Kagi", "")
        c = (self.s.get("apps") or {}).get(app) or {}
        return bool(k and c.get("kagi_h")) and hmac.compare_digest(sha(k), c["kagi_h"])

    def renda_ok(self, req: web.Request) -> bool:
        return self.kazoe.ok("ip:" + self.ip(req), int(self.s.get("renda", 30)), 600)

    def modori_ok(self, u: str) -> bool:
        if not u or len(u) > 500 or any(c in u for c in "\r\n\t <>\"'\\`"):
            return False
        return any(u.startswith(p) for p in self.s.get("modori_ok", []))

    # ── パスワードのまちがいの待ち ──
    def matsu(self, mh: str) -> int:
        x = self.machigai.get(mh)
        return max(1, int(x[1] - time.time()) + 1) if x and x[1] > time.time() else 0

    def machigaeta(self, mh: str) -> None:
        x = self.machigai.setdefault(mh, [0, 0])
        x[0] += 1
        if x[0] >= int(self.s["machigai_kai"]):
            self.machigai[mh] = [0, time.time() + int(self.s["machigai_byou"])]
            log("パスワードのまちがいが続いたので待たせた")
        if len(self.machigai) > 20000:
            ima = time.time()
            self.machigai = {a: v for a, v in self.machigai.items() if v[1] > ima or v[0]}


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
    # 札は Authorization か本文で運ぶ（クッキーは使わない）ので、どの頁から呼ばれても横取りにはならない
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
    n = lambda: int(U.s["scrypt_n"])  # noqa: E731
    dami = pw_in("kai-dami-no-pasuwado", n())   # 無いメールでも同じだけ時間をかける（あるかどうかを外に見せない）

    def koushin_iru(d: dict) -> bool:
        return d.get("koushin") is not False     # 共通の画面は false（画面の中だけで使う短い札だけ）

    async def tsukuru(req):
        if not U.renda_ok(req):
            return kotae({"ok": False, "err": "renda"}, 429)
        d = await yomu(req)
        m, pw = mail_seiri(d.get("mail")), pw_ok(d.get("password"))
        if not m:
            return kotae({"ok": False, "err": "mail"}, 400)
        if not pw:
            return kotae({"ok": False, "err": "password_mijikai", "min": PW_MIN}, 400)
        mh = U.mail_h(m)
        if mh in U.d["mail"]:
            return kotae({"ok": False, "err": "aru"}, 409)
        if not U.kazoe.ok("tsukuru:" + U.ip(req), int(U.s.get("tsukuru_ip_nichi", 20)), 86400):
            return kotae({"ok": False, "err": "renda"}, 429)
        shirushi = await asyncio.to_thread(pw_in, pw, n())
        async with U.lock:
            if mh in U.d["mail"]:
                return kotae({"ok": False, "err": "aru"}, 409)
            kid = U.hito_tsukuru(mh, shirushi, str(d.get("app", "")), str(d.get("kotoba", "")), m)
            k = U.koushin_dasu(kid) if koushin_iru(d) else None
            U.hozon()
        await U.beta_tsunagu(kid, m)
        return kotae(U.fuda_dasu(kid, True, k))

    async def hairu(req):
        if not U.renda_ok(req):
            return kotae({"ok": False, "err": "renda"}, 429)
        d = await yomu(req)
        m = mail_seiri(d.get("mail"))
        pw = d.get("password") if isinstance(d.get("password"), str) else ""
        if not m or not pw:
            return kotae({"ok": False, "err": "chigau"}, 401)
        mh = U.mail_h(m)
        w = U.matsu(mh)
        if w:
            return kotae({"ok": False, "err": "matsu", "ato": w}, 429)
        kid = U.d["mail"].get(mh)
        x = U.d["hito"].get(kid, {}).get("pw") if kid else None
        ok = await asyncio.to_thread(pw_au, pw[:PW_MAX], x or dami)
        if not (kid and x and ok):
            U.machigaeta(mh)
            w = U.matsu(mh)
            return kotae({"ok": False, "err": "matsu", "ato": w}, 429) if w else kotae({"ok": False, "err": "chigau"}, 401)
        U.machigai.pop(mh, None)
        async with U.lock:
            U.hiraku(kid, str(d.get("app", "")))
            k = U.koushin_dasu(kid) if koushin_iru(d) else None
            U.hozon()
        await U.beta_tsunagu(kid, m)
        return kotae(U.fuda_dasu(kid, False, k))

    async def koushin(req):
        """更新の札 → 新しい短い札と新しい更新の札。古い更新の札は効かなくなる。使い回しが来たらその人の分を全部止める。"""
        d = await yomu(req)
        t = str(d.get("koushin", ""))
        if not t.startswith("kak1.") or len(t) > 100:
            return kotae({"ok": False, "err": "koushin"}, 401)
        async with U.lock:
            x = U.d["koushin"].get(sha(t))
            if not x or x["exp"] < time.time() or x["kai_id"] not in U.d["hito"]:
                return kotae({"ok": False, "err": "koushin"}, 401)
            if x["tsukatta"]:
                c = U.koushin_tomeru(x["kai_id"])
                U.hozon()
                log(f"{x['kai_id']} の使い終えた更新の札がもう一度来たので、更新の札を全部止めた（{c}）")
                return kotae({"ok": False, "err": "tometa"}, 401)
            x["tsukatta"] = True
            x["exp"] = int(time.time()) + TSUKATTA_BYOU
            kid = x["kai_id"]
            k = U.koushin_dasu(kid, x["fam"])
            U.hiraku(kid, str(d.get("app", "")))
            U.koushin_soji()
            U.hozon()
        return kotae(U.fuda_dasu(kid, False, k))

    async def deru(req):
        """出る：その人の更新の札を全部止める（どの端末も、次はパスワードから）。"""
        d = await yomu(req)
        t = str(d.get("koushin", ""))
        x = U.d["koushin"].get(sha(t)) if t.startswith("kak1.") else None
        if x:
            kid = x["kai_id"]
        else:
            try:
                kid = U.fuda_kara(req)
            except fuda.Dame:
                return kotae({"ok": False, "err": "fuda_nai"}, 401)
        async with U.lock:
            c = U.koushin_tomeru(kid)
            U.hozon()
        log(f"{kid} が出た（更新の札 {c} を止めた）")
        return kotae({"ok": True})

    async def taikai(req):
        """退会：短い札＋パスワードで本人を確かめ、台帳からその人を消す（更新の札・アプリとの結びも全部）。"""
        if not U.renda_ok(req):
            return kotae({"ok": False, "err": "renda"}, 429)
        try:
            kid = U.fuda_kara(req)
        except fuda.Dame as e:
            return kotae({"ok": False, "err": str(e)}, 401)
        d = await yomu(req)
        pw = d.get("password") if isinstance(d.get("password"), str) else ""
        mh = U.d["hito"][kid]["mail_h"]
        w = U.matsu(mh)
        if w:
            return kotae({"ok": False, "err": "matsu", "ato": w}, 429)
        ok = bool(pw) and await asyncio.to_thread(pw_au, pw[:PW_MAX], U.d["hito"][kid]["pw"])
        if not ok:
            U.machigaeta(mh)
            w = U.matsu(mh)
            return kotae({"ok": False, "err": "matsu", "ato": w}, 429) if w else kotae({"ok": False, "err": "chigau"}, 401)
        async with U.lock:
            h = U.d["hito"].pop(kid, None)
            if not h:
                return kotae({"ok": False, "err": "hito_nai"}, 401)
            if U.d["mail"].get(h["mail_h"]) == kid:
                del U.d["mail"][h["mail_h"]]
            musubi = [k for k, v in U.d["app_uid"].items() if v == kid]
            for k in musubi:
                del U.d["app_uid"][k]
            c = U.koushin_tomeru(kid)
            U.hozon()
            U.hozon()   # もう一度書いて、1つ前の控え（.1）からも消す
        for x in (U.machigai, U.bangou, U.okutta):
            x.pop(mh, None)
        U.kari = {a: v for a, v in U.kari.items() if v["kai_id"] != kid}
        log(f"{kid} が退会した（更新の札 {c}・アプリとの結び {len(musubi)} を消した）")
        return kotae({"ok": True})

    async def mail(req):
        """忘れた時の番号をメールで送る。アカウントが無いメールにも同じ答え（あるかどうかを外に見せない）。"""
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
        U.okutta[mh] = ima
        if len(U.okutta) > 5000:
            U.okutta = {a: v for a, v in U.okutta.items() if ima - v < OKURI_KANKAKU}
            U.bangou = {a: v for a, v in U.bangou.items() if v["exp"] > ima}
        if mh not in U.d["mail"]:
            return kotae({"ok": True, "byou": BANGOU_BYOU})
        kyou = dt.datetime.now(JST).strftime("%Y%m%d")
        if U.nichi[0] != kyou:
            U.nichi = [kyou, 0]
        if U.nichi[1] >= int(U.s.get("mail_nichi", 300)):
            U.okutta.pop(mh, None)
            return kotae({"ok": False, "err": "kyou"}, 429)
        b = f"{secrets.randbelow(1000000):06d}"
        U.bangou[mh] = {"h": U.bangou_h(mh, b), "exp": ima + BANGOU_BYOU, "machigai": 0}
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
        return kotae({"ok": True, "byou": BANGOU_BYOU})

    async def naosu(req):
        """忘れた時：メールの番号＋新しいパスワード → 更新の札は全部止め、新しい札を出す。"""
        if not U.renda_ok(req):
            return kotae({"ok": False, "err": "renda"}, 429)
        d = await yomu(req)
        m, pw = mail_seiri(d.get("mail")), pw_ok(d.get("password"))
        if not m:
            return kotae({"ok": False, "err": "mail"}, 400)
        if not pw:
            return kotae({"ok": False, "err": "password_mijikai", "min": PW_MIN}, 400)
        mh = U.mail_h(m)
        b = str(d.get("bangou", "")).strip()
        x = U.bangou.get(mh)
        if not x:
            return kotae({"ok": False, "err": "bangou_nai"}, 401)
        if x["exp"] < time.time():
            U.bangou.pop(mh, None)
            return kotae({"ok": False, "err": "kireta"}, 401)
        if not re.fullmatch(r"[0-9]{6}", b) or not hmac.compare_digest(U.bangou_h(mh, b), x["h"]):
            x["machigai"] += 1
            if x["machigai"] >= BANGOU_MACHIGAI:
                U.bangou.pop(mh, None)
                return kotae({"ok": False, "err": "tsukurinaoshi"}, 401)
            return kotae({"ok": False, "err": "chigau", "nokori": BANGOU_MACHIGAI - x["machigai"]}, 401)
        U.bangou.pop(mh, None)
        kid = U.d["mail"].get(mh)
        if kid not in U.d["hito"]:
            return kotae({"ok": False, "err": "bangou_nai"}, 401)
        shirushi = await asyncio.to_thread(pw_in, pw, n())
        async with U.lock:
            U.d["hito"][kid]["pw"] = shirushi
            c = U.koushin_tomeru(kid)
            U.machigai.pop(mh, None)
            U.hiraku(kid, str(d.get("app", "")))
            k = U.koushin_dasu(kid) if koushin_iru(d) else None
            U.hozon()
        log(f"{kid} のパスワードを作り直した（更新の札 {c} を止めた）")
        await U.beta_tsunagu(kid, m)
        return kotae(U.fuda_dasu(kid, False, k))

    async def gamen_kari(req):
        """共通の画面が済んだ時：短い札（画面が持っている）と kagi → 1回きりの引換券。"""
        try:
            kid = U.fuda_kara(req)
        except fuda.Dame as e:
            return kotae({"ok": False, "err": str(e)}, 401)
        d = await yomu(req)
        kg = str(d.get("kagi", ""))
        if not re.fullmatch(r"[0-9a-f]{64}", kg):
            return kotae({"ok": False, "err": "kagi"}, 400)
        kari = secrets.token_urlsafe(24)
        ima = time.time()
        U.kari = {a: v for a, v in U.kari.items() if v["exp"] > ima}
        U.kari[sha(kari)] = {"kai_id": kid, "kagi": kg, "exp": ima + KARI_BYOU}
        return kotae({"ok": True, "kari": kari})

    async def kawasu(req):
        """アプリ：引換券＋合言葉 → 短い札と更新の札。"""
        if not U.renda_ok(req):
            return kotae({"ok": False, "err": "renda"}, 429)
        d = await yomu(req)
        x = U.kari.pop(sha(str(d.get("kari", ""))), None)
        if not x or x["exp"] < time.time() or x["kai_id"] not in U.d["hito"]:
            return kotae({"ok": False, "err": "kari"}, 401)
        if not hmac.compare_digest(sha(str(d.get("himitsu", ""))), x["kagi"]):
            return kotae({"ok": False, "err": "himitsu"}, 401)
        async with U.lock:
            k = U.koushin_dasu(x["kai_id"])
            U.hozon()
        return kotae(U.fuda_dasu(x["kai_id"], False, k))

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

    async def kura_zenbu(req):
        """声の倉庫：全員（作った日の順・kazu 件ずつ・tsugi で続き）。127.0.0.1 だけ・門番には載せない。"""
        if not U.kura_kara(req):
            return kotae({"ok": False, "err": "kura_kagi"}, 403)
        try:
            kazu = int(req.query.get("kazu", "100"))
        except ValueError:
            kazu = 0
        if not 1 <= kazu <= 500:
            return kotae({"ok": False, "err": "kazu", "max": 500}, 400)
        narabi = sorted(U.d["hito"], key=lambda k: (U.d["hito"][k].get("tsukutta", ""), k))
        t = req.query.get("tsugi", "")
        if t:
            try:
                ato = base64.urlsafe_b64decode(t + "=" * (-len(t) % 4)).decode("utf-8").split("|", 1)
            except Exception:
                ato = []
            if len(ato) != 2:
                return kotae({"ok": False, "err": "tsugi"}, 400)
            narabi = [k for k in narabi if (U.d["hito"][k].get("tsukutta", ""), k) > (ato[0], ato[1])]
        l = narabi[:kazu]
        tsugi = None
        if len(narabi) > kazu:
            tsugi = base64.urlsafe_b64encode(f"{U.d['hito'][l[-1]].get('tsukutta', '')}|{l[-1]}".encode()).decode().rstrip("=")
        log(f"倉庫が {len(l)} 件読んだ")
        return kotae({"ok": True, "zen": len(U.d["hito"]), "hito": [U.kura_mise(k) for k in l], "tsugi": tsugi})

    async def kura_hitori(req):
        if not U.kura_kara(req):
            return kotae({"ok": False, "err": "kura_kagi"}, 403)
        kid = req.match_info["kid"]
        if kid not in U.d["hito"]:
            return kotae({"ok": False, "err": "nai"}, 404)
        log("倉庫が 1 件読んだ")
        return kotae({"ok": True, "hito": U.kura_mise(kid)})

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
        h = hajime_html.replace("__SETTEI__", json.dumps({"modori": m, "kotoba": k, "kagi": kg, "app": a, "doui_v": DOUI_V,
                                                          "pw_min": PW_MIN}).replace("<", "\\u003c"))
        r = web.Response(text=h, content_type="text/html")
        r.headers["Cache-Control"] = "no-store"
        r.headers["X-Frame-Options"] = "DENY"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers["Content-Security-Policy"] = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                                "connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        return r

    async def genki(req):
        return kotae({"ok": True, "hito": len(U.d["hito"]), "mail": "shiken" if U.s.get("mail_shiken_fairu") else "gas"})

    for p, f in (("/kai/tsukuru", tsukuru), ("/kai/hairu", hairu), ("/kai/koushin", koushin), ("/kai/deru", deru), ("/kai/taikai", taikai),
                 ("/kai/mail", mail), ("/kai/naosu", naosu), ("/kai/kawasu", kawasu), ("/kai/hajime/kari", gamen_kari),
                 ("/kai/watashi/musubu", musubu)):
        app.router.add_post(p, f)
    app.router.add_get("/kai/hairu/genki", genki)
    app.router.add_get("/kai/kagi", kagi)
    app.router.add_route("GET", "/kai/watashi", watashi)
    app.router.add_route("POST", "/kai/watashi", watashi)
    app.router.add_get("/kai/watashi/dare", dare)
    app.router.add_get("/kai/hajime", hajime)
    app.router.add_get("/kai/hajime/", hajime)
    app.router.add_get("/kura/hito", kura_zenbu)          # 声の倉庫だけ（門番の道には載せない）
    app.router.add_get("/kura/hito/{kid}", kura_hitori)
    return app


def app_kagi(na: str) -> None:
    if not APP_NA.match(na):
        sys.exit("アプリの名前は小文字の英字で（例 kotodama）")
    k = "kak_" + secrets.token_urlsafe(32)
    s = rj(SETTEI, {})
    s.setdefault("apps", {})[na] = {"kagi_h": sha(k), "tsukutta": ima_iso()}
    wj(SETTEI, s)
    p = OKIBA / "secret" / f"app_kagi_{na}.txt"
    p.write_text(k, encoding="utf-8")
    print(f"{na} の鍵を作りました（値は {p} に置きました。画面には出しません）。受け口を起こし直すと効きます。")


def kura_kagi() -> None:
    k = "kkk_" + secrets.token_urlsafe(32)
    s = rj(SETTEI, {})
    s["kura"] = {"kagi_h": sha(k), "tsukutta": ima_iso()}
    wj(SETTEI, s)
    p = OKIBA / "secret" / "kura_kagi.txt"
    p.write_text(k, encoding="utf-8")
    print(f"声の倉庫の鍵を作りました（値は {p} に置きました。画面には出しません）。受け口を起こし直すと効きます。")


def main() -> None:
    if len(sys.argv) >= 3 and sys.argv[1] == "app_kagi":
        app_kagi(sys.argv[2])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "kura_kagi":
        kura_kagi()
        return
    s = settei()
    port = int(s.get("port", 8811))
    log(f"受け口を起こした（127.0.0.1:{port}）")
    web.run_app(tsukuru_app(), host="127.0.0.1", port=port, print=None, access_log=None)


if __name__ == "__main__":
    main()
