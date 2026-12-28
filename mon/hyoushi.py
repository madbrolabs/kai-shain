"""アドオン：プロジェクトページの表紙の絵を、会社のサイト（kailab.co.jp）の同じ絵に合わせる（2026-12-28）。
hyou.json の各ソフトの e_moto に、サイトの絵の住所を書く。門番の集める係が10分に1回、変わったかだけを聞き、変わっていれば取って置き直す。
住所が無いソフトは、今の絵のまま。取れない時も、今の絵のまま（消さない）。
控え：内緒の場所/project/e_moto.json {ソフト:{"url","etag","mita","naze"}}
"""
from __future__ import annotations

import io
import time
import urllib.error
import urllib.request

M = None  # 門番（mon）
P = None  # project
SAKI = "https://kailab.co.jp/"  # 会社のサイトだけ
KANKAKU = 600
OOKISA = 12_000_000


def toru(url: str, etag: str) -> tuple[bytes | None, str]:
    """（中身, 印）。変わっていなければ中身は None。"""
    q = urllib.request.Request(url, headers={"User-Agent": "kai-page/1", **({"If-None-Match": etag} if etag else {})})
    try:
        with urllib.request.urlopen(q, timeout=20) as r:
            if not r.geturl().startswith(SAKI):
                raise RuntimeError("別の住所へ飛ばされました")
            b = r.read(OOKISA + 1)
            if len(b) > OOKISA:
                raise RuntimeError("絵が大きすぎます")
            return b, r.headers.get("ETag", "")
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None, etag
        raise RuntimeError(f"開けません（{e.code}）") from None


def chiisaku(b: bytes) -> bytes:
    from PIL import Image
    i = Image.open(io.BytesIO(b), formats=("PNG", "JPEG", "WEBP"))
    if i.width * i.height > 40_000_000:
        raise RuntimeError("絵が大きすぎます")
    i = i.convert("RGB")
    i.thumbnail((800, 800))
    o = io.BytesIO()
    i.save(o, "JPEG", quality=86)
    return o.getvalue()


def awaseru() -> None:
    """集める係から。"""
    for p in P.hyou():
        url = str(p.get("e_moto") or "")
        if not url:
            continue
        x = P._y("e_moto.json", {}).get(p["id"]) or {}
        if x.get("url") == url and 0 <= time.time() - x.get("mita", 0) < KANKAKU:
            continue
        f, naze, etag = P.d() / "e" / f"{p['id']}.jpg", "", x.get("etag", "") if x.get("url") == url else ""
        try:
            if not url.startswith(SAKI):
                raise RuntimeError("会社のサイトの住所ではありません")
            b, etag = toru(url, etag if f.exists() else "")
            if b is not None:
                b = chiisaku(b)
                if not f.exists() or f.read_bytes() != b:
                    f.parent.mkdir(parents=True, exist_ok=True)
                    t = f.with_suffix(".tmp")
                    t.write_bytes(b)
                    for i in range(20):  # だれかが見ている最中は、置きかえが断られる
                        try:
                            t.replace(f)
                            break
                        except PermissionError:
                            if i == 19:
                                raise
                            time.sleep(0.05)
                    M.log(f"表紙を新しくした {p['id']}")
        except Exception as e:
            naze = (str(e) or type(e).__name__)[:200]
            etag = x.get("etag", "") if x.get("url") == url else ""
            if naze != x.get("naze"):
                M.log(f"表紙を取れませんでした {p['id']} {naze}")
        with P.JOU:
            y = P._y("e_moto.json", {})
            y[p["id"]] = {"url": url, "etag": etag, "mita": int(time.time()), "naze": naze}
            P._k("e_moto.json", y)


def tsunagu(mon_) -> None:
    global M, P
    M, P = mon_, mon_.PJ
