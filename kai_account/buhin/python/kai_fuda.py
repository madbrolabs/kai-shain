"""各アプリのサーバー用：KAI の札（KAIアカウントの受け口が出す署名つきの札）を手元で確かめる部品。

使い方:
    from kai_fuda import KaiFuda
    kf = KaiFuda("https://<受け口の住所>/kai/kagi")     # 住所は各アプリの内緒の設定に置く（公開の物には書かない）
    kai_id = kf.tashikameru(request.headers["Authorization"][7:])   # 通らなければ KaiFudaDame
    # あとは自分のアプリの uid と kai_id を結ぶ（初回だけ受け口の /kai/watashi/musubu を呼ぶ・README の「アプリのサーバー」）

確かめる事：署名（Ed25519）・発行元 kai-account・受け取り手 kai・期限・kai_id の形。
公開の鍵は1時間覚えておき、知らない鍵の番号（kid）が来た時だけ取り直す（1回ごとに受け口へ聞かない）。
暗号の部品：cryptography があればそれを使い、無ければ同じフォルダの ed25519_jun.py（kai_account/ed25519_jun.py を写す）を使う。
"""
from __future__ import annotations

import base64
import json
import threading
import time
import urllib.request

try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    def _ed_ok(pub: bytes, msg: bytes, sig: bytes) -> bool:
        try:
            Ed25519PublicKey.from_public_bytes(pub).verify(sig, msg)
            return True
        except Exception:
            return False
except ImportError:  # 標準の部品だけで確かめる
    import ed25519_jun

    def _ed_ok(pub: bytes, msg: bytes, sig: bytes) -> bool:
        return ed25519_jun.tashikameru(pub, msg, sig)


class KaiFudaDame(Exception):
    pass


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class KaiFuda:
    def __init__(self, kagi_url: str, oboe_byou: int = 3600, kagi: list | None = None):
        self.url, self.oboe = kagi_url, oboe_byou
        self.kagi = {k["kid"]: k for k in (kagi or [])}
        self.toki = time.time() if kagi else 0.0
        self.saigo = 0.0
        self.lock = threading.Lock()

    def _tori(self) -> None:
        r = urllib.request.urlopen(urllib.request.Request(self.url, headers={"User-Agent": "kai-app/1"}), timeout=10)
        d = json.loads(r.read().decode("utf-8"))
        self.kagi = {k["kid"]: k for k in d.get("keys", []) if k.get("crv") == "Ed25519"}
        self.toki = self.saigo = time.time()

    def _kagi(self, kid: str) -> dict | None:
        with self.lock:
            ima = time.time()
            if not self.kagi or ima - self.toki > self.oboe or (kid not in self.kagi and ima - self.saigo > 60):
                try:
                    self._tori()
                except Exception:
                    self.saigo = ima
                    if not self.kagi:
                        raise KaiFudaDame("kagi_torenai")
            return self.kagi.get(kid)

    def tashikameru(self, tok: str) -> str:
        """通れば kai_id（k_ で始まる字）を返す。"""
        try:
            h, p, s = tok.split(".")
            atama = json.loads(_b64d(h))
            naka = json.loads(_b64d(p))
            sig = _b64d(s)
        except Exception:
            raise KaiFudaDame("katachi")
        if atama.get("alg") != "EdDSA":
            raise KaiFudaDame("alg")
        k = self._kagi(str(atama.get("kid", "")))
        if not k or not _ed_ok(_b64d(k["x"]), f"{h}.{p}".encode("ascii"), sig):
            raise KaiFudaDame("shomei")
        if naka.get("iss") != "kai-account" or naka.get("aud") != "kai":
            raise KaiFudaDame("iss")
        if float(naka.get("exp", 0)) < time.time():
            raise KaiFudaDame("kireta")
        sub = str(naka.get("sub", ""))
        if not sub.startswith("k_"):
            raise KaiFudaDame("sub")
        return sub
