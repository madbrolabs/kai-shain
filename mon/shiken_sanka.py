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

    def __call__(self, *a, timeout=90):
        def yoi(o):
            return NS(returncode=0, stdout=o if isinstance(o, str) else json.dumps(o), stderr="")
        if a[:2] == ("pr", "list"):
            return yoi(self.pr.get(a[a.index("--repo") + 1].split("/")[1], []))
        if a[:2] == ("pr", "view"):
            r = a[a.index("--repo") + 1].split("/")[1]
            return yoi(next(dict(p, files=[]) for p in self.pr[r] if p["number"] == int(a[2])))
        if a[:2] == ("issue", "list"):
            return yoi(self.fuda)
        if a[0] == "api" and "-X" not in a and "-f" not in a:
            r = a[1].split("/")[2]
            if a[1].endswith("/actions/secrets"):
                return yoi(str(self.kagi.get(r, 0)))
            if "/invitations" in a[1]:
                return yoi(self.invi)
            if "/collaborators" in a[1]:
                return yoi([{"login": "madbrolabs"}] + self.naka)
            return yoi("true,true" if r in self.koukai else "true,false")
        self.yatta.append(a)
        return yoi("")


def pr(n, sha, dare="hito", labels=(), state="OPEN"):
    return {"number": n, "title": f"直し{n}", "body": "中身：x", "author": {"login": dare}, "state": state, "createdAt": "2026-12-27T00:00:00Z",
            "mergedAt": None, "closedAt": None, "url": "https://example.invalid", "labels": [{"name": x} for x in labels], "headRefName": "kari/x", "headRefOid": sha}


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
        self.assertGreater(mon.tameshi_okosu(s, 1), 0)
        mon.TAMESHI.pop("giji#1")["proc"].wait(20)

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

    def test_github_no_na_no_katachi(self):
        for na in ("", "../../giji/collaborators/x", "a b", "-a"):
            self.kibou(github=na)
            self.assertEqual(self.kimeru(shurui="sanka", id="x1", kettei="saiyou")[1], 400, na)
        self.kibou(github="")
        self.assertEqual(self.kimeru(shurui="sanka", id="x1", kettei="saiyou", github="@hito")[1], 200)  # 管理画面で足す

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
        self.g.yatta, self.g.invi, self.g.naka = [], [], [{"login": "hito"}]
        self.assertEqual(self.kimeru(shurui="shoutai", repo="renshuu", github="hito", kettei="miokuri")[1], 200)
        self.assertEqual([a[2:] for a in self.g.yatta], [("DELETE", "repos/madbrolabs/renshuu/collaborators/hito")])
        for d in ({"repo": "giji", "github": "hito"}, {"repo": "renshuu", "github": "madbrolabs"}):
            self.assertEqual(self.kimeru(shurui="shoutai", kettei="miokuri", **d)[1], 404)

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

    # ---- 社員の箱
    def test_shain_no_hako(self):
        f = {"id": "a", "daimei": "題", "hitokoto": "一言", "dankai": "作る（出願しない）", "dankai_shousai": "作っています。特許は後で。来月見せます。",
             "dekiru": ["歌える", "請求項の1"], "tokkyo_jiku": "芽がある", "omoshiro_jiku": "内輪"}
        d = {"tsukutta": "", "soft": [], "hoka": {"yaritai": {"fuda": [f]}, "tebiki": [{"id": "主任向け_x", "md": ""}, {"id": "2_x", "md": ""}],
             "kaihatsu": [{"id": "giji", "namae": "議事", "tameshi": "pc", "kidou": ["C:\\x"], "ate": "主任"}]}}
        p = N / "shain.json"
        atsume.shain_ban(d, p, set())
        h = json.loads(p.read_text(encoding="utf-8"))["hoka"]
        self.assertEqual(h["yaritai"]["fuda"][0], {"id": "a", "daimei": "題", "hitokoto": "一言", "dankai": "作る", "dankai_shousai": "作っています。来月見せます。", "dekiru": ["歌える"]})
        self.assertEqual([t["id"] for t in h["tebiki"]], ["2_x"])
        self.assertEqual(h["kaihatsu"], [{"id": "giji", "namae": "議事", "tameshi": "pc"}])
        self.assertEqual(len(d["hoka"]["tebiki"]), 2)  # 社長の箱は減らない


if __name__ == "__main__":
    unittest.main(argv=["shiken_sanka"])
