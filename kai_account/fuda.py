"""本人の印（Google・Apple の ID トークン）を確かめる所と、KAI の札（署名つき）を作る・確かめる所。

確かめ方は差し替えられる（設定 settei.json の "saki"）：
  google … 発行元 accounts.google.com・公開の鍵 googleapis の certs・受け取り手＝KAI の OAuth の札（Web 用。Android も Web 用の番号で受け取る）
  apple  … 発行元 appleid.apple.com・公開の鍵 auth/keys・受け取り手＝Services ID（Web）と各アプリの bundle ID
  shiken … 試しの札（Google・Apple の設定が出来るまでの試し用。tsukau=true の時だけ通る。公開の鍵は内緒の場所のファイル）
各 saki の iss・jwks・aud を書き換えれば、作りを変えずに確かめ先を替えられる（試験は作り物の鍵の置き場に向けて、本物と同じ道を通す）。
署名の形：Google・Apple は RS256（公開の鍵 JWKS の n・e で確かめる・標準の部品だけ）。KAI の札は EdDSA（ed25519_jun.py）。
"""
from __future__ import annotations

import base64
import hashlib
import json
import time
import urllib.request
from pathlib import Path

import ed25519_jun as ed

KAI_ISS = "kai-account"
KAI_AUD = "kai"
JIKAN_YURUMI = 120   # 時計のずれを許す秒

# RS256 の決まった頭（SHA-256 の DigestInfo）
_SHA256_ATAMA = bytes.fromhex("3031300d060960864801650304020105000420")


class Dame(Exception):
    """確かめで通らない（理由は短い英字で返す。中身はログにも出さない）。"""


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def b64u_d(s: str) -> bytes:
    s = str(s)
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def bunkai(tok: str):
    """JWT を（頭, 中身, 署名する字, 署名）に分ける。形が違えば Dame。"""
    if not isinstance(tok, str) or len(tok) > 8000 or tok.count(".") != 2:
        raise Dame("katachi")
    h, p, s = tok.split(".")
    try:
        atama = json.loads(b64u_d(h))
        naka = json.loads(b64u_d(p))
        sig = b64u_d(s)
    except Exception:
        raise Dame("katachi")
    if not isinstance(atama, dict) or not isinstance(naka, dict):
        raise Dame("katachi")
    return atama, naka, f"{h}.{p}".encode("ascii"), sig


def rs256_ok(jwk: dict, msg: bytes, sig: bytes) -> bool:
    try:
        n = int.from_bytes(b64u_d(jwk["n"]), "big")
        e = int.from_bytes(b64u_d(jwk["e"]), "big")
    except Exception:
        return False
    k = (n.bit_length() + 7) // 8
    if n.bit_length() < 2048 or len(sig) != k:
        return False
    s = int.from_bytes(sig, "big")
    if s >= n:
        return False
    em = pow(s, e, n).to_bytes(k, "big")
    t = _SHA256_ATAMA + hashlib.sha256(msg).digest()
    want = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
    return len(want) == k and em == want


# ───────── 公開の鍵の置き場（JWKS）を覚えておく ─────────

class KagiOkiba:
    def __init__(self, url: str = "", fairu: str = "", oboe_byou: int = 3600):
        self.url, self.fairu, self.oboe = url, fairu, oboe_byou
        self.kagi: dict[str, dict] = {}
        self.toki = 0.0
        self.saigo_tori = 0.0

    def _tori(self) -> None:
        if self.fairu:
            d = json.loads(Path(self.fairu).read_text(encoding="utf-8"))
        else:
            req = urllib.request.Request(self.url, headers={"User-Agent": "kai-account/1"})
            d = json.loads(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))
        self.kagi = {str(k.get("kid", "")): k for k in d.get("keys", []) if isinstance(k, dict)}
        self.toki = self.saigo_tori = time.time()

    def sagasu(self, kid: str) -> dict | None:
        """kid の鍵。古い・知らない kid なら取り直す（取り直しは1分に1回まで）。urllib を使うので、呼ぶ側は別の糸で呼ぶ。"""
        ima = time.time()
        if not self.kagi or ima - self.toki > self.oboe or (kid not in self.kagi and ima - self.saigo_tori > 60):
            try:
                self._tori()
            except Exception:
                self.saigo_tori = ima
                if not self.kagi:
                    raise Dame("kagi_torenai")
        return self.kagi.get(kid)


class Saki:
    """1つの確かめ先（google・apple・shiken）。"""

    def __init__(self, na: str, c: dict):
        self.na = na
        self.iss = [str(x) for x in c.get("iss", [])]
        self.aud = [str(x) for x in c.get("aud", []) if str(x)]
        self.tsukau = bool(c.get("tsukau", True))
        self.okiba = KagiOkiba(c.get("jwks", ""), c.get("jwks_fairu", ""))

    def junbi(self) -> bool:
        return self.tsukau and bool(self.aud) and bool(self.iss) and bool(self.okiba.url or self.okiba.fairu)

    def tashikameru(self, tok: str, nonce: str | None = None, ima: float | None = None) -> dict:
        """通れば中身（sub・email・email_verified など）を返す。通らなければ Dame。"""
        if not self.junbi():
            raise Dame("junbi_mada")
        atama, naka, msg, sig = bunkai(tok)
        if atama.get("alg") != "RS256":
            raise Dame("alg")
        jwk = self.okiba.sagasu(str(atama.get("kid", "")))
        if not jwk or jwk.get("kty") != "RSA":
            raise Dame("kid")
        if not rs256_ok(jwk, msg, sig):
            raise Dame("shomei")
        ima = time.time() if ima is None else ima
        if str(naka.get("iss", "")) not in self.iss:
            raise Dame("iss")
        aud = naka.get("aud")
        auds = aud if isinstance(aud, list) else [aud]
        if not any(str(a) in self.aud for a in auds):
            raise Dame("aud")
        try:
            exp = float(naka.get("exp"))
            iat = float(naka.get("iat", ima))
        except Exception:
            raise Dame("exp")
        if exp + JIKAN_YURUMI < ima:
            raise Dame("kireta")
        if iat - JIKAN_YURUMI > ima:
            raise Dame("iat")
        sub = str(naka.get("sub", ""))
        if not sub or len(sub) > 255:
            raise Dame("sub")
        if nonce is not None:
            n = str(naka.get("nonce", ""))
            if not n or n not in (nonce, hashlib.sha256(nonce.encode("utf-8")).hexdigest()):
                raise Dame("nonce")
        ev = naka.get("email_verified")
        mail = str(naka.get("email", "")).strip().lower()
        return {"saki": self.na, "sub": sub, "mail": mail if (ev is True or ev == "true") and "@" in mail else ""}


KITEI_SAKI = {
    "google": {"iss": ["https://accounts.google.com", "accounts.google.com"],
               "jwks": "https://www.googleapis.com/oauth2/v3/certs", "aud": []},
    "apple": {"iss": ["https://appleid.apple.com"], "jwks": "https://appleid.apple.com/auth/keys", "aud": []},
    "shiken": {"tsukau": False, "iss": ["kai-shiken"], "aud": ["kai-shiken"], "jwks_fairu": ""},
}


def saki_tsukuru(settei: dict) -> dict[str, Saki]:
    s = settei.get("saki") or {}
    out = {}
    for na, kitei in KITEI_SAKI.items():
        c = dict(kitei)
        c.update(s.get(na) or {})
        out[na] = Saki(na, c)
    return out


# ───────── KAI の札 ─────────

def kid_of(pub: bytes) -> str:
    return "kai-" + hashlib.sha256(pub).hexdigest()[:12]


def kai_fuda_tsukuru(seed: bytes, kai_id: str, hi: int, ima: float | None = None) -> tuple[str, int]:
    pub = ed.koukai_kagi(seed)
    ima = int(time.time() if ima is None else ima)
    exp = ima + hi * 86400
    atama = {"alg": "EdDSA", "typ": "JWT", "kid": kid_of(pub)}
    naka = {"iss": KAI_ISS, "aud": KAI_AUD, "sub": kai_id, "iat": ima, "exp": exp, "v": 1}
    h = b64u(json.dumps(atama, separators=(",", ":")).encode())
    p = b64u(json.dumps(naka, separators=(",", ":")).encode())
    s = b64u(ed.shomei(seed, f"{h}.{p}".encode("ascii")))
    return f"{h}.{p}.{s}", exp


def kai_fuda_tashikameru(tok: str, kagi: list[dict], ima: float | None = None) -> str:
    """KAI の札を確かめ、kai_id を返す（kagi＝/kai/kagi の keys）。通らなければ Dame。"""
    atama, naka, msg, sig = bunkai(tok)
    if atama.get("alg") != "EdDSA":
        raise Dame("alg")
    jwk = next((k for k in kagi if k.get("kid") == atama.get("kid") and k.get("crv") == "Ed25519"), None)
    if not jwk or not ed.tashikameru(b64u_d(jwk["x"]), msg, sig):
        raise Dame("shomei")
    ima = time.time() if ima is None else ima
    if naka.get("iss") != KAI_ISS or naka.get("aud") != KAI_AUD:
        raise Dame("iss")
    if float(naka.get("exp", 0)) < ima:
        raise Dame("kireta")
    sub = str(naka.get("sub", ""))
    if not sub.startswith("k_"):
        raise Dame("sub")
    return sub


def jwk_of(seed: bytes) -> dict:
    pub = ed.koukai_kagi(seed)
    return {"kty": "OKP", "crv": "Ed25519", "x": b64u(pub), "kid": kid_of(pub), "alg": "EdDSA", "use": "sig"}
