"""KAIアカウントの台帳を暗号化して置く部品（Windows に元からある仕組みだけを使う・外の部品は要らない）。

  ・台帳（kouza.kai）は AES-256-GCM で暗号化して置く（Windows の BCrypt）。書き換えられたり壊れたりしたら開かない。
  ・台帳の鍵（32バイト）は Windows の DPAPI（今のユーザー）で包んで secret/daichou_kagi.dpapi に置く。
    この PC のこのユーザーでしか開けない。PC が壊れた時のために、鍵の控えは hikae.py が別の場所へ置く。
  ・書く時は「暗号化した一時ファイル → 1つ前を .1 に残す → os.replace」。平文の台帳はディスクに一度も書かない。
    途中で落ちても前の台帳がそのまま残る。
  ・前の形（平文の kouza.json）があれば読んで、次に書く時に暗号化に置き換え、平文は消す。
"""
from __future__ import annotations

import ctypes
import json
import os
import secrets
import shutil
from ctypes import wintypes
from pathlib import Path

MAGIC = b"KAI1"
KAGI_ENTROPY = b"kai_account:daichou_kagi:v1"


class KakushiDame(Exception):
    pass


# ── DPAPI（今のユーザーだけが開ける包み）──
class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def _blob(b: bytes):
    buf = ctypes.create_string_buffer(b, len(b))
    return _BLOB(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))), buf


_crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.LocalFree.argtypes = [ctypes.c_void_p]
CRYPTPROTECT_UI_FORBIDDEN = 0x1


def dpapi_tsutsumu(b: bytes, entropy: bytes = KAGI_ENTROPY) -> bytes:
    i, _k1 = _blob(b)
    e, _k2 = _blob(entropy)
    o = _BLOB()
    if not _crypt32.CryptProtectData(ctypes.byref(i), "KAI account", ctypes.byref(e), None, None,
                                     CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(o)):
        raise KakushiDame(f"dpapi_tsutsumu {ctypes.get_last_error()}")
    try:
        return ctypes.string_at(o.pbData, o.cbData)
    finally:
        _kernel32.LocalFree(o.pbData)


def dpapi_hiraku(b: bytes, entropy: bytes = KAGI_ENTROPY) -> bytes:
    i, _k1 = _blob(b)
    e, _k2 = _blob(entropy)
    o = _BLOB()
    if not _crypt32.CryptUnprotectData(ctypes.byref(i), None, ctypes.byref(e), None, None,
                                       CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(o)):
        raise KakushiDame(f"dpapi_hiraku {ctypes.get_last_error()}")
    try:
        return ctypes.string_at(o.pbData, o.cbData)
    finally:
        _kernel32.LocalFree(o.pbData)


# ── AES-256-GCM（Windows の BCrypt）──
_bcrypt = ctypes.WinDLL("bcrypt")
_H = ctypes.c_void_p


class _AUTH(ctypes.Structure):   # BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO
    _fields_ = [("cbSize", wintypes.ULONG), ("dwInfoVersion", wintypes.ULONG),
                ("pbNonce", ctypes.c_void_p), ("cbNonce", wintypes.ULONG),
                ("pbAuthData", ctypes.c_void_p), ("cbAuthData", wintypes.ULONG),
                ("pbTag", ctypes.c_void_p), ("cbTag", wintypes.ULONG),
                ("pbMacContext", ctypes.c_void_p), ("cbMacContext", wintypes.ULONG),
                ("cbAAD", wintypes.ULONG), ("cbData", ctypes.c_ulonglong), ("dwFlags", wintypes.ULONG)]


def _ok(st: int, na: str) -> None:
    if st != 0:
        raise KakushiDame(f"{na} 0x{st & 0xFFFFFFFF:08x}")


def _gcm(kagi: bytes, nonce: bytes, data: bytes, aad: bytes, tag: bytes | None) -> tuple[bytes, bytes]:
    """tag が None なら暗号化（戻り＝暗号, tag）、あれば開く（戻り＝平文, tag）。"""
    if len(kagi) != 32 or len(nonce) != 12:
        raise KakushiDame("kagi_nonce")
    alg, key = _H(), _H()
    _ok(_bcrypt.BCryptOpenAlgorithmProvider(ctypes.byref(alg), ctypes.c_wchar_p("AES"), None, 0), "open")
    try:
        mode = ctypes.create_unicode_buffer("ChainingModeGCM")
        _ok(_bcrypt.BCryptSetProperty(alg, ctypes.c_wchar_p("ChainingMode"), mode, ctypes.sizeof(mode), 0), "mode")
        kb = ctypes.create_string_buffer(kagi, 32)
        _ok(_bcrypt.BCryptGenerateSymmetricKey(alg, ctypes.byref(key), None, 0, kb, 32, 0), "key")
        try:
            nb = ctypes.create_string_buffer(nonce, 12)
            ab = ctypes.create_string_buffer(aad, max(1, len(aad)))
            tb = ctypes.create_string_buffer(tag if tag is not None else b"\0" * 16, 16)
            info = _AUTH()
            info.cbSize, info.dwInfoVersion = ctypes.sizeof(_AUTH), 1
            info.pbNonce, info.cbNonce = ctypes.cast(nb, ctypes.c_void_p), 12
            info.pbAuthData, info.cbAuthData = ctypes.cast(ab, ctypes.c_void_p), len(aad)
            info.pbTag, info.cbTag = ctypes.cast(tb, ctypes.c_void_p), 16
            n = len(data)
            ib = ctypes.create_string_buffer(data, max(1, n))
            ob = ctypes.create_string_buffer(max(1, n))
            got = wintypes.ULONG()
            f = _bcrypt.BCryptEncrypt if tag is None else _bcrypt.BCryptDecrypt
            st = f(key, ib, n, ctypes.byref(info), None, 0, ob, n, ctypes.byref(got), 0)
            if tag is not None and (st & 0xFFFFFFFF) == 0xC000A002:
                raise KakushiDame("hirakenai")   # 鍵が違う・書き換えられた・壊れた
            _ok(st, "crypt")
            return ob.raw[:got.value], tb.raw
        finally:
            _bcrypt.BCryptDestroyKey(key)
    finally:
        _bcrypt.BCryptCloseAlgorithmProvider(alg, 0)


def fuu(kagi: bytes, heibun: bytes, aad: bytes) -> bytes:
    """暗号化：MAGIC + nonce(12) + 暗号 + tag(16)。"""
    nonce = secrets.token_bytes(12)
    c, t = _gcm(kagi, nonce, heibun, MAGIC + aad, None)
    return MAGIC + nonce + c + t


def hiraku(kagi: bytes, b: bytes, aad: bytes) -> bytes:
    if len(b) < 4 + 12 + 16 or b[:4] != MAGIC:
        raise KakushiDame("katachi")
    p, _ = _gcm(kagi, b[4:16], b[16:-16], MAGIC + aad, b[-16:])
    return p


# ── 台帳 ──
class Daichou:
    """台帳の置き場。p＝暗号化した台帳、kagi_p＝DPAPI で包んだ鍵、moto＝前の平文の台帳（あれば移す）。"""

    AAD = b":kouza"

    def __init__(self, p: Path, kagi_p: Path, moto: Path | None = None):
        self.p, self.kagi_p, self.moto = Path(p), Path(kagi_p), Path(moto) if moto else None
        self._kagi: bytes | None = None

    def kagi(self) -> bytes:
        if self._kagi:
            return self._kagi
        if self.kagi_p.exists():
            k = dpapi_hiraku(self.kagi_p.read_bytes())
        elif self.p.exists() or self.p.with_suffix(self.p.suffix + ".1").exists():
            # 台帳はあるのに鍵が無い：新しい鍵を作ると台帳が二度と開けなくなるので止まる
            raise KakushiDame("kagi_nai（鍵の控えから hikae.py kagi_modosu で戻す）")
        else:
            k = secrets.token_bytes(32)
            kagi_oku(self.kagi_p, k)
        if len(k) != 32:
            raise KakushiDame("kagi_katachi")
        self._kagi = k
        return k

    def yomu(self) -> dict | None:
        if self.p.exists():
            return json.loads(hiraku(self.kagi(), self.p.read_bytes(), self.AAD).decode("utf-8"))
        if self.moto and self.moto.exists():
            return json.loads(self.moto.read_text(encoding="utf-8"))
        self.kagi()   # 初めて：鍵を作っておく
        return None

    def kaku(self, d: dict) -> None:
        self.p.parent.mkdir(parents=True, exist_ok=True)
        b = fuu(self.kagi(), json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), self.AAD)
        t = self.p.with_suffix(self.p.suffix + ".tmp")
        with open(t, "wb") as f:
            f.write(b)
            f.flush()
            os.fsync(f.fileno())
        if self.p.exists():
            shutil.copy2(self.p, self.p.with_suffix(self.p.suffix + ".1"))   # 1つ前を残す（これも暗号化のまま）
        os.replace(t, self.p)
        if self.moto:   # 前の平文の台帳は、暗号化に移せたら消す
            for q in (self.moto, self.moto.with_suffix(self.moto.suffix + ".1"), self.moto.with_suffix(self.moto.suffix + ".tmp")):
                if q.exists():
                    q.unlink()


def kagi_oku(kagi_p: Path, k: bytes) -> None:
    kagi_p.parent.mkdir(parents=True, exist_ok=True)
    t = kagi_p.with_suffix(kagi_p.suffix + ".tmp")
    t.write_bytes(dpapi_tsutsumu(k))
    os.replace(t, kagi_p)
