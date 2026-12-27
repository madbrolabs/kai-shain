"""主任が、人の出した仮の更新（プルリクエスト）を「見た」と記す道具。見た版（コミット）まで控えるので、後から中身が変わると検品は無効に戻る。

使い方:
  python -I -X utf8 C:/cl/kai_shain_honban/mon/kenpin.py miru  <倉庫> <番号>          今の版と、変わったファイルを出す（動かさない・書かない）
  python -I -X utf8 C:/cl/kai_shain_honban/mon/kenpin.py sumi  <倉庫> <番号> <版>     読んだ版を検品済みにする（版は miru で出た物）
  python -I -X utf8 C:/cl/kai_shain_honban/mon/kenpin.py modosu <倉庫> <番号>         検品を取り消す
決まり：動かす前に中身を全部読む。鍵・外への送信・ファイルの消し込み・自動で動く仕掛け（.github）が足されていないかを見る。
控えは <内緒の場所>/kenpin.json。GitHub の札「主任の検品済み」は見た目だけで、社員ページの門番はこの控えを見る。
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote

args = sys.argv[1:]
sys.argv[1:] = [os.environ["KAI_NAISHO"]] if os.environ.get("KAI_NAISHO") else []
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mon  # noqa: E402

FUDA = "主任の検品済み"


def pr(repo: str, n: int) -> dict:
    g = mon.gh("pr", "view", str(n), "--repo", f"{mon.OWNER}/{repo}", "--json", "title,author,state,headRefOid,files,url")
    if g.returncode:
        raise SystemExit("読めませんでした：" + g.stderr.strip()[-200:])
    return json.loads(g.stdout)


def main(a: list[str]) -> int:
    if len(a) < 3 or a[0] not in ("miru", "sumi", "modosu") or not a[2].isdigit() or (a[0] == "sumi" and len(a) != 4):
        print(__doc__)
        return 2
    shu, repo, n = a[0], a[1], int(a[2])
    if repo not in [s.get("repo") for s in mon.kaihatsu() if s.get("repo")]:
        print("社員ページに載っていない倉庫です：" + repo)
        return 1
    kid = f"{repo}#{n}"
    if shu == "modosu":
        h = mon.rj(mon.KENPIN, {})
        h.pop(kid, None)
        mon.wj(mon.KENPIN, h)
        mon.gh("api", "-X", "DELETE", f"repos/{mon.OWNER}/{repo}/issues/{n}/labels/{quote(FUDA)}")
        print("検品を取り消しました：" + kid)
        return 0
    p = pr(repo, n)
    sha = p["headRefOid"]
    if shu == "miru":
        print(f'{kid} {p["title"]}（{(p.get("author") or {}).get("login", "")}・{p["state"]}）\n版 {sha}\n{p["url"]}')
        for f in p.get("files", []):
            print(f'  +{f["additions"]} -{f["deletions"]} {f["path"]}' + ("  ← 自動で動く仕掛け。よく読む" if f["path"].startswith(".github/") else ""))
        return 0
    if p["state"] != "OPEN":
        print("もう閉じている更新です")
        return 1
    if not re.fullmatch(r"[0-9a-f]{40}", a[3]) or a[3] != sha:
        print(f"見た版と今の版が違います。もう一度 miru で読み直してください（今の版 {sha}）")
        return 1
    h = mon.rj(mon.KENPIN, {})
    h[kid] = {"sha": sha, "hi": mon.ima()}
    mon.wj(mon.KENPIN, h)
    g = mon.gh("api", f"repos/{mon.OWNER}/{repo}/issues/{n}/labels", "-f", f"labels[]={FUDA}")
    if g.returncode:
        print("控えは書きました。GitHub の札だけ付けられませんでした：" + g.stderr.strip()[-160:])
    mon.log(f"検品済み {kid} {sha[:7]}")
    mon.oshiraseru(f'検品が済みました：{p["title"]}（{kid}）。社長に、管理画面（デスクトップの近道「KAI 管理画面」）で採用か見送りを決めてもらってください。')
    print(f"検品済みにしました：{kid} {sha[:7]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(args))
