"""プロジェクトページの試験（作り物の GitHub・作り物の内緒の場所。本物には何も送らない）。
使い方: C:/AI/ComfyUI/python_embeded/python.exe -I -X utf8 mon/shiken_project.py            合格＝最後の行が OK
        C:/AI/ComfyUI/python_embeded/python.exe -I -X utf8 mon/shiken_project.py gamen 8899  作り物の中身で頁を出す（画面の試し用・127.0.0.1 だけ・Ctrl+C か /tojiru で終わる）
"""
import asyncio
import base64
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

TMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
N = Path(TMP.name)
GAMEN = sys.argv[1:] if sys.argv[1:2] == ["gamen"] else []
os.environ["KAI_MON_SHIKEN"] = "1"
os.environ["KAI_NAISHO"] = str(N)
ARG = sys.argv[1:]
sys.argv[1:] = [str(N)]
KOKO = Path(__file__).resolve().parent
sys.path[:0] = [str(KOKO), str(KOKO.parent / "atsume")]
import mon  # noqa: E402
import kai  # noqa: E402
import kenpin  # noqa: E402
import project as P  # noqa: E402
import utsushi  # noqa: E402

mon.pj_tsunagu()
A, B, C = "a" * 40, "b" * 40, "c" * 40
PW = "Shiken-no-pw-12"


def gazou(iro):
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (900, 1300), iro).save(b, "PNG")
    return base64.b64encode(b.getvalue()).decode()


class GitHub:
    """作り物の gh。倉庫・仮の更新・招待を覚えていて、書き込みで中身が変わる。"""
    def __init__(self):
        self.souko = {r: {"private": True, "files": {}} for r in ("kai-renshuu", "kai-issen", "kai-hivot")}
        self.pr, self.invi, self.naka, self.yatta, self.diff, self.an, self.dame = {}, {}, {}, [], {}, {}, ""
        self.hito = {"toriyanen", "kame-ai"}

    def tsukuru(self, repo, n, sha, dare="toriyanen", dai="", body="", fs=(("a", 1, 0),), state="OPEN"):
        x = {"number": n, "title": dai or f"直し{n}", "body": body or "変えた所：\n- 秒数を3倍の大きさにした\n- ボタンを下に動かした", "author": {"login": dare}, "state": state,
             "createdAt": "2026-12-27T00:00:00Z", "mergedAt": None, "closedAt": None, "url": f"https://example.invalid/{repo}/{n}", "labels": [], "headRefName": f"kari/x{n}",
             "headRefOid": sha, "baseRefName": "main", "mergedBy": None, "files": [{"path": p, "additions": a, "deletions": d} for p, a, d in fs], "changedFiles": len(fs)}
        self.pr.setdefault(repo, []).insert(0, x)
        return x

    def __call__(self, *a, timeout=90):
        def yoi(o=""):
            return NS(returncode=0, stdout=o if isinstance(o, str) else json.dumps(o), stderr="")

        def ng(s="HTTP 404"):
            return NS(returncode=1, stdout="", stderr=s)
        repo = a[a.index("--repo") + 1].split("/")[1] if "--repo" in a else a[1].split("/")[2] if a[0] == "api" and a[1].startswith("repos/") else next((x.split("/")[2] for x in a if str(x).startswith("repos/")), "")
        kaku = "-X" in a or "-f" in a or a[:2] in (("pr", "merge"), ("pr", "close"), ("pr", "comment"), ("pr", "edit"))
        if kaku:
            self.yatta.append(a)
            if self.dame and self.dame in " ".join(a):
                return ng("GraphQL: Pull Request is not mergeable: the merge commit cannot be cleanly created.")
        if a[:2] == ("pr", "list"):
            return yoi(self.pr.get(repo, []))
        if a[0] == "pr" and a[1] in ("view", "merge", "close"):
            x = next((x for x in self.pr.get(repo, []) if x["number"] == int(a[2])), None)
            if not x:
                return ng()
            if a[1] == "view":
                return yoi("PR_" + a[2] if "--jq" in a else x)
            if a[1] == "merge":
                if "--match-head-commit" in a and a[a.index("--match-head-commit") + 1] != x["headRefOid"]:
                    return ng("Head branch was modified. Review and try the merge again. (head commit)")
                x.update(state="MERGED", mergedAt="2026-12-28T00:00:00Z", mergedBy={"login": "madbrolabs"})
            else:
                x.update(state="CLOSED", closedAt="2026-12-28T00:00:00Z")
            return yoi()
        if a[:2] == ("pr", "diff"):
            return yoi(self.diff.get((repo, int(a[2])), ""))
        if a[0] in ("pr", "issue", "label"):
            return yoi("[]")
        if a[1] == "graphql":
            n = 900 + len(self.yatta)
            self.tsukuru("kai-issen", n, C, dare="madbrolabs", dai="取り消し")
            return yoi(str(n))
        u = next(x for x in a if "/" in str(x))
        if u.startswith("users/"):
            return yoi("User") if u[6:].lower() in self.hito else ng()
        if u == "user/repos":
            na = next(x[5:] for x in a if str(x).startswith("name="))
            self.souko[na] = {"private": True, "files": {"README.md": "aut0"}}
            return yoi("{}")
        s = self.souko.get(repo)
        if not s:
            return ng()
        if "/contents/_an" in u:
            f = self.an.get(u.split("ref=")[-1] if "ref=" in u else "main")
            return yoi([{"name": k, "type": "file", "size": 9, "sha": v[0]} for k, v in f.items()]) if f else ng()
        if "/git/blobs/" in u:
            return yoi(next(v[1] for f in self.an.values() for v in f.values() if v[0] == u.split("/")[-1]))
        if "/contents/" in u:
            f = u.split("/contents/")[1]
            if kaku:
                s["files"][f] = base64.b64decode(next(x[8:] for x in a if str(x).startswith("content="))).decode()
                return yoi("x")
            return yoi("abc") if f in s["files"] else ng()
        if "/invitations" in u:
            if "DELETE" in a:
                self.invi[repo] = [x for x in self.invi.get(repo, []) if str(x["id"]) != u.split("/")[-1]]
                return yoi()
            return yoi(self.invi.get(repo, []))
        if "/collaborators" in u:
            if "PUT" in a:
                na = u.split("/")[-1]
                if na in self.naka.get(repo, []):
                    return yoi()
                self.invi.setdefault(repo, []).append({"id": len(self.yatta), "invitee": {"login": na}, "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "expired": False})
                return yoi('{"id":1}')
            return yoi([{"login": "madbrolabs"}] + [{"login": x} for x in self.naka.get(repo, [])])
        if u.endswith("/actions/secrets"):
            return yoi("0")
        if "/branches/" in u:
            return yoi("false")
        j = a[-1]
        return yoi("main" if j == ".default_branch" else "true" if j == ".private" else "true,false")


def okuba():
    """作り物の置き場：社長・岩田・亀井と、ソフトの表・アイディア。"""
    for f in sorted(N.rglob("*"), reverse=True):
        with contextlib.suppress(OSError):
            f.unlink() if f.is_file() else f.rmdir()
    P.d().mkdir(parents=True, exist_ok=True)
    (N / "secret").mkdir(exist_ok=True)
    mon.wj(N / "secret" / "mon.json", {"shain": "s", "shachou": "k", "cookie": "試験の鍵"})
    mon.wj(N / "settei.json", {"soft": [], "line_heya": {"toriyanen": "岩田さん"}, "kaihatsu_hoka": [{"id": "renshuu", "namae": "練習の倉庫", "repo": "kai-renshuu", "renshuu": True, "shoutai": True}]})
    mon.wj(N / "kai_id_settei.json", {"iri": True})
    h = kai.pw_kata(PW)
    mon.wj(N / "kai_id.json", {"setsumei": "", "id": {i: {"namae": na, "dare": "", "kubun": k, "hash": h, "shoki": False} for i, na, k in
                                                   (("shachou", "ほんみょう", "shachou"), ("iwata", "岩田くん", "shain"), ("kamei", "亀井さん", "shain"))}})
    mon.wj(P.d() / "hyou.json", {"tameshi_url": "http://tameshi.localhost:8899", "kakusu": ["kakureta"], "project": [
        {"id": "renshuu", "na": "はじめての練習", "hito": "名簿に1行足して、送り方を覚えます。", "repo": "kai-renshuu", "j": "ok", "renshuu": True},
        {"id": "issen", "na": "一閃", "hito": "合図で斬る。あなたは、何秒？", "repo": "kai-issen", "j": "ok", "ate": "剣ゲーム2", "tameshi": "shizuka", "hajime": "index.html", "hoshii": ["結果を見せやすくしたい"], "chuui": ["直すのは src/ だけ"], "moto": {"repo": "issen"}},
        {"id": "hivot", "na": "HIVOT", "hito": "しゃべるだけで動く、AI の相棒。", "repo": "kai-hivot", "j": "ok", "tameshi": "shizuka", "moto": {"repo": "hivot"}},
        {"id": "babel", "na": "バベル", "hito": "話した言葉が、相手の言葉で同時に出る。", "j": "junbi"}]})
    mon.wj(P.d() / "hito.json", {"iwata": {"github": "toriyanen"}})
    fuda = [{"id": f"i{n}", "daimei": f"アイディア{n}", "hitokoto": f"これは{n}番目の案です。", "imamade": "手でやっていた", "korekara": "話すだけで出来る", "dekiru": ["1つ目", "2つ目"], "dankai": "アイディア", "dare": "加藤"} for n in range(1, 10)]
    fuda += [{"id": "tsukutteru", "daimei": "もう作っている物", "hitokoto": "x", "dankai": "作る（主任を立てた）", "dare": "加藤"}, {"id": "tokkyo", "daimei": "ひみつの物", "hitokoto": "x", "dankai": "特許の下書きに足した", "dare": "加藤"},
             {"id": "kakureta", "daimei": "かくす物", "hitokoto": "x", "dankai": "アイディア", "dare": ""}]
    (N / "yaritai").mkdir(exist_ok=True)
    mon.wj(N / "yaritai" / "yaritai.json", {"fuda": [dict(f, hitokoto=f["hitokoto"] + "（内輪の話）") for f in fuda]})
    (N / "out").mkdir(exist_ok=True)
    for f in ("data.json", "data_shain.json"):
        mon.wj(N / "out" / f, {"soft": [], "lab_dameshi": [], "tsukutta": "2026-12-28T00:00", "hoka": {"yaritai": {"fuda": [f for f in fuda if f["id"] != "tokkyo"]}}})


def matsu():
    """裏で動く倉庫づくりが済むまで待つ。"""
    for _ in range(200):
        if not any(p["j"] == "tsukuru" for p in P.hyou()):
            time.sleep(0.05)
            return
        time.sleep(0.02)


class Moto(unittest.TestCase):
    def setUp(self):
        okuba()
        kai.SIPPAI.clear()
        self.g = mon.gh = GitHub()
        mon.atsumeru()

    def log(self):
        return (N / "mon.log").read_text(encoding="utf-8")

    def a(self, i):
        x = kai.hyou()[i]
        return {"id": i, "namae": x["namae"], "dare": "", "kubun": x["kubun"], "shoki": False}

    def renshuu_zumi(self, *ii):
        h = P._y("hito.json", {})
        for i in ii:
            h.setdefault(i, {})["renshuu"] = "2026-12-28"
        P._k("hito.json", h)

    def ken(self, n, sha=A, repo="kai-issen", bun="動きました。"):
        f = N / "mita.txt"
        f.write_text(bun, encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()) as o:
            r = kenpin.main(["sumi", repo, str(n), sha, str(f)])
        return r, o.getvalue()

    def kime(self, i, n, k, sha=A, pid="issen"):
        async def f():
            r = await P.kettei(self.a(i), pid, n, sha, k)
            while mon.ATO:
                await asyncio.sleep(0.01)
            return r
        return asyncio.run(f())

    def an(self, i, n, pid="issen"):
        return next(x for x in P.ichiran(self.a(i))["an"] if x["n"] == n and x["p"] == pid)


class Nagare(Moto):
    def test_renshuu_kara_sanka(self):
        """練習 → 機械が通す → 本物のソフトに参加できる"""
        iw = self.a("iwata")
        with self.assertRaisesRegex(ValueError, "練習"):
            P.hairu(iw, "issen", "")
        self.assertEqual(P.hairu(iw, "renshuu", ""), {"ok": True, "shoutai": "shoutai"})
        self.assertEqual(P.hairu(iw, "renshuu", ""), {"ok": True, "shoutai": "shoutai"})
        self.assertEqual(len(self.g.invi["kai-renshuu"]), 1, "招待を二重に出した")
        self.assertIn("kari/iwata-meibo", P.setsumei(iw, "renshuu"))
        self.g.tsukuru("kai-renshuu", 5, A, dai="名簿に名前を足す", fs=(("名簿.md", 1, 0),))
        self.g.diff["kai-renshuu", 5] = "+++ b/名簿.md\n+- 岩田：よろしくお願いします"
        mon.atsumeru()
        self.assertEqual(self.an("iwata", 5, "renshuu")["j"], "saiyou")
        self.assertTrue(P.ichiran(iw)["ore"]["renshuu"])
        self.assertEqual(self.log().count("練習はこれで終わり"), 1)
        mon.atsumeru()
        self.assertEqual(self.log().count("練習はこれで終わり"), 1)
        self.assertNotIn("仮の更新が届きました", self.log())
        self.assertTrue(P.hairu(iw, "issen", "")["ok"])
        p = next(p for p in P.ichiran(iw)["project"] if p["id"] == "issen")
        self.assertTrue(p["haitta"])
        self.assertEqual(p["naka"], ["岩田さん"])

    def test_renshuu_katachi_chigai(self):
        """名簿に足すだけ以外は、機械は通さない"""
        for n, (fs, diff) in enumerate([
                ((("名簿.md", 1, 0), ("b", 1, 0)), "+- 岩田"), ((("名簿.md", 1, 5),), "+- 岩田"), ((("名簿.md", 9, 0),), "+- 岩田"), ((("README.md", 1, 0),), "+- 岩田"),
                ((("名簿.md", 1, 0),), "+- 岩田 https://evil.invalid"), ((("名簿.md", 1, 0),), "+- 岩田 090-1234-5678"), ((("名簿.md", 1, 0),), "+- 岩田 <img>"), ((("名簿.md", 1, 0),), "+- " + "あ" * 80)], 1):
            self.g.tsukuru("kai-renshuu", n, A, fs=fs)
            self.g.diff["kai-renshuu", n] = diff
        mon.atsumeru()
        self.assertFalse([x for x in self.g.yatta if x[:2] == ("pr", "merge")])
        self.assertFalse(P._y("hito.json", {})["iwata"].get("renshuu"))
        self.assertIn("仮の更新が届きました", self.log())

    def test_github_no_namae(self):
        k = self.a("kamei")
        self.assertTrue(P.hairu(k, "renshuu", "").get("github"))
        self.assertIn("見つかりません", P.hairu(k, "renshuu", "inai-hito")["naze"])
        self.assertIn("ほかの人", P.hairu(k, "renshuu", "ToriYanen")["naze"])
        self.assertIn("だけです", P.hairu(k, "renshuu", "a b;c")["naze"])
        self.assertIn("だけです", P.hairu(k, "renshuu", "madbrolabs")["naze"])
        self.assertTrue(P.hairu(k, "renshuu", "@kame-ai")["ok"])
        self.assertEqual(P._y("hito.json", {})["kamei"]["github"], "kame-ai")

    def test_kigire_no_shoutai(self):
        self.renshuu_zumi("iwata")
        self.g.invi["kai-issen"] = [{"id": 7, "invitee": {"login": "Toriyanen"}, "created_at": "2026-11-28T14:07:50Z", "expired": True}]
        self.assertEqual(P.hairu(self.a("iwata"), "issen", "")["shoutai"], "shoutai")
        self.assertEqual([x["id"] != 7 for x in self.g.invi["kai-issen"]], [True])

    def test_an_kara_honmono_made(self):
        """案が届く → 主任が確かめる → リーダーが採用 → 本物に入る → 社長が取り消す"""
        self.g.tsukuru("kai-issen", 1, A, dai="結果の秒数を、大きくしました")
        self.g.an[A] = {"mae.png": ("s1", gazou("red")), "ato.png": ("s2", gazou("blue")), "x.svg": ("s3", "AAAA")}
        mon.atsumeru()
        x = self.an("iwata", 1)
        self.assertEqual((x["j"], x["boku"], x["mae"], x["ato"], x["tamesu"], x["jibun"]), ("kakunin", False, True, True, False, True))
        self.assertEqual(x["nani"], ["秒数を3倍の大きさにした", "ボタンを下に動かした"])
        self.assertIn("知らせ→剣ゲーム2", self.log())
        self.assertEqual(self.kime("shachou", 1, "saiyou")[1], 409, "主任が見る前に採用できた")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(kenpin.main(["sumi", "kai-issen", "1", A]), 1, "確かめた事が無いのに通った")
        self.assertEqual(self.ken(1)[0], 0)
        self.assertIn("社長へ：岩田さんから、一閃の案が届いています", self.log())
        x = self.an("shachou", 1)
        self.assertEqual((x["j"], x["boku"], x["tamesu"], x["mita"], x["kimeru"]), ("machi", True, True, "動きました。", "加藤さん"))
        self.assertFalse(self.an("iwata", 1)["boku"])
        self.assertEqual(self.kime("iwata", 1, "saiyou")[1], 403)
        self.assertEqual(self.kime("kamei", 1, "miokuri")[1], 403)
        self.assertNotEqual(self.kime("shachou", 1, "saiyou", sha=B)[1], 200, "見ていない版を採用できた")
        self.assertEqual(self.kime("shachou", 1, "saiyou"), ({"ok": True}, 200))
        self.assertEqual(self.kime("shachou", 1, "saiyou")[1], 409)
        x = self.an("iwata", 1)
        self.assertEqual((x["j"], x["kimeta"], x["ireta"], x["torikesu"]), ("saiyou", "加藤さん", False, False))
        self.assertIn("部屋→岩田さん：岩田さん、一閃の「結果の秒数を、大きくしました」が採用になりました", self.log())
        self.assertIn("本物へ入れてください", self.log())
        self.assertTrue(utsushi.mada("issen"))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(kenpin.main(["ireta", "kai-issen", "1"]), 0)
        self.assertTrue(self.an("iwata", 1)["ireta"])
        self.assertFalse(utsushi.mada("issen"))
        with self.assertRaises(PermissionError):
            P.torikesu(self.a("iwata"), "issen", 1)
        self.assertTrue(P.torikesu(self.a("shachou"), "issen", 1)["ok"])
        self.assertEqual(self.an("iwata", 1)["j"], "torikeshi")
        self.assertIn("本物からも外してください", self.log())
        self.assertEqual([json.loads(l)["shu"] for l in (P.d() / "kiroku.jsonl").read_text(encoding="utf-8").splitlines()], ["saiyou", "torikeshi"])
        self.assertNotIn("ほんみょう", self.log() + json.dumps(P.ichiran(self.a("iwata")), ensure_ascii=False))

    def test_torikesenai(self):
        self.g.tsukuru("kai-issen", 1, A)
        mon.atsumeru()
        self.ken(1)
        self.kime("shachou", 1, "saiyou")
        self.g.dame = "pr merge 9"
        P.time.sleep, moto = (lambda s: None), P.time.sleep
        try:
            with self.assertRaisesRegex(ValueError, "主任に、戻すよう"):
                P.torikesu(self.a("shachou"), "issen", 1)
        finally:
            P.time.sleep = moto
        self.assertEqual(self.an("shachou", 1)["j"], "saiyou")
        self.assertIn("手で戻してください", self.log())

    def test_kasanatta(self):
        self.g.tsukuru("kai-issen", 1, A)
        mon.atsumeru()
        self.ken(1)
        self.g.dame = "pr merge 1"
        o, s = self.kime("shachou", 1, "saiyou")
        self.assertFalse(o["ok"])
        self.assertIn("ほかの更新と同じ所", o["naze"])
        self.assertEqual(self.an("shachou", 1)["j"], "machi")

    def test_hitokoto_to_naoshi(self):
        self.g.tsukuru("kai-issen", 1, A)
        mon.atsumeru()
        self.ken(1)
        with self.assertRaises(PermissionError):
            P.hitokoto(self.a("iwata"), "issen", 1, "x")
        P.hitokoto(self.a("shachou"), "issen", 1, "いいね。\n金色にしてみて")
        x = self.an("iwata", 1)
        self.assertEqual((x["j"], x["kotoba"][0]["d"]), ("naoshi", "加藤さん"))
        self.assertTrue(self.an("shachou", 1)["boku"], "ひとことの後に、採用できなくなった")
        self.assertIn("加藤さんからひとことです。\n「いいね。\n金色にしてみて」", self.log())
        self.g.pr["kai-issen"][0]["headRefOid"] = B
        mon.atsumeru()
        x = self.an("shachou", 1)
        self.assertEqual((x["j"], x["boku"], x["kawatta"]), ("kakunin", False, True))
        self.ken(1, B)
        self.assertEqual(self.an("shachou", 1)["j"], "machi")

    def test_leader(self):
        """リーダーを替えると、決める人が移る。リーダー本人の案は社長が決める"""
        with self.assertRaises(PermissionError):
            P.leader_kaeru(self.a("iwata"), "issen", "iwata")
        P.leader_kaeru(self.a("shachou"), "issen", "iwata")
        self.g.tsukuru("kai-issen", 1, A)
        self.g.tsukuru("kai-issen", 2, B, dare="kame-ai")
        P._k("hito.json", {"iwata": {"github": "toriyanen"}, "kamei": {"github": "kame-ai"}})
        mon.atsumeru()
        self.ken(1)
        self.ken(2, B)
        self.assertEqual((self.an("iwata", 1)["boku"], self.an("shachou", 1)["boku"]), (False, True))
        self.assertEqual((self.an("iwata", 2)["boku"], self.an("shachou", 2)["boku"]), (True, False))
        self.assertEqual(self.kime("iwata", 1, "saiyou")[1], 403, "自分の案を自分で採用できた")
        self.assertEqual(self.kime("iwata", 2, "miokuri", sha=B)[1], 200)
        self.assertEqual((self.an("kamei", 2)["j"], self.an("kamei", 2)["kimeta"]), ("miokuri", "岩田さん"))

    def test_saisoku(self):
        """主任の確認待ちが長い時、社長へ1回だけ"""
        self.g.tsukuru("kai-issen", 1, A)
        mon.atsumeru()
        P.an_kaku("issen", 1, mita_machi={"sha": A, "kara": time.time() - 7 * 3600})
        moto = P.dt.datetime

        class Hiru(moto):
            @classmethod
            def now(cls, tz=None):
                return moto(2026, 12, 28, 12, tzinfo=tz)
        P.dt.datetime, utsushi.mainichi, m = Hiru, (lambda i: None), utsushi.mainichi
        try:
            mon.atsumeru()
            mon.atsumeru()
        finally:
            P.dt.datetime, utsushi.mainichi = moto, m
        self.assertEqual(self.log().count("確認待ちのまま"), 1)


class Kikaku(Moto):
    def test_naraberu(self):
        for i in ("shachou", "iwata"):
            ids = [x["id"] for x in P.ichiran(self.a(i))["idea"]]
            self.assertEqual(ids, [f"i{n}" for n in range(1, 10)])
        self.assertNotIn("内輪の話", json.dumps(P.ichiran(self.a("shachou")), ensure_ascii=False))

    def test_te_wo_ageru(self):
        """やってみたい → 社長が OK → 倉庫とページが出来て、その人がリーダー"""
        iw, sh = self.a("iwata"), self.a("shachou")
        self.assertTrue(P.yaru(iw, "i3", "やります")["machi"])
        self.assertTrue(P.yaru(iw, "i3", "やります")["machi"])
        self.assertEqual(next(x for x in P.ichiran(iw)["idea"] if x["id"] == "i3")["te"], "machi")
        self.assertEqual(P.ichiran(iw)["te"], [])
        t = P.ichiran(sh)["te"]
        self.assertEqual([(x["dare"], x["dai"], x["b"]) for x in t], [("岩田さん", "アイディア3", "やります")])
        self.assertEqual(P.yaru_kettei(t[0]["id"], "ok"), {"ok": True, "p": "i3"})
        matsu()
        o = P.ichiran(iw)
        p = next(p for p in o["project"] if p["id"] == "i3")
        self.assertEqual((p["j"], p["leader"], p["haitta"], p["jiyuu"]), ("ok", "岩田さん", True, True))
        self.assertNotIn("i3", [x["id"] for x in o["idea"]])
        self.assertIn("アイディア3", self.g.souko["kai-i3"]["files"]["README.md"])
        self.assertNotIn("内輪", self.g.souko["kai-i3"]["files"]["README.md"])
        self.assertEqual(self.g.invi["kai-i3"][0]["invitee"]["login"], "toriyanen")
        self.assertIn("まっさらな倉庫", P.setsumei(iw, "i3"))
        self.assertNotIn("本流（main）へ直接送らない", P.setsumei(iw, "i3"))
        self.assertIn("本流（main）へ直接送らない", P.setsumei(self.a("kamei"), "i3"))
        # リーダーが自分で入れた物は「勝手に入れた」と知らせない
        x = self.g.tsukuru("kai-i3", 1, A, state="MERGED")
        x["mergedBy"] = {"login": "toriyanen"}
        mon.atsumeru()
        self.assertNotIn("採用を通らずに", self.log())

    def test_miokuri(self):
        P.yaru(self.a("iwata"), "i2", "")
        P.yaru_kettei(P.te(self.a("shachou"))[0]["id"], "miokuri")
        self.assertIn("「アイディア2」は、今回は見送り", self.log())
        self.assertEqual(P.te(self.a("shachou")), [])
        self.assertEqual(next(x for x in P.idea(self.a("iwata")) if x["id"] == "i2")["te"], "miokuri")

    def test_atarashii(self):
        """新しい企画：社長が出せばすぐ始まる・ほかの人は返事待ち・だれかにやってほしい"""
        r = P.kikaku(self.a("shachou"), "ねこの辞書", "鳴き声の意味を引く", True)
        matsu()
        p = next(p for p in P.hyou() if p["id"] == r["p"])
        self.assertEqual((p["na"], p["j"], P.leader(p["id"])), ("ねこの辞書", "ok", "shachou"))
        self.assertRegex(p["repo"], r"^kai-k-[0-9a-f]{8}$")
        r = P.kikaku(self.a("iwata"), "いぬの辞書", "鳴き声の意味を引く", True)
        self.assertTrue(r["machi"])
        self.assertEqual(P.te(self.a("shachou"))[0]["dai"], "いぬの辞書")
        with self.assertRaisesRegex(ValueError, "同じ名前"):
            P.kikaku(self.a("iwata"), "いぬの辞書", "x", False)
        r = P.kikaku(self.a("iwata"), "<b>とりの辞書", "だれか", False)
        self.assertIn("新しいアイディアが置かれました", self.log())
        self.assertEqual([x["shimau"] for i in ("iwata", "kamei", "shachou") for x in P.idea(self.a(i)) if x["id"] == r["fuda"]], [True, False, True])
        with self.assertRaises(ValueError):
            P.shimau(self.a("kamei"), r["fuda"])
        P.shimau(self.a("iwata"), r["fuda"])
        self.assertNotIn(r["fuda"], [x["id"] for x in P.idea(self.a("iwata"))])
        with self.assertRaises(ValueError):
            P.kikaku(self.a("iwata"), " ", "x", False)

    def test_tochuu_de_tomatta(self):
        """倉庫づくりが途中で止まっても、次の集めで続きが出来る"""
        self.g.dame = "contents/index.html"
        P.hajimeru("i4", "iwata")
        for _ in range(100):
            if "まだ用意できていません" in self.log():
                break
            time.sleep(0.02)
        self.assertEqual(next(p for p in P.ichiran(self.a("iwata"))["project"] if p["id"] == "i4")["j"], "tsukuru")
        self.g.dame = ""
        mon.atsumeru()
        self.assertEqual(P.pj("i4")["j"], "ok")

    def test_koukai_no_souko(self):
        """公開の倉庫になっていたら、何も入れない"""
        self.g.souko["kai-i5"] = {"private": False, "files": {}}
        moto, g = self.g.__class__.__call__, self.g
        mon.gh = lambda *a, **k: NS(returncode=0, stdout="false", stderr="") if a[:2] == ("api", "repos/madbrolabs/kai-i5") else moto(g, *a, **k)
        P.hajimeru("i5", "iwata")
        for _ in range(100):
            if "まだ用意できていません" in self.log():
                break
            time.sleep(0.02)
        self.assertEqual(self.g.souko["kai-i5"]["files"], {})


class Utsushi(Moto):
    def test_mihari(self):
        utsushi.tsunagu(mon)
        p = {"moto": {"yoshi": ["ok.txt:mail"]}}
        naka = {"a.js": b"const k='sk-abcdefghijklmnopqrstuvwx'", "b.js": b"// C:\\Users\\taro\\x", "c.md": "これは特許の話".encode(), "d.txt": b"a@b.example.com", "ok.txt": b"a@b.example.com",
                "e.html": b"http://pc.tail123.ts.net/", "f.txt": b"090-1234-5678", "g.txt": b"0.21 1.5.1 2026-12-28 x@users.noreply.github.com", "h.bin": b"\0\0sk-abcdefghijklmnopqrstuvwx"}
        self.assertEqual({x.split(":")[0] for x in utsushi.shiraberu(p, naka)}, {"a.js", "b.js", "c.md", "d.txt", "e.html", "f.txt"})

    def test_nokotte_ireba_tomaru(self):
        utsushi.tsunagu(mon)
        P.an_kaku("issen", 1, kettei="saiyou")
        self.assertIn("そのままにしました", utsushi.koushin("issen"))

    def test_ichinichi_ikkai(self):
        utsushi.tsunagu(mon)
        yonda = []
        moto, utsushi.koushin = utsushi.koushin, lambda i: yonda.append(i) or "ok"
        try:
            for h in (3, 5, 6):
                utsushi.mainichi(mon.dt.datetime(2026, 12, 28, h, tzinfo=mon.JST))
        finally:
            utsushi.koushin = moto
        self.assertEqual(yonda, ["issen", "hivot"])

    def test_jissai_ni_utsusu(self):
        """本物の git で：入れる物だけ・置きかえ・消えた物は消える・数が違えば止まる"""
        utsushi.tsunagu(mon)
        t = N / "git"
        t.mkdir()

        def git(*a, cwd=None):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a], cwd=cwd, check=True, capture_output=True)
        git("init", "-q", "-b", "main", str(t / "moto"))
        for f, b in {"src/a.js": "url='http://uchi/'\n", "src/日本語.txt": "x\n", "server/himitsu.py": "x\n", "index.html": "<p>\r\n"}.items():
            (t / "moto" / f).parent.mkdir(exist_ok=True)
            (t / "moto" / f).write_bytes(b.encode())
        git("-c", "core.autocrlf=false", "add", "src", "server", "index.html", cwd=t / "moto")
        git("commit", "-qm", "1", cwd=t / "moto")
        git("clone", "-q", "--bare", str(t / "moto"), str(t / "moto.git"))
        git("init", "-q", "--bare", "-b", "main", str(t / "saki.git"))
        git("clone", "-q", str(t / "saki.git"), str(P.d() / "utsushi" / "issen"))
        w = P.d() / "utsushi" / "issen"
        (w / "furui.txt").write_text("x")
        git("add", "furui.txt", cwd=w)
        git("commit", "-qm", "0", cwd=w)
        git("push", "-q", "origin", "HEAD:main", cwd=w)
        h = P._y("hyou.json", {})
        m = h["project"][1]["moto"] = {"repo": "moto", "eda": "main", "ireru": ["src", "index.html"], "kae": [{"file": "src/a.js", "kara": "http://uchi/", "made": "https://soto/", "kazu": 1}]}
        P._k("hyou.json", h)
        moto, mon.mirror = mon.mirror, lambda s: t / "moto.git"
        try:
            self.assertIn("合わせました", utsushi.koushin("issen"))
            aru = subprocess.run(["git", "-c", "core.quotepath=false", "--git-dir", str(t / "saki.git"), "ls-tree", "-r", "--name-only", "main"], capture_output=True).stdout.decode().split("\n")
            self.assertEqual({x for x in aru if x}, {".gitattributes", "index.html", "src/a.js", "src/日本語.txt", "はじめに読む.md"})
            self.assertEqual(subprocess.run(["git", "--git-dir", str(t / "saki.git"), "show", "main:index.html"], capture_output=True).stdout, b"<p>\r\n")
            self.assertIn(b"https://soto/", (w / "src/a.js").read_bytes())
            self.assertIn("0 枚変わった", utsushi.koushin("issen"))
            m["kae"][0]["kazu"] = 2
            P._k("hyou.json", h)
            with self.assertRaisesRegex(RuntimeError, "数が違います"):
                utsushi.koushin("issen")
        finally:
            mon.mirror = moto


class Michi(Moto):
    """外から見える道（本物の受け口を起こして叩く）"""
    def test_michi(self):
        asyncio.run(self.michi())

    async def michi(self):
        from aiohttp import web, ClientSession, CookieJar
        self.g.tsukuru("kai-issen", 1, A)
        self.g.an[A] = {"ato.png": ("s2", gazou("blue"))}
        await asyncio.to_thread(mon.atsumeru)
        r, port = await okosu(0)
        u = f"http://127.0.0.1:{port}"
        try:
            async with ClientSession(cookie_jar=CookieJar(unsafe=True)) as s:
                async with s.get(u + "/kai/project/") as x:
                    self.assertEqual(x.status, 200)
                    self.assertIn("default-src 'none'", x.headers["Content-Security-Policy"])
                    self.assertNotIn("一閃", await x.text())
                for m in ("api/ichiran", "api/setsumei/issen", "e/issen.jpg", "an/issen/1/ato.jpg"):
                    async with s.get(u + "/kai/project/" + m) as x:
                        self.assertIn(x.status, (401, 404), m)
                async with s.post(u + "/kai/project/api/leader", json={"p": "issen", "id": "iwata"}, headers={"X-KAI": "1"}) as x:
                    self.assertEqual(x.status, 401)
                async with s.post(u + "/kai/api/login", json={"id": "iwata", "pw": PW}, headers={"X-KAI": "1"}) as x:
                    self.assertEqual(x.status, 200)
                    k = x.cookies["kai_s"].value
                H = {"Cookie": "kai_s=" + k, "X-KAI": "1"}
                async with s.get(u + "/kai/project/api/ichiran", headers=H) as x:
                    self.assertTrue((await x.json())["ok"])
                async with s.get(u + "/kai/project/an/issen/1/ato.jpg", headers=H) as x:
                    self.assertEqual((x.status, x.headers["Content-Type"]), (200, "image/jpeg"))
                for h, b, st in (({"Cookie": H["Cookie"]}, {"p": "issen", "id": "iwata"}, 403), (H, {"p": "issen", "id": "iwata"}, 403), (H, [], 400)):
                    async with s.post(u + "/kai/project/api/leader", json=b, headers=h) as x:
                        self.assertEqual(x.status, st)
                async with s.post(u + "/kai/project/api/yaru_kettei", json={"id": "0" * 24, "kettei": "ok"}, headers=H) as x:
                    self.assertEqual(x.status, 403)
                async with s.post(u + "/kai/project/api/hitokoto", json={"p": "issen", "n": "1", "bun": "x" * 20000}, headers=H) as x:
                    self.assertEqual(x.status, 400)
                async with s.post(u + "/kai/project/api/nanika", json={}, headers=H) as x:
                    self.assertEqual(x.status, 404)
                async with s.get(u + "/kai/project/e/..%2f..%2fkai_id.jpg", headers=H) as x:
                    self.assertEqual(x.status, 404)
                # 試しの住所：ファイルだけ。社員ページの道は開かない
                f = "0" * 32
                t = P.d() / "tameshi" / f
                (t / ".git").mkdir(parents=True)
                for n, b in {"index.html": "<p>試し", "a.js": "1", ".git/config": "x", "_yoi": "x"}.items():
                    (t / n).write_text(b, encoding="utf-8")
                T = {"Host": "tameshi.localhost:8899"}
                for m, st in ((f"/{f}/", 200), (f"/{f}/index.html", 200), (f"/{f}/a.js", 200), (f"/{f}/.git/config", 404), (f"/{f}/_yoi", 404), (f"/{f}/%2e%2e/%2e%2e/hyou.json", 404), (f"/{f}/..%5c..%5chyou.json", 404),
                              ("/kai/project/", 404), ("/kai/shain/", 404), ("/kai/project/api/ichiran", 404), ("/", 404), ("/" + "1" * 32 + "/index.html", 404)):
                    async with s.get(u + m, headers=dict(T, Cookie=H["Cookie"])) as x:
                        self.assertEqual(x.status, st, m)
                        if st == 200:
                            self.assertIn("connect-src 'self'", x.headers["Content-Security-Policy"])
                async with s.get(u + f"/{f}/a.js", headers=T) as x:
                    self.assertTrue(x.headers["Content-Type"].startswith("text/javascript"))
                async with s.get(u + f"/{f}/index.html") as x:
                    self.assertNotEqual((x.status, (await x.text())[:5]), (200, "<p>試し"), "社員ページの住所で、人の作った画面を出した")
                async with s.post(u + f"/{f}/index.html", headers=T) as x:
                    self.assertEqual(x.status, 404)
        finally:
            await r.cleanup()


async def okosu(port):
    from aiohttp import web
    app = web.Application(middlewares=[mon.https_he])
    P.tsukeru(app, mon)
    kai.tsukeru(app)
    if GAMEN:
        async def tojiru(req):
            asyncio.get_running_loop().call_later(0.2, lambda: os._exit(0))
            return web.Response(text="ok")

        async def susumu(req):
            """画面の試し：主任が確かめ終わった・本物に入れた、を起こす"""
            k, n = req.match_info["k"], int(req.match_info["n"])
            await asyncio.to_thread(GAMEN_G.susumu, k, n)
            return web.Response(text="ok")
        app.router.add_get("/tojiru", tojiru)
        app.router.add_get("/susumu/{k}/{n}", susumu)
    r = web.AppRunner(app)
    await r.setup()
    t = web.TCPSite(r, "127.0.0.1", port)
    await t.start()
    return r, r.addresses[0][1]


class GAMEN_G:
    @staticmethod
    def susumu(k, n):
        if k == "ken":
            sha = next(x["headRefOid"] for x in mon.gh.pr["kai-issen"] if x["number"] == n)
            mon.wj(mon.KENPIN, dict(mon.rj(mon.KENPIN, {}), **{f"kai-issen#{n}": {"sha": sha, "hi": mon.ima()}}))
            P.kenpin_go("kai-issen", n, "動きました。小さいスマホでも、はみ出しません。", "x", "toriyanen")
        elif k == "ireta":
            P.ireta(P.pj("issen"), n)
        elif k == "renshuu":
            mon.gh.tsukuru("kai-renshuu", n, A, dai="名簿に名前を足す", fs=(("名簿.md", 1, 0),))
            mon.gh.diff["kai-renshuu", n] = "+++ b/名簿.md\n+- 岩田：よろしくお願いします"
        mon.atsumeru()


def gamen(port):
    okuba()
    g = mon.gh = GitHub()
    mon.atsumeru()
    import shutil
    hon = Path(r"C:\cl\kai_shain_private\project\e")
    if hon.is_dir():
        shutil.copytree(hon, P.d() / "e", dirs_exist_ok=True)
    t = N / "tame"

    def git(*a, cwd=None):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout
    git("init", "-q", "-b", "main", str(t))
    (t / "index.html").write_text("<!doctype html><meta charset=utf-8><title>試し</title><p id=x>いまの版</p><script>fetch('https://example.invalid/').catch(()=>{document.title='止まった'})</script>", encoding="utf-8")
    git("add", "index.html", cwd=t)
    git("commit", "-qm", "1", cwd=t)
    mon.mirror = lambda s: t / ".git"
    sha = git("rev-parse", "HEAD", cwd=t).strip()
    g.tsukuru("kai-issen", 1, sha, dai="結果の秒数を、大きくしました")
    g.an[sha] = {"mae.png": ("s1", gazou("#223")), "ato.png": ("s2", gazou("#a33"))}
    mon.atsumeru()

    async def f():
        await okosu(port)
        print("出した", port, flush=True)
        await asyncio.Event().wait()
    asyncio.run(f())


if __name__ == "__main__":
    if GAMEN:
        gamen(int(GAMEN[1]))
    else:
        sys.argv[1:] = ARG
        unittest.main(verbosity=1)
