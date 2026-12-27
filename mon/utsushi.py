"""参加用の写しを作る・新しくする道具（プロジェクトページのアドオン）。本物の本流から、渡してよい物だけを、別の非公開の倉庫へ写す。

使い方:
  python -I -X utf8 C:/cl/kai_shain_honban/mon/utsushi.py miru    <ソフト>     写す物と、引っかかった所を出すだけ（何も送らない）
  python -I -X utf8 C:/cl/kai_shain_honban/mon/utsushi.py koushin <ソフト>     写しを作る・本物の今に合わせる（倉庫が無ければ非公開で作る）
門番の集める係も、1日1回（朝4時の後）koushin と同じ事をする。

写す物の決まり＝内緒の場所/project/hyou.json の moto：
  {"repo": 本物の倉庫, "eda": 本流, "ireru": [写してよい道…], "nozoku": [その中で写さない道…], "kae": [{"file","kara","made","kazu"}…], "yoshi": ["道:種類"…]}
  - ireru に無い物は写さない（本物に新しいフォルダが増えても、黙って出ていかない）
  - kae＝置きかえ。数が合わなければ止まる（本物の形が変わった合図）
  - hyou.json の yoshi_ji＝どこに出てもよい字（会社の公開の連絡先など。見る前に消す）
  - 写す物の字を全部見て、鍵・社内の道・特許の話などが1つでもあれば止まる。読んで問題ない物だけ yoshi に「道:種類」で書く
守り：採用した案が、まだ本物に入っていない（kenpin.py ireta が済んでいない）間は、写しを新しくしない＝採用した物を消さない（控えだけでなく、送る直前に GitHub にも聞く）。
      人が本流へ直に入れた物を、主任がまだ読んでいない間も新しくしない。履歴は書き換えない（force しない）。
"""
from __future__ import annotations

import fnmatch
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

M = None  # 門番（mon）
P = None  # project
SHIRABE = {
    "kagi": r"AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|\bsk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,}|xox[abprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY|Bearer [A-Za-z0-9._-]{16,}|script\.google\.com/macros",
    "michi": r"[A-Za-z]:[\\/]+(?:Users|cl|AI)[\\/]|/Users/[a-z]+/|/home/[a-z]+/",
    "uchi": r"[a-z0-9-]+\.ts\.net|\b(?:10|192\.168|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7]))\.\d{1,3}\.\d{1,3}(?:\.\d{1,3})?\b",
    "mail": r"[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com)[A-Za-z0-9-]+\.[A-Za-z]{2,}(?:\.[A-Za-z]{2,})?",
    "denwa": r"(?<![\d.-])0\d{1,3}-\d{2,4}-\d{4}(?!\d)",
    "hanashi": r"特許|出願|社長|頼み帳|指示書|原典",
}


def git(*a, cwd=None, inp=None, timeout=600) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.quotepath=false", *a], cwd=cwd, input=inp, capture_output=True, creationflags=M.NO_WINDOW, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"git {a[0]}: " + r.stderr.decode("utf-8", "replace").strip()[-200:])
    return r


def toru(p: dict) -> tuple[str, dict[str, bytes]]:
    """本物の本流から、写してよい物だけを取り出す（自分用の鏡から。ほかの部屋の作業場には触らない）。"""
    m = p["moto"]
    k = str(M.mirror({"repo": m["repo"]}))
    sha = git("--git-dir", k, "rev-parse", "--verify", f"refs/heads/{m['eda']}^{{commit}}").stdout.decode().strip()
    z = git("--git-dir", k, "archive", "--format=zip", sha, "--", *m["ireru"], *[":(exclude)" + x.rstrip("/") for x in m.get("nozoku", [])]).stdout
    with zipfile.ZipFile(io.BytesIO(z)) as f:
        naka = {i.filename: f.read(i) for i in f.infolist() if not i.is_dir()}
    for x in m.get("kae", []):
        b = naka.get(x["file"])
        kazu = b.count(x["kara"].encode()) if b is not None else 0
        if kazu != x["kazu"]:
            raise RuntimeError(f"置きかえる所の数が違います：{x['file']}（{x['kazu']} のはずが {kazu}）。本物の形が変わったので、hyou.json の kae を見直してください")
        naka[x["file"]] = b.replace(x["kara"].encode(), x["made"].encode())
    return sha, naka


def kotoba() -> list[str]:
    try:
        return [l.strip() for l in (M.NAISHO / "scrub_words.txt").read_text(encoding="utf-8-sig").splitlines() if l.strip() and not l.startswith("#")]
    except OSError:
        return []


def shiraberu(p: dict, naka: dict[str, bytes]) -> list[str]:
    """出してはいけない物が残っていないか。戻り＝「道:行 種類」（中身は書かない）。"""
    yoshi = [y.rsplit(":", 1) for y in p["moto"].get("yoshi", [])]
    shu = {k: re.compile(v) for k, v in SHIRABE.items()}
    if kotoba():
        shu["namae"] = re.compile("|".join(map(re.escape, kotoba())))
    yoi_ji = P._y("hyou.json", {}).get("yoshi_ji", [])
    out = []
    for f, b in sorted(naka.items()):
        if b"\0" in b[:8000]:
            continue
        for n, l in enumerate(b.decode("utf-8", "replace").splitlines(), 1):
            for y in yoi_ji:
                l = l.replace(y, "")
            for k, r in shu.items():
                if r.search(l) and not any(fnmatch.fnmatch(f, y) and k == s for y, s in yoshi):
                    out.append(f"{f}:{n} {k}")
    return out


def soeru(p: dict) -> dict[str, bytes]:
    """写しにだけ足す物。"""
    return {".gitattributes": b"* -text\n",
            "はじめに読む.md": f"# {p['na']}（参加用の写し）\n\nここは、本物から写した練習場です。何を直しても、本物はこわれません。\n採用された案は、主任の AI が本物へ入れます。\n\n"
                         f"始め方は、プロジェクトページの「説明をコピーする」で、自分の AI に渡してください。\n{P.TOBI}#p={p['id']}\n".encode()}


def mada(pid: str) -> list[str]:
    """採用したのに、まだ本物に入っていない案。"""
    return [k for k, x in P._y("an.json", {}).items() if k.startswith(pid + "#") and x.get("kettei") == "saiyou" and not x.get("torikeshi") and not x.get("ireta")]


def tomeru(p: dict) -> str:
    """送る直前に GitHub へ直に聞く：採用が入ったばかり・控えが抜けた案があれば、わけを返す（控えだけを見ると、採用した中身を消してしまう事がある）。"""
    g = M.gh("pr", "list", "--repo", f"{M.OWNER}/{p['repo']}", "--state", "merged", "--limit", "100", "--json", "number,author,mergedBy")
    if g.returncode:
        raise RuntimeError("採用された案を GitHub に聞けませんでした：" + g.stderr.strip()[-160:])
    an = P._y("an.json", {})
    nokori = [f"{p['id']}#{x['number']}" for x in json.loads(g.stdout or "[]") if (x.get("author") or {}).get("login") != M.OWNER and (x.get("mergedBy") or {}).get("login") == M.OWNER
              and not {"ireta", "torikeshi", "issho"} & {k for k, v in (an.get(f"{p['id']}#{x['number']}") or {}).items() if v}]
    if nokori:
        return "採用した案がまだ本物に入っていないので、写しはそのままにしました（" + "、".join(nokori) + "）"
    if P.honryuu_mada(p["repo"]):
        raise RuntimeError("人が本流へ直に入れた物を、まだ読んでいません。読んだら kenpin.py main で控えてください")
    return ""


def koushin(pid: str) -> str:
    """写しを、本物の今に合わせる。戻り＝一言。だめなら RuntimeError。"""
    p = P.pj(pid)
    if not p or not p.get("moto"):
        raise RuntimeError("写しのあるソフトではありません：" + pid)
    if mada(pid):
        return "採用した案がまだ本物に入っていないので、写しはそのままにしました（" + "、".join(mada(pid)) + "）"
    sha, naka = toru(p)
    dame = shiraberu(p, naka)
    if dame:
        raise RuntimeError(f"出してはいけない物が残っているかもしれないので止めました（{len(dame)}か所）：" + " ／ ".join(dame[:12]))
    naka.update(soeru(p))
    R = f"{M.OWNER}/{p['repo']}"
    if M.gh("api", f"repos/{R}", "--jq", ".private").returncode:
        g = M.gh("api", "-X", "POST", "user/repos", "-f", f"name={p['repo']}", "-F", "private=true", "-F", "auto_init=true", "-F", "has_wiki=false", "-f", f"description={p['na']}の参加用の写し（非公開）")
        if g.returncode:
            raise RuntimeError("倉庫を作れませんでした：" + g.stderr.strip()[-160:])
    g = M.gh("api", f"repos/{R}", "--jq", ".private")
    if g.returncode or g.stdout.strip() != "true":
        raise RuntimeError("写しの倉庫が非公開になっていません。何も送っていません")
    P.shikake_kiru(R)
    w = P.d() / "utsushi" / pid
    if not (w / ".git").exists():
        w.parent.mkdir(parents=True, exist_ok=True)
        git("clone", "-q", f"https://github.com/{R}.git", str(w))
    git("fetch", "-q", "origin", cwd=w)
    ban = P.main_ban(p["repo"])  # origin/main は使わない（Main という枝を送られると、このPCでは取り違える）
    git("fetch", "-q", "origin", ban, cwd=w)
    naze = tomeru(p)  # 版を決めた後に聞く。この後に入った採用は、送る時に GitHub が断るので消えない
    if naze:
        return naze
    git("reset", "-q", "--hard", ban, cwd=w)
    aru = {x for x in git("ls-files", "-z", cwd=w).stdout.decode("utf-8").split("\0") if x}
    for f in aru - naka.keys():
        (w / f).unlink(missing_ok=True)
    for f, b in naka.items():
        s = (w / f).resolve()
        if not s.is_relative_to(w.resolve()) or ".git" in Path(f).parts:
            raise RuntimeError("おかしな名前のファイルです：" + f)
        s.parent.mkdir(parents=True, exist_ok=True)
        s.write_bytes(b)
    git("add", "--pathspec-from-file=-", "--pathspec-file-nul", cwd=w, inp="\0".join(":(literal)" + f for f in sorted(aru | naka.keys())).encode())
    kawari = [x for x in git("diff", "--cached", "--name-only", "-z", cwd=w).stdout.decode("utf-8").split("\0") if x]
    if kawari:
        git("-c", "user.name=KAI Lab", "-c", f"user.email={M.OWNER}@users.noreply.github.com", "commit", "-q", "-m", f"本物の今に合わせる（{sha[:7]}）", cwd=w)
        git("push", "-q", "origin", "HEAD:main", cwd=w)
    with P.JOU:
        u = P._y("utsushi.json", {})
        u[pid] = {"moto": sha, "hi": M.ima()}
        P._k("utsushi.json", u)
    return f"{p['na']}：本物の {sha[:7]} に合わせました（{len(kawari)} 枚変わった・全部で {len(naka)} 枚）"


def mainichi(ima) -> None:
    """集める係から：1日1回、朝4時の後に。止まった時は、その日に1回だけ知らせる。"""
    if ima.hour < 4:
        return
    kyou, u = f"{ima:%Y-%m-%d}", P._y("utsushi.json", {})
    for p in P.hyou():
        x = u.get(p["id"]) or {}
        if not p.get("moto") or p.get("j") != "ok" or x.get("mita") == kyou:
            continue
        try:
            naze = ""
            M.log("写し " + koushin(p["id"]))
            if mada(p["id"]):  # 採用したのに本物に入らないと、写しも古いまま止まる。1日1回、受け持ちの主任へ
                an = P._y("an.json", {})
                M.oshiraseru("\n".join(b for b in ((f"{w}：{p['na']}（{'、'.join(k.split('#')[1] + ' 番' for k in ks)}）。{doushite}" if ks else "") for w, doushite, ks in (
                    ("採用された案が、まだ本物に入っていません", f"本物に入れて、kenpin.py ireta {p['repo']} <番号> を押してください。", [k for k in mada(p["id"]) if not an[k].get("modoshi")]),
                    ("社長が取り消した案が、まだ写しから戻っていません", f"写しから戻して、kenpin.py torikeshi {p['repo']} <番号> を押してください。本物には入れないでください。", [k for k in mada(p["id"]) if an[k].get("modoshi")]))) if b)
                             + "\nそれまで参加用の写しは古いままです。", p.get("ate", ""))
                M.okosu(p.get("ate", ""), "採用か取り消しの後の仕事が、まだ済んでいない案があります。", "頼み帳を見て、済ませてください。")
        except Exception as e:
            naze = str(e)[:600]
            M.log(f"写しを新しく出来ませんでした {p['id']} {naze}")
            M.oshiraseru(f"参加用の写しを新しく出来ませんでした：{p['na']}（{p['repo']}）\n{naze}\n前の写しのまま、参加は続けられます。見る道具：mon/utsushi.py miru {p['id']}")
        with P.JOU:
            y = P._y("utsushi.json", {})
            y.setdefault(p["id"], {}).update(mita=kyou, naze=naze)
            P._k("utsushi.json", y)


def tsunagu(mon_) -> None:
    global M, P
    M, P = mon_, mon_.PJ


def main(a: list[str]) -> int:
    if len(a) != 2 or a[0] not in ("miru", "koushin"):
        print(__doc__)
        return 2
    p = P.pj(a[1])
    if not p or not p.get("moto"):
        print("写しのあるソフトではありません：" + a[1])
        return 1
    try:
        if a[0] == "koushin":
            print(koushin(a[1]))
            return 0
        sha, naka = toru(p)
        ue = {}
        for f, b in naka.items():
            k = f.split("/")[0] + ("/" if "/" in f else "")
            ue[k] = [ue.get(k, [0, 0])[0] + 1, ue.get(k, [0, 0])[1] + len(b)]
        print(f"{p['na']} 本物 {sha[:7]}：{len(naka)} 枚・{sum(map(len, naka.values())) / 1e6:.1f}MB")
        for k, (n, o) in sorted(ue.items(), key=lambda x: -x[1][1]):
            print(f"  {k}  {n} 枚  {o / 1e3:.0f}KB")
        dame = shiraberu(p, naka)
        print("\n".join(["引っかかった所："] + ["  " + x for x in dame]) if dame else "引っかかった所：無し")
        return 1 if dame else 0
    except RuntimeError as e:
        print("止めました：" + str(e))
        return 1


if __name__ == "__main__":
    import os
    args = sys.argv[1:]
    sys.argv[1:] = [os.environ["KAI_NAISHO"]] if os.environ.get("KAI_NAISHO") else []
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import mon
    mon.pj_tsunagu()
    tsunagu(mon)
    sys.exit(main(args))
