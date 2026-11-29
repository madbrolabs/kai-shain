"""合言葉の問い合わせの見張り（2026-11-30 社長「合言葉がわからない方はっていう風に、問い合わせ窓口つけてあげて、その時僕に連絡ください。
誰々がパスワードわかんないみたいですっていう風に。私が OK って言ったら、すぐ教えてあげてください。」）
2026-11-30 決裁ボタンは社長の決めで廃止 → 社長への連絡は受付の課（合言葉＝アカウントの事なので【主任】総務部）へ送る形に直した。

使い方: pythonw -I -X utf8 toiawase_mihari.py                 （1回見て終わる。予定の仕事 KAISHAIN_toiawase が数分おきに呼ぶ。窓は出さない）
        python  -I -X utf8 toiawase_mihari.py --miru           （何もせず、今の行の数と状態だけ出す）
        python  -I -X utf8 toiawase_mihari.py --ok <行>        （社長が OK：名簿にいる人なら ID と合言葉をメールで送る）
        python  -I -X utf8 toiawase_mihari.py --yameru <行>    （社長が やめる：何も送らない）
        python  -I -X utf8 toiawase_mihari.py --hitokoto <行> "言葉"（社長のひと言：何も送らず、言葉を残す）
        答えの3つは KAI社員ページの主任が打つ。打った結果を1行出す（ID・合言葉の値は出さない）。

流れ：
  1. 社員ページの入口の窓口 → ベータ受付の Apps Script の表「合言葉の問い合わせ」に1行（状態＝受付）。
  2. ここが拾って、名簿（kai_id.json）と照らし、【主任】総務部の部屋へ1通（写しを KAI社員ページの主任へ）。状態＝総務部へ。
     総務部が社長に OK か聞き、社長の答えは KAI社員ページの主任へ返る。
  3. 主任が答えを打つ：
     --ok       … 名簿にいる人なら ID と合言葉をメールで送る（Apps Script から・送り主 KAI Lab）。状態＝送った。
                  本人が合言葉を替えていた人は、合言葉を作り直してから送る（前の合言葉は使えなくなる）。
                  名簿に無い人・止めている ID は送らない（新しい合言葉は作らない）。
     --yameru   … 何も送らない。状態＝やめた。
     --hitokoto … 何も送らず、言葉を memo に残す。状態＝ひと言。
ID・合言葉の値は、ログにも表にも知らせにも書かない（メールの本文にだけ入る）。
"""
from __future__ import annotations

import json
import os
import shutil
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
DAI = "合言葉の問い合わせ"
UKETSUKE = "総務部"          # 社長への連絡の受付の課（合言葉＝アカウントの事）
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


def dare(g: dict) -> str | None:
    """問い合わせの ID・名前から、名簿の ID を探す（当たらなければ None）。"""
    h = kai.hyou()
    for s in (g.get("id"), g.get("namae")):
        if s:
            i = kai.id_yomu(s)
            if i in h:
                return i
    return None


def heya_ni(na: str, bun: str) -> str:
    """主任名簿の案件名 na の部屋へ届ける。戻り＝"todoita" など（届かなければ "" ）。"""
    try:
        import heya_pipe
        hh = kai._shunin_heya({"shunin": na})
        if not hh or na not in (hh.get("dai") or "") + (hh.get("namae") or ""):
            log(f"{na} の部屋が見つからない")
            return ""
        k, _ = heya_pipe.todokeru(hh["sid"], bun, kara="社員ページの合言葉の窓口")
        log(f"{na} へ {k}")
        return k if k == "todoita" else ""
    except Exception as e:
        log(f"{na} へ届けられない {e!r}")
        return ""


MADA = OKIBA / "shunin_mada.jsonl"   # 主任の部屋が閉じていて届かなかった知らせ（次の回に届け直す）


def shunin_ni(bun: str) -> str:
    k = heya_ni("KAI社員ページ", bun)
    if not k:
        with open(MADA, "a", encoding="utf-8") as f:
            f.write(json.dumps({"bun": bun}, ensure_ascii=False) + "\n")
    return k


def shunin_todokenaoshi() -> None:
    if not MADA.exists():
        return
    nokori = []
    for l in MADA.read_text(encoding="utf-8").splitlines():
        try:
            bun = json.loads(l)["bun"]
        except Exception:
            continue
        if nokori or not heya_ni("KAI社員ページ", bun):
            nokori.append(l)
    if nokori:
        MADA.write_text("\n".join(nokori) + "\n", encoding="utf-8")
    else:
        MADA.unlink()


def tameshi(g: dict) -> bool:
    return g.get("namae") == "試し" and str(g.get("mail", "")).endswith("@example.com")


def soumu_ni(g: dict) -> None:
    """問い合わせを総務部へ1通（写しを主任へ）。届いたら状態＝総務部へ。届かなければ次の回にやり直す。"""
    i = dare(g)
    h = kai.hyou()
    a = h.get(i) if i else None
    hito = f"{g['namae']}さん（{g['mail']}）"
    if a and not a.get("teishi"):
        mie = f"名簿の{a.get('namae')}と同じ人に見えます。"
        if a.get("shoki"):
            oseba = "OK なら、その人に ID と合言葉をメールで送ります。"
        else:
            oseba = "OK なら、その人の合言葉を作り直して（今の合言葉は使えなくなります）、ID と新しい合言葉をメールで送ります。"
        memo = f"名簿 {i}"
    elif a:
        mie = f"名簿の{a.get('namae')}に見えますが、その ID は止めてあります。"
        oseba = "OK でも何も送りません（止めてある ID なので）。"
        memo = f"名簿 {i}（止めてある）"
    else:
        mie = "名簿に無い人です。"
        oseba = "OK でも何も送りません（名簿に無い人なので）。作ってあげる時は、ひと言で「この人に作って」と返してください。"
        memo = "名簿に無い"
    atama = "【試しです・社長には聞かないでください】\n" if tameshi(g) else ""
    bun = (f"{atama}【合言葉の問い合わせ】{g['namae']}さんが合言葉がわからないそうです。社長に OK か聞いてください。\n"
           f"・誰から：{hito}。{mie}\n"
           f"・届いた日時：{g.get('nichiji')}／ID の欄：{g.get('id') or '（空）'}／一言：{g.get('hito') or '（空）'}\n"
           f"・OK だと：{oseba}\n"
           f"・やめる だと：何も送りません。\n"
           f"・危ない所：名乗りが本人か分かりません。知らない人なら やめる にしてください。\n"
           f"（社員ページの入口の「合言葉がわからない方はこちら」から届きました。表の行 {g['r']}）\n"
           f"社長の答え（OK／やめる／ひと言）は【主任】KAI社員ページへ返してください。")
    if not heya_ni(UKETSUKE, bun):
        log(f"総務部へ届かない 行{g['r']}（次の回にやり直す）")
        return
    shunin_ni("【写し】" + bun + f"\n（主任へ：答えが来たら toiawase_mihari.py --ok {g['r']}／--yameru {g['r']}／--hitokoto {g['r']} \"言葉\"）")
    kanri({"cmd": "toi_kaku", "r": g["r"], "mail": g["mail"], "joutai": "総務部へ", "kessai": "", "memo": memo})
    log(f"総務部へ送った 行{g['r']} {memo}")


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


def kotaeru(r: int, k: str, hito: str = "") -> str:
    """主任が打つ社長の答え。戻り＝1行の結果（ID・合言葉の値は入れない）。"""
    res = kanri({"cmd": "toi_list"})
    if not res.get("ok"):
        return f"表を読めません（{res.get('err')}）"
    g = next((x for x in res.get("gyou") or [] if int(x["r"]) == r), None)
    if not g:
        return f"行{r} は答え待ちの行ではありません（もう済んでいるか、行の番号が違います）"
    if k == "ok":
        j = okuru(g)
        if not j:
            return f"行{r}：送れませんでした（{LOG} を見てください）。表はそのまま＝打ち直せます"
        if j != "送った":
            kanri({"cmd": "toi_kaku", "r": r, "mail": g["mail"], "joutai": j})
        return f"行{r}（{g['namae']}さん）：OK → {j}"
    if k == "yameru":
        kanri({"cmd": "toi_kaku", "r": r, "mail": g["mail"], "joutai": "やめた"})
        log(f"やめた 行{r}")
        return f"行{r}（{g['namae']}さん）：やめた（何も送っていません）"
    kanri({"cmd": "toi_kaku", "r": r, "mail": g["mail"], "joutai": "ひと言", "memo": hito})
    log(f"ひと言 行{r}")
    return f"行{r}（{g['namae']}さん）：ひと言を残しました（何も送っていません）"


def main() -> int:
    OKIBA.mkdir(parents=True, exist_ok=True)
    for f, k in (("--ok", "ok"), ("--yameru", "yameru"), ("--hitokoto", "hitokoto")):
        if f in sys.argv:
            a = sys.argv[sys.argv.index(f) + 1:]
            if not a or not a[0].isdigit() or (k == "hitokoto" and len(a) < 2):
                print(f"使い方: {f} <行>" + (' "言葉"' if k == "hitokoto" else ""))
                return 2
            try:
                print(kotaeru(int(a[0]), k, a[1][:300] if k == "hitokoto" else ""))
                return 0
            except Exception as e:
                log(f"答え {k} 行{a[0]} で失敗 {type(e).__name__}: {str(e)[:160]}")
                print(f"行{a[0]}：失敗しました（{type(e).__name__}）")
                return 1
    jou = OKIBA / "ugoiteru.txt"   # 前の回がまだ動いていたら、重ねない
    try:
        if jou.exists() and time.time() - jou.stat().st_mtime < 600:
            return 0
        jou.write_text(str(os.getpid()))
        shunin_todokenaoshi()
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
                if g["joutai"] in ("受付", "決裁待ち"):   # 決裁待ち＝決裁ボタンの頃の残り。総務部へ送り直す
                    soumu_ni(g)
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
