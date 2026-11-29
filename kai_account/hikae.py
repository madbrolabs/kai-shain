"""KAIアカウントの台帳の控え（毎日1回・窓は出さない・暗号化したまま）。

使い方:
  pythonw -I -X utf8 hikae.py                       控えを1つ置く（タスク KAIACCOUNT_hikae が毎日呼ぶ）
  python  -I -X utf8 hikae.py kagi_modosu <鍵の控え>  新しいPCで：鍵の控えから台帳の鍵と署名の鍵を戻す
  python  -I -X utf8 hikae.py modosu <台帳の控え>     新しいPCで：台帳の控えを台帳に戻す（先に kagi_modosu）

  ・台帳の控え：台帳と設定を1つにまとめ、台帳の鍵で暗号化（AES-256-GCM）して「控えの場所」へ。新しい物から7つ残し、古い物は消す。
  ・鍵の控え：台帳の鍵と署名の鍵（kai_sign.json）を、控えとは別の「鍵の場所」へ1つだけ置く（変わった時だけ書き直す）。
    PCが壊れた時は、台帳の控えとこの鍵の控えを新しいPCに戻せば開ける（鍵はPCに縛らない）。
    鍵と台帳の控えを同じ所に置くと暗号化の意味が無くなるので、必ず別の場所に置く。
  ・場所は settei.json の hikae_basho・kagi_hikae_basho・hikae_sedai で変えられる。
  ・記録（kai_account.log）には人数と場所の名前だけを書く（中身・鍵は書かない）。
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

KOKO = Path(__file__).resolve().parent
sys.path.insert(0, str(KOKO))
import kakushi  # noqa: E402

NAISHO = Path(os.environ.get("KAI_NAISHO", r"C:\cl\kai_shain_private"))
OKIBA = NAISHO / "kai_account"
JST = dt.timezone(dt.timedelta(hours=9))
HIKAE_KITEI = r"G:\マイドライブ\新PCへの引継ぎ\KAIアカウント控え"
KAGI_KITEI = r"G:\マイドライブ\新PCへの引継ぎ\_鍵控え_KAIアカウント"
AAD = b":hikae"
KAGI_NA = "KAIアカウント鍵.json"


def basho() -> dict:
    p = {"okiba": OKIBA, "kouza": OKIBA / "kouza.kai", "moto": OKIBA / "kouza.json",
         "kagi": OKIBA / "secret" / "daichou_kagi.txt", "sign": OKIBA / "secret" / "kai_sign.json",
         "settei": OKIBA / "settei.json", "log": OKIBA / "kai_account.log"}
    try:
        s = json.loads(p["settei"].read_text(encoding="utf-8"))
    except Exception:
        s = {}
    p["hikae"] = Path(s.get("hikae_basho") or HIKAE_KITEI)
    p["kagi_hikae"] = Path(s.get("kagi_hikae_basho") or KAGI_KITEI)
    p["sedai"] = max(1, int(s.get("hikae_sedai") or 7))
    return p


def ima() -> dt.datetime:
    return dt.datetime.now(JST)


def log(p: dict, s: str) -> None:
    try:
        with open(p["log"], "a", encoding="utf-8") as f:
            f.write(f"{ima().isoformat(timespec='seconds')} {s}\n")
    except OSError:
        pass


def kaku(q: Path, b: bytes) -> None:
    q.parent.mkdir(parents=True, exist_ok=True)
    t = q.with_name(q.name + ".tmp")
    with open(t, "wb") as f:
        f.write(b)
        f.flush()
        os.fsync(f.fileno())
    os.replace(t, q)


def hikae(p: dict | None = None) -> dict:
    p = p or basho()
    if p["hikae"].resolve() == p["kagi_hikae"].resolve():
        raise kakushi.KakushiDame("onaji_basho（鍵と台帳の控えは別の場所に）")
    dc = kakushi.Daichou(p["kouza"], p["kagi"], p["moto"])
    d = dc.yomu() or {}
    if dc.utsushi == "utsushita":
        log(p, "台帳の鍵を DPAPI の形から鍵ファイルの形へ移した（前の台帳と鍵は _bak に残した）")
    try:
        settei = json.loads(p["settei"].read_text(encoding="utf-8"))
    except Exception:
        settei = {}
    hiduke = ima()
    matome = {"kouza": d, "settei": settei, "hiduke": hiduke.isoformat(timespec="seconds"), "v": 1}
    b = kakushi.fuu(dc.kagi(), json.dumps(matome, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), AAD)
    q = p["hikae"] / f"kai_hikae_{hiduke:%Y%m%d}.kai"
    kaku(q, b)
    # 書けた物が開けるかを確かめてから、古い物を消す
    kakushi.hiraku(dc.kagi(), q.read_bytes(), AAD)
    l = sorted(p["hikae"].glob("kai_hikae_*.kai"))
    keshita = 0
    for x in l[:-p["sedai"]]:
        x.unlink()
        keshita += 1
    # 鍵の控え（変わった時だけ）
    kg = {"katachi": "kagi_fairu", "daichou_kagi": dc.kagi().hex(), "kai_sign": json.loads(p["sign"].read_text(encoding="utf-8")) if p["sign"].exists() else None,
          "setsumei": "KAIアカウントの鍵の控え（PC に縛らない鍵ファイルの形）。台帳の控え（KAIアカウント控え）とは必ず別の場所に置く。新しいPCで hikae.py kagi_modosu <このファイル>。"}
    kq = p["kagi_hikae"] / KAGI_NA
    kb = json.dumps(kg, ensure_ascii=False, indent=1).encode("utf-8")
    kagi_kaita = False
    if not kq.exists() or kq.read_bytes() != kb:
        kaku(kq, kb)
        kagi_kaita = True
    for f, s in ((p["hikae"], "KAIアカウントの台帳の控え（毎日1つ・暗号化したまま・7つ残す）。\n開くには、別の場所（_鍵控え_KAIアカウント）にある鍵の控えが要る。鍵の控えを、このフォルダに置かないこと。\n戻し方：hikae.py kagi_modosu <鍵の控え> → hikae.py modosu <この中の新しい控え>（kai_shain/kai_account/README.md）\n"),
                 (p["kagi_hikae"], "KAIアカウントの鍵の控え（台帳の鍵・署名の鍵）。PC が壊れた時に、これが無いと誰も入れなくなる。\n台帳の控え（KAIアカウント控え）とは必ず別の場所に置く。このファイルを人に見せない・送らない。\n")):
        r = f / "はじめに読む.txt"
        if not r.exists():
            kaku(r, s.encode("utf-8"))
    n = len(d.get("hito", {}))
    log(p, f"控えを置いた（{n}人・{q.name}・古い控えを {keshita} 消した・鍵の控え {'書き直した' if kagi_kaita else '同じ'}）")
    return {"fairu": q, "hito": n, "keshita": keshita, "kagi_kaita": kagi_kaita}


def kagi_modosu(f: str, p: dict | None = None) -> None:
    p = p or basho()
    kg = json.loads(Path(f).read_text(encoding="utf-8"))
    k = bytes.fromhex(kg["daichou_kagi"])
    if len(k) != 32:
        sys.exit("鍵の控えの形が違います")
    if p["kagi"].exists():
        if kakushi.kagi_yomu(p["kagi"]) != k:
            sys.exit("このPCにはもう別の台帳の鍵があります（消してから戻してください）")
    else:
        kakushi.kagi_oku(p["kagi"], k)
    if kg.get("kai_sign") and not p["sign"].exists():
        kaku(p["sign"], json.dumps(kg["kai_sign"], ensure_ascii=False, indent=1).encode("utf-8"))
    log(p, "鍵の控えから台帳の鍵を戻した")
    print("台帳の鍵と署名の鍵を戻しました（値は画面に出しません）。")


def modosu(f: str, p: dict | None = None) -> None:
    p = p or basho()
    if p["kouza"].exists():
        sys.exit("このPCにはもう台帳があります（上書きしません。退かしてからもう一度）")
    dc = kakushi.Daichou(p["kouza"], p["kagi"])
    if not p["kagi"].exists():
        sys.exit("先に hikae.py kagi_modosu <鍵の控え> で鍵を戻してください")
    m = json.loads(kakushi.hiraku(dc.kagi(), Path(f).read_bytes(), AAD).decode("utf-8"))
    dc.kaku(m["kouza"])
    if m.get("settei") and not p["settei"].exists():
        kaku(p["settei"], json.dumps(m["settei"], ensure_ascii=False, indent=1).encode("utf-8"))
    log(p, f"控え（{m.get('hiduke')}）から台帳を戻した（{len(m['kouza'].get('hito', {}))}人）")
    print(f"台帳を戻しました（{len(m['kouza'].get('hito', {}))}人）。受け口を起こし直してください。")


def main() -> int:
    a = sys.argv[1:]
    if a[:1] == ["kagi_modosu"] and len(a) == 2:
        kagi_modosu(a[1])
    elif a[:1] == ["modosu"] and len(a) == 2:
        modosu(a[1])
    elif not a:
        p = basho()
        try:
            hikae(p)
        except Exception as e:
            log(p, f"控えを置けなかった {type(e).__name__} {e}")
            return 1
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
