"""KAI の札（署名つき・長持ち）を作る・確かめる所。

入り方はメール＋パスワード（server.py）。札の署名は EdDSA（ed25519_jun.py・標準の部品だけ）。
この札は短い札（既定1時間）。切れたら端末だけが持つ更新の札で裏で取り直す（server.py の /kai/koushin）。
（2026-11-30 社長の決めで、Google・Apple の印を確かめる作りはやめた。Google は還元の受け取りの時に1回だけ結ぶ＝今は作らない）
"""
from __future__ import annotations

import base64
import hashlib
import json
import time

import ed25519_jun as ed

KAI_ISS = "kai-account"
KAI_AUD = "kai"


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


# ───────── KAI の札 ─────────

def kid_of(pub: bytes) -> str:
    return "kai-" + hashlib.sha256(pub).hexdigest()[:12]


def kai_fuda_tsukuru(seed: bytes, kai_id: str, byou: int, ima: float | None = None) -> tuple[str, int]:
    """短い札を作る（byou 秒もつ）。"""
    pub = ed.koukai_kagi(seed)
    ima = int(time.time() if ima is None else ima)
    exp = ima + int(byou)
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
