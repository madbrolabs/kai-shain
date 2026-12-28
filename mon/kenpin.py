"""主任が、人の出した仮の更新（プルリクエスト）を「見た」と記す道具。見た版（コミット）まで控えるので、後から中身が変わると検品は無効に戻る。

使い方:
  python -I -X utf8 C:/cl/kai_shain_honban/mon/kenpin.py miru  <倉庫> <番号>          今の版と、変わったファイルを出す（動かさない・書かない）
  python -I -X utf8 C:/cl/kai_shain_honban/mon/kenpin.py sumi  <倉庫> <番号> <版> [確かめた事の文のファイル]     読んだ版を検品済みにする（版は miru で出た物）
      （プロジェクトページの倉庫 kai-… では文が要る。「主任の AI が確かめた事」として、本人とリーダーが読む。動いたか・気をつける所を1〜2文で。決める人の LINE へも知らせる）
  python -I -X utf8 C:/cl/kai_shain_honban/mon/kenpin.py modosu <倉庫> <番号>         検品を取り消す
  python -I -X utf8 C:/cl/kai_shain_honban/mon/kenpin.py naoshi <倉庫> <番号> <文のファイル>  直してほしい所を、GitHub の更新にコメントで書き、出した人の LINE の部屋へも知らせる
      （文は本人が読む。ていねいに・何をどう直すかを番号で。中の話や置き場は書かない。LINE には頭の600字まで）
  python -I -X utf8 C:/cl/kai_shain_honban/mon/kenpin.py ireta <倉庫> <番号> "<1行>"  採用された案を、主任が本物に入れて出した後に押す（頁に「本物に入りました」と出て、本人へ知らせる）
      （プロジェクトページの「更新の歴」にも、出した人の名前つきで1行載る。使う人に見える違いが無い時は、1行の代わりに nashi。rireki.py noseru … --an と同じ）
  python -I -X utf8 C:/cl/kai_shain_honban/mon/kenpin.py torikeshi <倉庫> <番号>      社長が採用を取り消したが自動で戻せなかった案を、主任が写しから戻した後に押す（取り消し済みと記し、本人へ知らせる）
  python -I -X utf8 C:/cl/kai_shain_honban/mon/kenpin.py main  <倉庫> <版>            プロジェクトページの倉庫で、人が本流へ直に入れた物を読み、元に戻した時に押す（本人へ、枝からの出し直しを頼む）。版＝いまの本流の版
決まり：動かす前に、gh pr diff で中身を全部読む（miru の一覧は名前だけ）。鍵・外への送信・ファイルの消し込み・自動で動く仕掛け（.github）が足されていないかを見る。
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
mon.pj_tsunagu()

FUDA = "主任の検品済み"


def pr(repo: str, n: int) -> dict:
    g = mon.gh("pr", "view", str(n), "--repo", f"{mon.OWNER}/{repo}", "--json", "title,author,state,headRefOid,files,changedFiles,baseRefName,url")
    if g.returncode:
        raise SystemExit("読めませんでした：" + g.stderr.strip()[-200:])
    return json.loads(g.stdout)


def honryuu(repo: str, ban: str) -> int:
    """人が直に入れた物を読んだ、と控える。読んだ版が、いまの本流の版と同じ時だけ。"""
    if not (mon.PJ and mon.PJ.pj_repo(repo)):
        print("プロジェクトページの倉庫ではありません：" + repo)
        return 1
    xs = mon.PJ.honryuu_ugoki(repo)
    g = mon.gh("api", f"repos/{mon.OWNER}/{repo}/git/ref/heads/main", "--jq", ".object.sha")
    if g.returncode or g.stdout.strip() != ban:
        print(f"読んだ版と、いまの本流の版が違います（いま {g.stdout.strip() or '読めません'}）")
        return 1
    n = len(mon.PJ.honryuu_mada(repo, xs))
    mon.PJ.honryuu_yonda(repo, xs)
    mon.log(f"本流を読んだ {repo} {ban[:7]}（直に入った物 {n}）")
    print(f"本流を {ban[:7]} まで読んだと控えました（直に入った物 {n} 件・出し直しを頼んだ案 {mon.PJ.soto_shiraseru(repo)} 件）")
    return 0


def main(a: list[str]) -> int:
    if len(a) == 3 and a[0] == "main":
        return honryuu(a[1], a[2])
    if len(a) < 3 or a[0] not in ("miru", "sumi", "modosu", "naoshi", "ireta", "torikeshi") or not a[2].isdigit() or (a[0] == "naoshi" and len(a) != 4) or (a[0] == "sumi" and len(a) not in (4, 5)) or (a[0] == "ireta" and len(a) > 4):
        print(__doc__)
        return 2
    shu, repo, n = a[0], a[1], int(a[2])
    if repo not in [s.get("repo") for s in mon.kaihatsu() if s.get("repo")]:
        print("社員ページに載っていない倉庫です：" + repo)
        return 1
    kid = f"{repo}#{n}"
    P = mon.PJ.pj_repo(repo) if mon.PJ else None  # プロジェクトページのソフトなら、その表の1件
    if shu in ("ireta", "torikeshi"):
        try:
            if P and shu == "ireta" and not mon.PJ.ireru_yoi(P, n).get("ireta"):
                if len(a) == 3:
                    print(f'更新の歴に載せる1行を付けて、もう一度押してください（人の書いた題は、そのまま載せません）：kenpin.py ireta {repo} {n} "<使う人に見える違いを1行>"\n見える違いが無い時：kenpin.py ireta {repo} {n} nashi')
                    return 1
                print(mon.PJ.reki().an_nashi(P, n) if a[3] == "nashi" else mon.PJ.reki().noseru(P, a[3], [n]))
                return 0
            print((mon.PJ.ireta if shu == "ireta" else mon.PJ.modoshita)(P, n) if P else "プロジェクトページの倉庫ではありません：" + repo)
            return 0 if P else 1
        except ValueError as e:
            print(e)
            return 1
    if shu == "modosu":
        h = mon.rj(mon.KENPIN, {})
        h.pop(kid, None)
        mon.wj(mon.KENPIN, h)
        mon.gh("api", "-X", "DELETE", f"repos/{mon.OWNER}/{repo}/issues/{n}/labels/{quote(FUDA)}")
        print("検品を取り消しました：" + kid)
        return 0
    p = pr(repo, n)
    if shu == "naoshi":
        bun = Path(a[3]).read_text(encoding="utf-8-sig").strip()
        dare = (p.get("author") or {}).get("login", "")
        if not bun or p["state"] != "OPEN":
            print("文が空か、もう閉じている更新です")
            return 1
        g = mon.gh("pr", "comment", str(n), "--repo", f"{mon.OWNER}/{repo}", "--body", bun + "\n\n（加藤の助手の AI より）")
        if g.returncode:
            print("GitHub に書けませんでした：" + g.stderr.strip()[-160:])
            return 1
        if P:
            mon.PJ.kotoba_tasu(P["id"], n, "shunin", bun[:600], p["headRefOid"])
        kekka = mon.heya_shiraseru(dare, f'出してくださった更新「{mon.kirei(p["title"], 60)}」を読みました。直してほしい所があります。\n{bun[:600]}{"…（続きは下のページ）" if len(bun) > 600 else ""}\n{mon.PJ.an_url(P["id"], n) if P else p["url"]}')
        print(f"GitHub に書きました：{kid}\nLINE の部屋：" + {"": f"{dare} さんの部屋は登録がありません", "ok": "送りました"}.get(kekka, kekka))
        return 0
    sha = p["headRefOid"]
    dame = []
    if p["baseRefName"] != mon.honryuu(repo):  # 別の枝あてだと、その枝に仕込んだ物が差分に出ないまま動く
        dame.append(f'あて先が本流ではありません（{p["baseRefName"]}）。本流あてに直してもらってください')
    if p["changedFiles"] != len(p["files"]):
        dame.append(f'変わったファイルが {p["changedFiles"]} 枚あり、ここには {len(p["files"])} 枚しか出せません。小さく分けて出し直してもらってください')
    if P:  # 本流に直に入った物は、この案の差分には出ない。先に読む
        try:
            if mon.PJ.honryuu_mada(repo):
                dame.append("本流に、採用を通らずに入った物があります。先に読んで、kenpin.py main で控えてください（知らせは頼み帳）")
        except RuntimeError as e:
            dame.append(str(e))
    if shu == "miru":
        print(f'{kid} {mon.hito_no(p["title"])}（{(p.get("author") or {}).get("login", "")}・{p["state"]}・あて先 {p["baseRefName"]}・{p["changedFiles"]} 枚）\n版 {sha}\n{p["url"]}')
        for x in dame:
            print("★検品済みに出来ません：" + x)
        for f in p.get("files", []):
            print(f'  +{f["additions"]} -{f["deletions"]} {f["path"]}' + ("  ← 自動で動く仕掛け。よく読む" if f["path"].startswith(".github/") else ""))
        return 0
    if p["state"] != "OPEN":
        print("もう閉じている更新です")
        return 1
    if dame:
        print("検品済みに出来ません：" + " / ".join(dame))
        return 1
    if not re.fullmatch(r"[0-9a-f]{40}", a[3]) or a[3] != sha:
        print(f"見た版と今の版が違います。もう一度 miru で読み直してください（今の版 {sha}）")
        return 1
    mita = Path(a[4]).read_text(encoding="utf-8-sig").strip() if len(a) == 5 else ""
    if P and not mita:
        print("プロジェクトページの倉庫です。「主任の AI が確かめた事」の文のファイルも付けてください")
        return 1
    h = mon.rj(mon.KENPIN, {})
    h[kid] = {"sha": sha, "hi": mon.ima()}
    mon.wj(mon.KENPIN, h)
    g = mon.gh("api", f"repos/{mon.OWNER}/{repo}/issues/{n}/labels", "-f", f"labels[]={FUDA}")
    if g.returncode:
        print("控えは書きました。GitHub の札だけ付けられませんでした：" + g.stderr.strip()[-160:])
    mon.log(f"検品済み {kid} {sha[:7]}")
    if P:
        print(f'検品済みにしました：{kid} {sha[:7]}\n' + mon.PJ.kenpin_go(repo, n, mita, p["title"], (p.get("author") or {}).get("login", "")))
        return 0
    mon.oshiraseru(f'検品が済みました：{mon.hito_no(p["title"])}（{kid}）。社長に、管理画面（デスクトップの近道「KAI 管理画面」）で採用か見送りを決めてもらってください。')
    print(f"検品済みにしました：{kid} {sha[:7]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(args))
