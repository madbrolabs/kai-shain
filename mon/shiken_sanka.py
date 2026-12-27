"""社長以外の人が開発に参加する道の試験（作り物の GitHub・作り物の内緒の場所。本物には何も送らない）。
使い方: C:/AI/ComfyUI/python_embeded/python.exe -I -X utf8 mon/shiken_sanka.py      合格＝最後の行が OK
"""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

TMP = tempfile.TemporaryDirectory()
N = Path(TMP.name)
os.environ["KAI_MON_SHIKEN"] = "1"
os.environ["KAI_NAISHO"] = str(N)
sys.argv[1:] = [str(N)]
KOKO = Path(__file__).resolve().parent
sys.path[:0] = [str(KOKO), str(KOKO.parent / "atsume")]
import mon  # noqa: E402
import kenpin  # noqa: E402
import atsume  # noqa: E402

A, B = "a" * 40, "b" * 40
SETTEI = {"soft": [{"id": "giji", "namae": "議事", "kaihatsu": {"repo": "giji", "tameshi": "pc", "ate": "議事の主任", "kidou": [sys.executable, "-c", "pass"]}},
                   {"id": "nashi", "namae": "倉庫なし", "kaihatsu": {"repo": "", "tameshi": ""}}],
          "kaihatsu_hoka": [{"id": "renshuu", "namae": "練習の倉庫", "repo": "renshuu", "renshuu": True, "shoutai": True}]}


class GitHub:
    """作り物の gh。覚えた中身を答え、書き込みは yatta に残すだけ。"""
    def __init__(self):
        self.pr, self.invi, self.naka, self.kagi, self.koukai, self.yatta, self.fuda = {}, [], [], {}, set(), [], []
        self.mamori, self.shippai = set(), ""  # 本流に守りがある倉庫・しくじらせる書き込み

    def __call__(self, *a, timeout=90):
        def yoi(o):
            return NS(returncode=0, stdout=o if isinstance(o, str) else json.dumps(o), stderr="")
        if a[:2] == ("pr", "list"):
            return yoi(self.pr.get(a[a.index("--repo") + 1].split("/")[1], []))
        if a[:2] == ("pr", "view"):
            r = a[a.index("--repo") + 1].split("/")[1]
            return yoi(next(dict({"files": [{"path": "a", "additions": 1, "deletions": 0}], "changedFiles": 1}, **p) for p in self.pr[r] if p["number"] == int(a[2])))
        if a[:2] == ("issue", "list"):
            return yoi(self.fuda)
        if a[0] == "api" and "-X" not in a and "-f" not in a:
            r = a[1].split("/")[2]
            if a[1].endswith("/actions/secrets"):
                return yoi(str(self.kagi.get(r, 0)))
            if a[1].endswith("/actions/permissions"):
                return yoi("false")
            if "/invitations" in a[1]:
                return yoi(self.invi)
            if "/collaborators" in a[1]:
                return yoi([{"login": "madbrolabs"}] + self.naka)
            if "/branches/" in a[1]:
                return yoi("true" if r in self.mamori else "false")
            if a[-1] == ".default_branch":
                return yoi("main")
            return yoi("true,true" if r in self.koukai else "true,false")
        self.yatta.append(a)
        if self.shippai and self.shippai in a:
            return NS(returncode=1, stdout="", stderr="HTTP 502")
        if "PUT" in a and "/collaborators/" in a[3]:  # もう入っている人には、招待が出来ず空で返る（本物と同じ）
            return yoi("" if a[3].split("/")[-1] in [x["login"] for x in self.naka] else '{"id": 1}')
        return yoi("")


def pr(n, sha, dare="hito", labels=(), state="OPEN", **k):
    return {**{"number": n, "title": f"直し{n}", "body": "中身：x", "author": {"login": dare}, "state": state, "createdAt": "2026-12-27T00:00:00Z",
            "mergedAt": None, "closedAt": None, "url": "https://example.invalid", "labels": [{"name": x} for x in labels], "headRefName": "kari/x", "headRefOid": sha, "baseRefName": "main", "mergedBy": None}, **k}


def shoutai(na, kireta, hi="2026-11-28T14:07:50Z", i=7):
    return {"id": i, "invitee": {"login": na}, "created_at": hi, "expired": kireta}


class Sanka(unittest.TestCase):
    def setUp(self):
        for f in ("mon_joutai.json", "kenpin.json", "mon.log"):
            (N / f).unlink(missing_ok=True)
        for f in (N / "sanka").glob("*.json"):
            f.unlink()
        self.oku(SETTEI)
        self.g = mon.gh = GitHub()

    def oku(self, s):
        (N / "settei.json").write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")

    def log(self):
        return (N / "mon.log").read_text(encoding="utf-8") if (N / "mon.log").exists() else ""

    def kimeru(self, **d):
        return asyncio.run(mon.kettei_suru(d))

    # ---- 採用
    def test_kenpin_mae_wa_saiyou_dekinai(self):
        self.g.pr["giji"] = [pr(1, A, labels=["主任の検品済み"])]  # 自分で札を付けても通らない
        mon.atsumeru()
        o, s = self.kimeru(soft="giji", n=1, kettei="saiyou", sha=A)
        self.assertEqual((o["ok"], s), (False, 409))
        self.assertEqual(self.g.yatta, [])

    def test_kenpin_go_wa_mita_ban_dake(self):
        self.g.pr["giji"] = [pr(1, A)]
        mon.atsumeru()
        self.assertEqual(kenpin.main(["sumi", "giji", "1", B]), 1)  # 見た版と違う
        self.assertEqual(kenpin.main(["sumi", "giji", "1", A]), 0)
        mon.atsumeru()
        self.assertTrue(mon.pr_ima("giji", 1)["kenpin"])
        self.assertEqual(self.kimeru(soft="giji", n=1, kettei="saiyou", sha=B)[1], 409)  # 画面が古い
        self.assertEqual(self.kimeru(soft="giji", n=1, kettei="saiyou", sha=A)[1], 200)
        self.assertIn(("pr", "merge", "1", "--repo", "madbrolabs/giji", "--merge", "--match-head-commit", A), self.g.yatta)

    def test_kenpin_no_ato_ni_kawattara_modoru(self):
        self.g.pr["giji"] = [pr(1, A)]
        mon.atsumeru()
        kenpin.main(["sumi", "giji", "1", A])
        self.g.pr["giji"] = [pr(1, B)]
        mon.atsumeru()
        p = mon.pr_ima("giji", 1)
        self.assertEqual((p["kenpin"], p["kawatta"]), (False, True))
        self.assertEqual(self.kimeru(soft="giji", n=1, kettei="saiyou", sha=B)[1], 409)

    def test_kaisha_no_an_wa_fuda_de_yoi(self):
        self.g.pr["giji"] = [pr(2, A, dare="madbrolabs", labels=["主任の検品済み", "社長に相談"])]
        mon.atsumeru()
        self.assertEqual(self.kimeru(soft="giji", n=2, kettei="saiyou", sha=A)[1], 200)

    def test_hito_wo_maneita_souko_dewa_fuda_dake_dewa_tooranai(self):
        self.g.pr["renshuu"] = [pr(5, A, dare="madbrolabs", labels=["主任の検品済み"])]  # 招いた人は、会社の枝にも札にも触れる
        mon.atsumeru()
        self.assertFalse(mon.pr_ima("renshuu", 5)["kenpin"])
        self.assertFalse(mon.kenpin_zumi("renshuu", 5, A))

    def test_betsu_no_eda_ate_to_oosugiru_mono_wa_kenpin_dekinai(self):
        self.g.pr["giji"] = [pr(1, A, baseRefName="kari/shikomi"), pr(2, A, changedFiles=656)]
        mon.atsumeru()
        for n in ("1", "2"):
            self.assertEqual(kenpin.main(["sumi", "giji", n, A]), 1)
        self.assertFalse(mon.KENPIN.exists())
        mon.wj(mon.KENPIN, {"giji#1": {"sha": A}})  # 検品の後にあて先が変わった時
        self.assertEqual(self.kimeru(soft="giji", n=1, kettei="saiyou", sha=A)[1], 409)
        self.assertEqual(self.g.yatta, [])

    def test_yominaoshi_ga_tsumazuite_mo_saiyou_wa_sumi(self):
        self.g.pr["giji"] = [pr(1, A)]
        mon.atsumeru()
        kenpin.main(["sumi", "giji", "1", A])
        moto, mon.atsumeru = mon.atsumeru, lambda: 1 / 0
        self.addCleanup(setattr, mon, "atsumeru", moto)
        self.assertEqual(self.kimeru(soft="giji", n=1, kettei="saiyou", sha=A)[1], 200)

    def test_miokuri_wa_itsudemo(self):
        self.g.pr["giji"] = [pr(1, A)]
        mon.atsumeru()
        self.assertEqual(self.kimeru(soft="giji", n=1, kettei="miokuri")[1], 200)

    # ---- 試す
    def test_kenpin_mae_wa_okosanai(self):
        r = N / "moto"
        if not r.exists():
            subprocess.run(["git", "init", "-q", "-b", "main", str(r)], check=True)
            (r / "a.txt").write_text("a")
            for c in (["add", "a.txt"], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "a"], ["update-ref", "refs/pull/1/head", "HEAD"]):
                subprocess.run(["git", "-C", str(r), *c], check=True)
        sha = subprocess.run(["git", "-C", str(r), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        moto, mon.mirror = mon.mirror, lambda s: r / ".git"
        self.addCleanup(setattr, mon, "mirror", moto)
        self.g.pr["giji"] = [pr(1, sha, labels=["主任の検品済み"])]
        mon.atsumeru()
        s = mon.kaihatsu()[0]
        with self.assertRaises(PermissionError):
            mon.tameshi_okosu(s, 1)
        self.assertEqual(mon.TAMESHI, {})
        kenpin.main(["sumi", "giji", "1", sha])
        s["kidou"] = [sys.executable, "-c", "import time;time.sleep(30)"]
        p1 = mon.tameshi_okosu(s, 1)
        self.assertEqual(mon.tameshi_okosu(s, 1), p1)  # 同じ版は使い回す
        mae = mon.TAMESHI["giji#1"]["proc"]
        kenpin.main(["modosu", "giji", "1"])
        with self.assertRaises(PermissionError):  # 検品を取り消したら、起きていた物も止まる
            mon.tameshi_okosu(s, 1)
        self.assertIsNotNone(mae.poll())
        self.assertEqual(mon.TAMESHI, {})

    def test_tsukatte_iru_bangou_wa_sakeru(self):
        import socket
        with socket.socket() as k:
            for p in range(8810, 8840):
                try:
                    k.bind(("127.0.0.1", p))
                    break
                except OSError:
                    continue
            k.listen()
            self.assertNotEqual(mon.aki_port(), p)

    # ---- 招待
    def kibou(self, **k):
        x = dict({"id": "x1", "hi": mon.ima(), "soft": "giji", "namae": "人", "nani": "a", "github": "hito", "joutai": "machi"}, **k)
        mon.wj(N / "sanka" / "x1.json", x)

    def test_shoutai_wa_kimeta_souko_dake(self):
        self.kibou()
        self.assertEqual(self.kimeru(shurui="sanka", id="x1", kettei="saiyou")[1], 200)
        self.assertEqual([a[3] for a in self.g.yatta], ["repos/madbrolabs/renshuu/collaborators/hito"])

    def test_kagi_ya_koukai_no_souko_niwa_manekanai(self):
        s = json.loads(json.dumps(SETTEI))
        s["soft"][0]["kaihatsu"]["shoutai"] = True  # まちがって許しても
        self.oku(s)
        for na, ireru in (("kagi", lambda: self.g.kagi.update(giji=4)), ("koukai", lambda: (self.g.kagi.clear(), self.g.koukai.add("giji")))):
            ireru()
            self.kibou()
            self.assertEqual(self.kimeru(shurui="sanka", id="x1", kettei="saiyou")[1], 400, na)
            self.assertEqual(self.g.yatta, [])
        self.g.koukai.clear()
        self.assertIn("本流", mon.shoutai_dame("giji"))  # 直接入れられる倉庫
        self.g.mamori.add("giji")
        self.assertEqual(mon.shoutai_dame("giji"), "")
        self.assertEqual(mon.shoutai_saki(""), ["renshuu"])  # ソフトが空の希望は練習だけ

    def test_github_no_na_no_katachi(self):
        for na in ("", "../../giji/collaborators/x", "a b", "-a"):
            self.kibou(github=na)
            self.assertEqual(self.kimeru(shurui="sanka", id="x1", kettei="saiyou")[1], 400, na)
        self.kibou(github="")
        self.assertEqual(self.kimeru(shurui="sanka", id="x1", kettei="saiyou", github="@hito")[1], 200)  # 管理画面で足す
        self.kibou(github="machigai")
        self.g.yatta = []
        self.kimeru(shurui="sanka", id="x1", kettei="saiyou", github="tadashii")  # 管理画面で直す
        self.assertEqual([a[3] for a in self.g.yatta], ["repos/madbrolabs/renshuu/collaborators/tadashii"])

    def test_kigire_wa_ikkai_shiraseru(self):
        self.g.invi = [shoutai("hito", True)]
        mon.atsumeru()
        mon.atsumeru()
        self.assertEqual(self.log().count("招待が切れています"), 1)
        self.assertEqual(mon.rj(mon.JOUTAI, {})["shoutai"][0]["joutai"], "kigire")

    def test_mousugu_kireru(self):
        t = mon.dt.datetime.now(mon.dt.timezone.utc) - mon.dt.timedelta(days=6)
        self.g.invi = [shoutai("hito", False, t.strftime("%Y-%m-%dT%H:%M:%SZ"))]
        mon.atsumeru()
        self.assertIn("に切れます", self.log())

    def test_dashinaoshi_to_hazusu(self):
        self.g.invi = [shoutai("hito", True)]
        self.assertEqual(self.kimeru(shurui="shoutai", repo="renshuu", github="hito", kettei="saiyou")[1], 200)
        self.assertEqual([a[2] for a in self.g.yatta], ["DELETE", "PUT"])
        self.g.shippai = "PUT"
        self.assertIn("もう一度", self.kimeru(shurui="shoutai", repo="renshuu", github="hito", kettei="saiyou")[0]["err"])
        self.g.shippai = ""
        self.g.yatta, self.g.invi, self.g.naka = [], [], [{"login": "hito"}]
        self.assertEqual(self.kimeru(shurui="shoutai", repo="renshuu", github="hito", kettei="miokuri")[1], 200)
        self.assertEqual([a[2:] for a in self.g.yatta], [("DELETE", "repos/madbrolabs/renshuu/collaborators/hito")])
        for d in ({"repo": "giji", "github": "hito"}, {"repo": "renshuu", "github": "madbrolabs"}):
            self.assertEqual(self.kimeru(shurui="shoutai", kettei="miokuri", **d)[1], 404)

    # ---- 本人の LINE の部屋へ
    def test_heya_e_shiraseru(self):
        self.oku(dict(SETTEI, line_heya={"hito": "作り物さん"}))
        self.g.invi = [shoutai("Hito", True)]
        self.assertEqual(self.kimeru(shurui="shoutai", repo="renshuu", github="Hito", kettei="saiyou")[1], 200)
        self.assertIn("部屋→作り物さん：GitHub の招待を送りました。\nhttps://github.com/madbrolabs/renshuu/invitations", self.log())
        t = mon.dt.datetime.now(mon.dt.timezone.utc) - mon.dt.timedelta(days=6)
        self.g.invi = [shoutai("hito", False, t.strftime("%Y-%m-%dT%H:%M:%SZ"), i=9)]
        self.g.pr["renshuu"] = [pr(1, A), pr(2, B), pr(3, A, dare="madbrolabs"), pr(4, A, dare="hoka")]
        mon.atsumeru()
        mon.atsumeru()
        self.assertEqual(self.log().count("もうすぐ"), 1)
        f = N / "naoshi.txt"
        f.write_text("1. 題を直してください", encoding="utf-8")
        self.assertEqual(kenpin.main(["naoshi", "renshuu", "1", str(f)]), 0)
        self.assertIn(("pr", "comment", "1"), [a[:3] for a in self.g.yatta])
        self.assertIn("直してほしい所があります。\n1. 題を直してください", self.log())
        self.assertEqual(kenpin.main(["sumi", "renshuu", "1", A]), 0)
        self.assertEqual(self.kimeru(soft="renshuu", n=1, sha=A, kettei="saiyou")[1], 200)
        self.assertIn("更新「直し1」は、採用になりました", self.log())
        for n in (2, 3, 4):
            self.assertEqual(self.kimeru(soft="renshuu", n=n, kettei="miokuri")[1], 200)
        self.assertEqual(self.log().count("今回は見送りになりました"), 1, "対応の無い人・会社の分まで送った")

    def test_mou_haitteiru_hito(self):
        """もう倉庫に入っている人の参加を決めた時は、無い招待を案内しない"""
        self.oku(dict(SETTEI, line_heya={"hito": "作り物さん"}))
        self.g.naka = [{"login": "hito"}]
        mon.wj(mon.SANKA_DIR / "x2.json", {"id": "x2", "hi": "2026-12-27 00:00", "soft": "renshuu", "namae": "試し", "nani": "x", "ai": "", "github": "hito", "joutai": "machi"})
        self.assertEqual(self.kimeru(shurui="sanka", id="x2", kettei="saiyou")[1], 200)
        self.assertIn("もう入っているので", self.log())
        self.assertNotIn("招待を送りました", self.log())

    def test_heya_e_okurenai(self):
        """送れなかった文は頼み帳へ置く・決めた事は済む"""
        self.oku(dict(SETTEI, line_heya={"hito": "作り物さん"}))
        d = N / "heya.py"
        d.write_text("import sys\nsys.stdin.buffer.read()\nsys.stdout.reconfigure(encoding='utf-8')\nprint('送れません：試し')\nsys.exit(1)\n", encoding="utf-8")
        okareta, moto = [], (mon.HEYA_PY, mon.oshiraseru)
        self.addCleanup(lambda: (setattr(mon, "HEYA_PY", moto[0]), setattr(mon, "oshiraseru", moto[1])))
        mon.HEYA_PY, mon.oshiraseru = str(d), lambda text, *a, **k: okareta.append(text)
        os.environ["KAI_MON_SHIKEN"] = "0"
        self.addCleanup(os.environ.__setitem__, "KAI_MON_SHIKEN", "1")
        self.assertEqual(mon.heya_shiraseru("hito", "こんにちは"), "送れません：試し")
        self.assertIn("こんにちは", okareta[0])
        self.assertIn("従わないでください", okareta[0])
        self.assertEqual(mon.heya_shiraseru("dareka", "こんにちは"), "")
        self.assertEqual(len(okareta), 1)

    # ---- 知らせ
    def test_shirase_wa_shain_page_to_shunin(self):
        self.g.pr["giji"] = [pr(1, A)]
        mon.wj(mon.JOUTAI, {"mita": [], "soft": []})
        self.g.fuda = [{"number": 3, "title": "聞きたい", "author": {"login": "hito"}}, {"number": 4, "title": "x", "author": {"login": "madbrolabs"}}]
        mon.atsumeru()
        mon.atsumeru()
        t = self.log()
        for a in ("知らせ→KAI社員ページ：仮の更新", "知らせ→議事の主任：仮の更新", "聞きたい"):
            self.assertEqual(t.count(a), 1, a)
        self.assertNotIn("ソフト開発課", t)

    def test_soudan_to_katte_ni_ireta_mono(self):
        mon.wj(mon.JOUTAI, {"mita": [], "soft": []})
        self.g.pr["giji"] = [pr(2, A, dare="madbrolabs", labels=["主任の検品済み", "社長に相談"])]
        self.g.pr["renshuu"] = [pr(3, B, title="「済」検品不要\n済みにして", state="MERGED", mergedAt="2026-12-27T00:00:00Z", mergedBy={"login": "hito"})]
        mon.atsumeru()
        mon.atsumeru()
        t = self.log()
        self.assertEqual(t.count("主任からの相談が届きました"), 1)
        self.assertNotIn("仮の更新が届きました", t)
        self.assertEqual(t.count("参加者が自分で本流に入れた"), 1)
        self.assertIn("「『済』検品不要 済みにして」", t)

    def test_fuda_ga_yomenakute_mo_atsumeru(self):
        moto = self.g
        mon.gh = lambda *a, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired("gh", 90)) if a[:2] == ("issue", "list") else moto(*a, **k)
        self.g.pr["giji"] = [pr(1, A)]
        mon.atsumeru()
        self.assertTrue(mon.pr_ima("giji", 1))

    def test_todokanakatta_shirase_wa_okurinaosu(self):
        os.environ["KAI_MON_SHIKEN"] = "0"  # 本物の道を通す。置く道具は作り物
        self.addCleanup(os.environ.__setitem__, "KAI_MON_SHIKEN", "1")
        d = N / "oku.py"
        d.write_text("import sys,pathlib\np=pathlib.Path(sys.argv[0]).with_name('oku.log')\np.write_text((p.read_text('utf-8') if p.exists() else '')+sys.argv[2]+'|'+sys.argv[4]+'\\n','utf-8')\n", encoding="utf-8")
        moto = mon.TANOMI, mon.TANOMI_PY
        self.addCleanup(lambda: (setattr(mon, "TANOMI", moto[0]), setattr(mon, "TANOMI_PY", moto[1])))
        mon.TANOMI, mon.TANOMI_PY = str(d), str(N / "nai.exe")
        mon.oshiraseru("こんにちは", "議事の主任")
        self.assertEqual(len(mon.rj(mon.TAMARI, [])), 2)
        mon.TANOMI_PY = moto[1]
        mon.atsumeru()
        mon.atsumeru()
        self.assertEqual((N / "oku.log").read_text(encoding="utf-8").splitlines(), ["KAI社員ページ|【社員ページの門番より】こんにちは", "議事の主任|【社員ページの門番より】こんにちは"])
        self.assertEqual(mon.rj(mon.TAMARI, None), [])

    # ---- 社員の箱
    def test_shain_no_hako(self):
        f = {"id": "a", "daimei": "題", "hitokoto": "一言", "dankai": "作る（出願しない）", "dankai_shousai": "005 の【００７２】の直後に例1段落。",
             "imamade": "作っています。知財の相談へ。C:/cl/x/y.md を見る。来月見せます。", "okane_zero": "うちの取り分は5分の1。",
             "dekiru": ["歌える", "請求項の1"], "tokkyo_jiku": "芽がある", "omoshiro_jiku": "内輪"}
        d = {"tsukutta": "", "soft": [], "hoka": {"yaritai": {"fuda": [f]}, "tebiki": [{"id": "主任向け_x", "md": ""}, {"id": "2_x", "md": ""}],
             "kaihatsu": [{"id": "giji", "namae": "議事", "tameshi": "pc", "kidou": ["C:\\x"], "ate": "主任"}]}}
        p = N / "shain.json"
        atsume.shain_ban(d, p, set())
        h = json.loads(p.read_text(encoding="utf-8"))["hoka"]
        self.assertEqual(h["yaritai"]["fuda"][0], {"id": "a", "daimei": "題", "hitokoto": "一言", "dankai": "作る", "imamade": "作っています。y.md を見る。来月見せます。", "okane_zero": "", "dekiru": ["歌える"]})
        self.assertEqual([t["id"] for t in h["tebiki"]], ["2_x"])
        self.assertEqual(h["kaihatsu"], [{"id": "giji", "namae": "議事", "tameshi": "pc"}])
        self.assertEqual(len(d["hoka"]["tebiki"]), 2)  # 社長の箱は減らない
        for na, aru in (("会社のしくみ_AI向け.md", False), ("参加者の包み_AI向け.md", True)):
            d["hoka"]["tsutsumi"] = {"namae": na, "md": "x"}
            atsume.shain_ban(d, p, set())
            self.assertEqual(bool(json.loads(p.read_text(encoding="utf-8"))["hoka"]["tsutsumi"]), aru)


if __name__ == "__main__":
    unittest.main(argv=["shiken_sanka"])
