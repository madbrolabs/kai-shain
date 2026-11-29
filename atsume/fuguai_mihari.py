"""不具合の報告の見張り（2026-11-30 社長「ベータテストしてもらうやんか。バグ報告窓口ってあるんか？」→ 主任「ソフトごとにその主任の部屋へ回す」）。

使い方: pythonw -I -X utf8 fuguai_mihari.py            （1回見て終わる。数分おきに呼ぶ。窓は出さない）
        python  -I -X utf8 fuguai_mihari.py --miru     （何もせず、受付のままの行の数だけ出す）

流れ：
  1. kailab.co.jp/fuguai → 応募と同じ Apps Script の不具合の口（uketsuke/koe_gas/Fuguai.js）→ 表「不具合の一覧」に1行（状態＝受付）。
     届いた時のメールの知らせは、Apps Script がベータ受付に頼んで送る（ここではしない）。
  2. ここが「受付」の行を拾い、ソフトの札に合う【主任】の部屋へ1通（写しを KAI社員ページの主任へ）。状態＝主任へ・回した先＝部屋の名前。
     部屋が閉じていて届かなければ、状態は受付のまま（次の回にやり直す）。
  ソフトの札 → 部屋の対応表は内緒の場所（kai_shain_private/fuguai/heya.json）。
  連絡先のメールは知らせに書かない（「あり／なし」だけ。中身は表で見る）。
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

KOKO = Path(__file__).resolve().parent
MON = KOKO.parent / "mon"
NAISHO = Path(os.environ.get("KAI_NAISHO", r"C:\cl\kai_shain_private"))
UKE = NAISHO / "koe_uketsuke"
OKIBA = NAISHO / "fuguai"
LOG = OKIBA / "mihari.log"

sys.path.insert(0, str(MON))
import kai  # noqa: E402  主任の部屋を名簿から探す（感想・合言葉の窓口と同じ物）


def log(s: str) -> None:
    OKIBA.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')} {s}\n")


def kanri(d: dict) -> dict:
    """不具合の口の管理（鍵は himitsu.json から読むだけ。どこにも出さない）。"""
    u = "https://script.google.com/macros/s/" + (UKE / "deploy_id.txt").read_text().strip() + "/exec"
    d = dict(d, a="fu_kanri", key=json.loads((UKE / "himitsu.json").read_text(encoding="utf-8"))["kanri_key"])
    req = urllib.request.Request(u, data=json.dumps(d, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "text/plain"})
    return json.loads(urllib.request.urlopen(req, timeout=90).read().decode("utf-8"))


def heya_ni(na: str, bun: str) -> str:
    """主任名簿の案件名 na の部屋へ届ける。戻り＝部屋の題（届かなければ ""）。"""
    try:
        import heya_pipe
        hh = kai._shunin_heya({"shunin": na})
        if not hh or na not in (hh.get("dai") or "") + (hh.get("namae") or ""):
            log(f"{na} の部屋が見つからない")
            return ""
        k, _ = heya_pipe.todokeru(hh["sid"], bun, kara="kailab.co.jp の不具合の報告")
        log(f"{na} へ {k}")
        return hh.get("dai") or na if k == "todoita" else ""
    except Exception as e:
        log(f"{na} へ届けられない {e!r}")
        return ""


def bunshou(g: dict, hyou: str) -> str:
    tameshi = g["nani"].startswith("【試し")
    fl = g.get("fairu") or []
    return ((("【試しです・直さなくて大丈夫です】\n") if tameshi else "")
            + f"【不具合の報告】{g['soft_na']} に報告が届きました（受付番号 {g['ban']}）。\n"
            + f"・起きたこと：{g['nani'][:600]}\n"
            + f"・いつ頃：{g.get('itsu') or '（空）'}／アプリの版：{g.get('ver') or '（空）'}\n"
            + f"・機種・OS：{g.get('os') or '（空）'}／ブラウザ：{(g.get('browser') or '（空）').splitlines()[0]}／画面：{g.get('gamen') or '（空）'}／言葉：{g.get('kotoba') or '（空）'}\n"
            + f"・写真・録画：{len(fl)}つ" + ("（表の「写真・録画」の欄から開けます）" if fl else "") + "\n"
            + f"・返事の希望：{'あり（連絡先は表に）' if g.get('mail_ari') else 'なし'}\n"
            + f"一覧の表：{hyou}\n"
            + "（kailab.co.jp/fuguai から届きました。この部屋のソフトの不具合として回しています。違うソフトの物なら KAI社員ページの主任へ返してください）")


def main() -> int:
    OKIBA.mkdir(parents=True, exist_ok=True)
    jou = OKIBA / "ugoiteru.txt"
    try:
        if jou.exists() and time.time() - jou.stat().st_mtime < 600:
            return 0
        jou.write_text(str(os.getpid()))
        r = kanri({"cmd": "list"})
        if not r.get("ok"):
            log(f"表を読めない {r.get('err')}")
            return 1
        gyou = r.get("gyou") or []
        if "--miru" in sys.argv:
            print(json.dumps({"uketsuke": len(gyou), "ban": [g["ban"] for g in gyou]}, ensure_ascii=False))
            return 0
        tai = json.loads((OKIBA / "heya.json").read_text(encoding="utf-8"))
        shain = tai.get("shain", "KAI社員ページ")
        for g in gyou:
            try:
                na = tai["soft"].get(g.get("soft") or "", shain)
                bun = bunshou(g, r.get("hyou") or "")
                saki = heya_ni(na, bun)
                if not saki:
                    log(f"{g['ban']} は {na} へ届かない（次の回にやり直す）")
                    continue
                if na != shain:
                    heya_ni(shain, "【写し】" + bun + f"\n（{saki} へ回しました）")
                kanri({"cmd": "kaku", "ban": g["ban"], "joutai": "主任へ", "saki": saki})
                log(f"{g['ban']} を {saki} へ回した")
            except Exception as e:
                log(f"{g.get('ban')} で失敗 {type(e).__name__}: {str(e)[:160]}")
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
