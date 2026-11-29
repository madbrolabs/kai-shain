"""合言葉の問い合わせの見張り（2026-11-30 社長「合言葉がわからない方はっていう風に、問い合わせ窓口つけてあげて、その時僕に連絡ください。
誰々がパスワードわかんないみたいですっていう風に。私が OK って言ったら、すぐ教えてあげてください。」）

使い方: pythonw -I -X utf8 toiawase_mihari.py        （1回見て終わる。予定の仕事 KAISHAIN_toiawase が数分おきに呼ぶ。窓は出さない）
        python  -I -X utf8 toiawase_mihari.py --miru  （何もせず、今の受付の行の数と状態だけ出す）

流れ：
  1. 社員ページの入口の窓口 → ベータ受付の Apps Script の表「合言葉の問い合わせ」に1行（状態＝受付）。
  2. ここが拾って、名簿（kai_id.json）と照らし、決裁ボタンに札を出す（状態＝決裁待ち）。
  3. 社長の答え：
     OK    … 名簿にいる人なら ID と合言葉をメールで送る（Apps Script から・送り主 KAI Lab）。状態＝送った。
             本人が合言葉を替えていた人は、合言葉を作り直してから送る（前の合言葉は使えなくなる。札にもそう書く）。
             名簿に無い人・止めている ID は送らない（新しい合言葉は作らない。社長が ひと言 で「作って」と言った時だけ、主任が作る）。
     やめる … 何も送らない。状態＝やめた。
     ひと言 … 何も送らず、その言葉を KAI社員ページの主任の部屋へ回す。状態＝ひと言。
ID・合言葉の値は、ログにも表にも札にも書かない（メールの本文にだけ入る）。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

KOKO = Path(__file__).resolve().parent
MON = KOKO.parent / "mon"
NAISHO = Path(os.environ.get("KAI_NAISHO", r"C:\cl\kai_shain_private"))
UKE = NAISHO / "beta_uketsuke"
OKIBA = NAISHO / "toiawase"
LOG = OKIBA / "mihari.log"
BAK = NAISHO / "_bak"
KESSAI_PY = Path(sys.executable.replace("pythonw.exe", "python.exe"))   # kessai.py は標準の部品だけなので同じ Python で呼ぶ（uv の Python の道はつなぎの形で、ここからは開けなかった）
KESSAI = Path(r"C:\cl\kessai\kessai.py")
NO_WIN = 0x08000000
DAI = "合言葉の問い合わせ"
JUUSHO_YOBI = "https://shain.kailab.co.jp"

sys.path.insert(0, str(MON))
import kai  # noqa: E402  ID の表・作り直し（門番のアドオンと同じ物を使う）


def log(s: str) -> None:
    OKIBA.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')} {s}\n")


def kanri(d: dict) -> dict:
    """ベータ受付の管理の口（鍵は himitsu.json から読むだけ。どこにも出さない）。"""
    u = "https://script.google.com/macros/s/" + (UKE / "deploy_id.txt").read_text().strip() + "/exec"
    d = dict(d, a="kanri", key=json.loads((UKE / "himitsu.json").read_text(encoding="utf-8"))["kanri_key"])
    req = urllib.request.Request(u, data=json.dumps(d, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "text/plain"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))


def kessai(*args: str) -> str:
    r = subprocess.run([str(KESSAI_PY), "-I", "-X", "utf8", str(KESSAI), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60, creationflags=NO_WIN, cwd=str(KOKO.parent))
    return (r.stdout or "") + (r.stderr or "")


def kotae(out: str) -> tuple[str, str]:
    """kessai.py の出た字から（答え, 社長のひと言）。まだなら ("", "")。"""
    m = re.search(r"^答え: (.+)$", out, re.M)
    h = re.search(r"^社長のひと言: (.*)$", out, re.M)
    return (m.group(1).strip() if m else ""), (h.group(1).strip() if h else "")


def dare(g: dict) -> str | None:
    """問い合わせの ID・名前から、名簿の ID を探す（当たらなければ None）。"""
    h = kai.hyou()
    for s in (g.get("id"), g.get("namae")):
        if s:
            i = kai.id_yomu(s)
            if i in h:
                return i
    return None


def shunin_ni(bun: str) -> None:
    try:
        import heya_pipe
        hh = kai._shunin_heya({"shunin": "KAI社員ページ"})
        if not hh:
            log("主任の部屋が見つからない")
            return
        k, _ = heya_pipe.todokeru(hh["sid"], bun, kara="社員ページの合言葉の窓口")
        log(f"主任へ {k}")
    except Exception as e:
        log(f"主任へ届けられない {e!r}")


def fuda_dasu(g: dict) -> None:
    i = dare(g)
    h = kai.hyou()
    a = h.get(i) if i else None
    hito = f"{g['namae']}さん（{g['mail']}）"
    if a and not a.get("teishi"):
        nani = f"{hito}が合言葉がわからないそうです。名簿の{a.get('namae')}と同じ人に見えます。"
        if a.get("shoki"):
            oseba = "その人に ID と合言葉をメールで送ります。"
        else:
            oseba = "その人の合言葉を作り直して（今の合言葉は使えなくなります）、ID と新しい合言葉をメールで送ります。"
        memo = f"名簿 {i}"
    elif a:
        nani = f"{hito}が合言葉がわからないそうです。名簿の{a.get('namae')}に見えますが、その ID は止めてあります。"
        oseba = "何も送りません（止めてある ID なので、主任へ知らせるだけです）。"
        memo = f"名簿 {i}（止めてある）"
    else:
        nani = f"{hito}が合言葉がわからないそうです。名簿に無い人です。"
        oseba = "何も送りません（名簿に無い人なので、主任へ知らせるだけです）。作ってあげる時は、ひと言で「この人に作って」と書いてください。"
        memo = "名簿に無い"
    if g.get("hito"):
        nani += f"一言：「{g['hito']}」"
    naka = f"届いた日時：{g.get('nichiji')}\nID の欄：{g.get('id') or '（空）'}\n一言：{g.get('hito') or '（空）'}"
    out = kessai("tasu", "--dai", DAI, "--nani", nani,
                 "--naze", "社員ページの入口の「合言葉がわからない方はこちら」から届きました。",
                 "--oseba", oseba, "--kiken", "名乗りが本人か分かりません。知らない人なら やめる を押してください。",
                 "--ookisa", "中", "--heya", "KAI社員ページ", "--naka", naka)
    m = re.match(r"\s*(\S+)", out)
    if not m or out.startswith("出せませんでした") or "受け口が止まっています" in out:
        log(f"札を出せない 行{g['r']}: {out.strip()[:120]}")
        return
    kid = m.group(1)
    kanri({"cmd": "toi_kaku", "r": g["r"], "mail": g["mail"], "joutai": "決裁待ち", "kessai": kid, "memo": memo})
    log(f"札を出した 行{g['r']} 決裁{kid} {memo}")


def bak(p: Path) -> None:
    BAK.mkdir(parents=True, exist_ok=True)
    if p.exists():
        shutil.copy2(p, BAK / f"{p.name}.toiawase_{datetime.now():%Y%m%d_%H%M%S}")


def okuru(g: dict) -> str:
    """名簿にいる人へ ID と合言葉を送る。戻り＝表に書く状態の字。"""
    i = dare(g)
    a = kai.hyou().get(i) if i else None
    if not a:
        return "OK・名簿に無いので送らず"
    if a.get("teishi"):
        return "OK・止めてある ID なので送らず"
    juusho = kai.shin_juusho() or JUUSHO_YOBI
    if a.get("shoki"):
        pw = ((kai._rj(kai.shoki_p(), {}).get("id") or {}).get(i) or {}).get("pw")
        tsukuri = False
    else:
        pw = None
        tsukuri = True
    if not pw:
        bak(kai.id_p())
        bak(kai.shoki_p())
        pw = kai.saihakkou(i)
        tsukuri = True
    hon = (f"{a.get('namae')}\n\n社員ページの入り方をお知らせします。\n\n"
           f"住所　{juusho}/kai/\nID　　{i}\n合言葉（パスワード）　{pw}\n\n"
           + ("合言葉は作り直しました（前の合言葉は使えません）。\n" if tsukuri else "")
           + "入ったら、画面に出る「🔑 初めのパスワードのままです」を押して、自分だけのパスワードに変えてください。\n"
           "分からない時は総務部へ。\n\nKAI Lab\n")
    r = kanri({"cmd": "toi_okuru", "r": g["r"], "mail": g["mail"], "kenmei": "KAI Lab 社員ページの入り方", "honbun": hon})
    del pw, hon
    if not r.get("ok"):
        log(f"送れない 行{g['r']} {r.get('err')}")
        return ""
    log(f"送った 行{g['r']} 名簿 {i}{'（作り直し）' if tsukuri else ''}")
    return "送った"


def kotae_miru(g: dict) -> None:
    kid = g.get("kessai")
    if not kid:
        return
    k, hito = kotae(kessai("jotai", kid))
    if not k:
        return
    if k == "OK":
        j = okuru(g)
        if not j:
            return   # 送れなかった＝次の回にやり直す
        if j != "送った":
            kanri({"cmd": "toi_kaku", "r": g["r"], "mail": g["mail"], "joutai": j})
        shunin_ni(f"【合言葉の窓口】{g['namae']}さん（{g['mail']}）：社長 OK → {j}。（ID・合言葉の値はここに書きません）")
    elif k == "やめる":
        kanri({"cmd": "toi_kaku", "r": g["r"], "mail": g["mail"], "joutai": "やめた"})
        log(f"やめた 行{g['r']}")
    elif k == "ひと言":
        kanri({"cmd": "toi_kaku", "r": g["r"], "mail": g["mail"], "joutai": "ひと言", "memo": hito})
        shunin_ni(f"【合言葉の窓口】{g['namae']}さん（{g['mail']}）の問い合わせに、社長のひと言：「{hito}」。まだ何も送っていません。")
        log(f"ひと言 行{g['r']}")
    else:
        kanri({"cmd": "toi_kaku", "r": g["r"], "mail": g["mail"], "joutai": "取り消し", "memo": k})
        log(f"答え無し 行{g['r']} {k}")


def main() -> int:
    OKIBA.mkdir(parents=True, exist_ok=True)
    jou = OKIBA / "ugoiteru.txt"   # 前の回がまだ動いていたら、重ねない
    try:
        if jou.exists() and time.time() - jou.stat().st_mtime < 600:
            return 0
        jou.write_text(str(os.getpid()))
        r = kanri({"cmd": "toi_list"})
        if not r.get("ok"):
            log(f"表を読めない {r.get('err')}")
            return 1
        gyou = r.get("gyou") or []
        if "--miru" in sys.argv:
            print(json.dumps([{"r": g["r"], "joutai": g["joutai"], "kessai": g.get("kessai")} for g in gyou], ensure_ascii=False))
            return 0
        for g in gyou:
            try:
                if g["joutai"] == "受付":
                    fuda_dasu(g)
                elif g["joutai"] == "決裁待ち":
                    kotae_miru(g)
            except Exception as e:
                log(f"行{g.get('r')} で失敗 {type(e).__name__}: {str(e)[:160]}")
        return 0
    except Exception as e:
        log(f"失敗 {type(e).__name__}: {str(e)[:160]}")
        return 1
    finally:
        try:
            jou.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
