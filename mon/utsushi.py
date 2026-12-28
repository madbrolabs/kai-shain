"""参加用の写しを作る・新しくする道具（プロジェクトページのアドオン）。本物の本流から、渡してよい物だけを、別の非公開の倉庫へ写す。

使い方:
  python -I -X utf8 C:/cl/kai_shain_honban/mon/utsushi.py miru    <ソフト>     写す物と、引っかかった所を出すだけ（何も送らない）
  python -I -X utf8 C:/cl/kai_shain_honban/mon/utsushi.py koushin <ソフト>     写しを作る・本物の今に合わせる（倉庫が無ければ非公開で作る）
門番の集める係も、同じ事をする（2026-12-28 社長「4つとも作って」）：
  公開先の版が変わったら、すぐ（3分ごとに見る）。写すのは、世に出した版と同じ版だけ＝hyou.json の koukai（まだ出していない物を渡さない）
  - {"repo","eda"}                 … その枝の今。本物と同じ倉庫なら、それをそのまま写す
  - {"repo","eda","onaji","chigau"} … 別の倉庫へ組み立てて出しているソフト。onaji の1つ目のファイルの行の違いが chigau まで・残りの道の中身が全部同じになる、本物の版を探して写す。
                                     見つからない間は写さない（公開の後で本流へ入れる事もあるので、1時間たっても無い時だけ知らせる）
  - {"ban"}                        … この版に留める（お休み中のソフト）
  koukai の無いソフトは、写しを新しくしない
  - 主任が rireki.py noseru で更新の歴に載せた時・採用した案を本物に入れた時も、すぐ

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

import collections
import contextlib
import datetime as dt
import fnmatch
import io
import json
import msvcrt
import re
import secrets
import subprocess
import sys
import zipfile
from pathlib import Path

M = None  # 門番（mon）
P = None  # project
SONOMAMA = "写しはそのままにしました"
OIKAKE = dt.timedelta(hours=1)  # 公開した後に本物の本流へ入れる事もあるので、しばらくは、同じ版が無くても騒がない
YARINAOSHI = dt.timedelta(minutes=30)  # 写せなかった時に、次に試すまで
SHIRABE = {
    "kagi": r"AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|\bsk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,}|xox[abprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY|Bearer [A-Za-z0-9._-]{16,}|script\.google\.com/macros",
    "michi": r"[A-Za-z]:[\\/]+(?:Users|cl|AI)[\\/]|/Users/[a-z]+/|/home/[a-z]+/",
    "uchi": r"[a-z0-9-]+\.ts\.net|\b(?:10|192\.168|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7]))\.\d{1,3}\.\d{1,3}(?:\.\d{1,3})?\b",
    "mail": r"[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com)[A-Za-z0-9-]+\.[A-Za-z]{2,}(?:\.[A-Za-z]{2,})?",
    "denwa": r"(?<![\d.-])0\d{1,3}-\d{2,4}-\d{4}(?!\d)",
    "hanashi": r"特許|出願|社長|頼み帳|指示書|原典",
}

UMEKOMI = re.compile(r"[A-Za-z0-9+/]{400,}={0,2}")  # 立体や絵を字に直して埋めこんだ所。長い並びの中に、たまたま鍵と同じ形が出る


def git(*a, cwd=None, inp=None, timeout=600) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.quotepath=false", *a], cwd=cwd, input=inp, capture_output=True, creationflags=M.NO_WINDOW, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"git {a[0]}: " + r.stderr.decode("utf-8", "replace").strip()[-200:])
    return r


def kagami(repo: str) -> str:
    """自分用の鏡。取り寄せに失敗したら止まる（古い鏡から選ぶと、前の版を写したのに「済み」になる）。"""
    k = str(M.mirror({"repo": repo}))
    git("fetch", "-q", "origin", "+refs/heads/*:refs/heads/*", cwd=k)
    return k


class Nai(RuntimeError):
    """世に出した版と同じ物が、本物の本流に（まだ）無い。"""


def dashita(p: dict, k: str) -> str:
    """世に出した版と同じ、本物の版（k＝本物の鏡）。同じ物がいくつもあれば、いちばん古い物＝出した後の直しを混ぜない。"""
    m, s = p["moto"], p.get("koukai")
    if not s:
        raise RuntimeError("世に出した版が決まっていません。hyou.json の koukai を書いてください")

    def ban(d: str, r: str) -> str:
        return git("--git-dir", d, "rev-parse", "--verify", r + "^{commit}").stdout.decode().strip()

    def mono(d: str, c: str) -> dict[str, str]:
        r = git("--git-dir", d, "ls-tree", "-r", "-z", c, "--", *s["onaji"]).stdout.decode("utf-8")
        return {x.split("\t", 1)[1]: x.split("\t", 1)[0].split()[2] for x in r.split("\0") if x}

    def gyou(d: str, h: str) -> collections.Counter:
        return collections.Counter(git("--git-dir", d, "cat-file", "blob", h).stdout.replace(b"\r\n", b"\n").split(b"\n"))
    if s.get("ban"):
        return ban(k, s["ban"])
    if s["repo"] == m["repo"]:
        return ban(k, "refs/heads/" + s["eda"])
    w = kagami(s["repo"])
    soto, atama, deta = mono(w, ban(w, "refs/heads/" + s["eda"])), s["onaji"][0], ""
    if atama not in soto:
        raise RuntimeError(f"公開先に {atama} がありません。hyou.json の koukai を見直してください")
    g = gyou(w, soto.pop(atama))
    for c in git("--git-dir", k, "rev-list", "--first-parent", "--max-count=80", "refs/heads/" + m["eda"]).stdout.decode().split():
        uchi = mono(k, c)
        h = uchi.pop(atama, "")
        a = gyou(k, h) if h and uchi == soto else None
        if a is not None and max((a - g).total(), (g - a).total()) <= s["chigau"]:
            deta = c
        elif deta:
            break
    if not deta:
        raise Nai(f"公開した版と同じ物が、本物（{m['repo']} の {m['eda']}）に見つかりません。公開した中身を、本流へ入れてください")
    return deta


def toru(p: dict) -> tuple[str, dict[str, bytes]]:
    """本物の、世に出した版から、写してよい物だけを取り出す（自分用の鏡から。ほかの部屋の作業場には触らない）。"""
    m = p["moto"]
    k = kagami(m["repo"])
    sha = dashita(p, k)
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
            l = UMEKOMI.sub(" ", l)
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
        return f"採用した案がまだ本物に入っていないので、{SONOMAMA}（" + "、".join(nokori) + "）"
    if P.honryuu_mada(p["repo"]):
        raise RuntimeError("人が本流へ直に入れた物を、まだ読んでいません。読んだら kenpin.py main で控えてください")
    return ""


def kaku(pid: str, **k) -> None:
    """控え（utsushi.json）の1本分を書き足す。"""
    with P.JOU:
        u = P._y("utsushi.json", {})
        u.setdefault(pid, {}).update(k)
        P._k("utsushi.json", u)


@contextlib.contextmanager
def hitori(pid: str):
    """同じ写しを、門番と主任の道具が同時に作らないようにする。"""
    f = P.d() / "utsushi" / f"{pid}.jou"
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "a+b") as h:
        try:
            h.seek(0)
            msvcrt.locking(h.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise RuntimeError("いま、別の所で同じ写しを作っています。少しして、もう一度どうぞ") from None
        yield  # 閉じると、札も外れる


def koushin(pid: str) -> str:
    """写しを、本物の今に合わせる。戻り＝一言。だめなら RuntimeError。"""
    with hitori(pid):
        return _koushin(pid)


def _koushin(pid: str) -> str:
    p = P.pj(pid)
    if not p or not p.get("moto"):
        raise RuntimeError("写しのあるソフトではありません：" + pid)
    if mada(pid):
        return f"採用した案がまだ本物に入っていないので、{SONOMAMA}（" + "、".join(mada(pid)) + "）"
    sha, naka = toru(p)
    x = P._y("utsushi.json", {}).get(pid) or {}
    haya = [k for k, a in P._y("an.json", {}).items() if k.startswith(pid + "#") and a.get("ireta") and x.get("moto") == sha and a["ireta"] > x.get("hi", "")]
    if haya:  # 世に出す前に「本物に入った」を押した。今の版で写すと、採用した中身が写しから消える
        return f"採用した案の入った版が、まだ世に出ていないので、{SONOMAMA}（" + "、".join(haya) + "）"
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
    kaku(pid, moto=sha, hi=M.ima())
    return f"{p['na']}：本物の {sha[:7]} に合わせました（{len(kawari)} 枚変わった・全部で {len(naka)} 枚）"


def eda_ban(repo: str, eda: str) -> str:
    """倉庫の枝の、今の版。"""
    g = M.gh("api", f"repos/{M.OWNER}/{repo}/git/ref/heads/{eda}", "--jq", ".object.sha")
    if g.returncode or not re.fullmatch(r"[0-9a-f]{40}", g.stdout.strip()):
        raise RuntimeError(f"{repo} の版を聞けませんでした：" + g.stderr.strip()[-160:])
    return g.stdout.strip()


def tanomu(pid: str) -> None:
    """次に集める時に、すぐ写してもらう（主任の道具から）。"""
    kaku(pid, iso=secrets.token_hex(4), tsugi="")  # 毎回ちがう印＝写している最中に頼まれた分を、済んだ事にしない


def sugu(ima) -> None:
    """集める係から（3分ごと）：公開先の版が変わったソフトと、頼まれたソフトを、すぐ写し直す。1本でつまずいても、次へ進む。"""
    import rireki
    rireki.tsunagu(M)
    for p in P.hyou():
        if not p.get("moto") or p.get("j") != "ok":
            continue
        try:
            sugu_1(p, ima)
            rireki.wasuremono(p, ima)
        except Exception as e:
            M.log(f"公開先を見に行けませんでした {p['id']} {str(e)[:200]}")


def sugu_1(p: dict, ima) -> None:
    x, k = P._y("utsushi.json", {}).get(p["id"]) or {}, p.get("koukai")
    if not k:
        return
    ban = k.get("ban") or eda_ban(k["repo"], k["eda"])
    if ban != x.get("koukai_mita"):  # 公開先が動いた。歴の1行も待つ（はじめて見た時は待たない）
        kawari = {"koukai_mita": ban, "tsugi": "", "oikake": (ima + OIKAKE).isoformat(timespec="minutes"), **({"reki_kara": ima.isoformat(timespec="minutes")} if x.get("koukai_mita") else {})}
        kaku(p["id"], **kawari)
        x = {**x, **kawari}
    if x.get("tsugi") and ima < dt.datetime.fromisoformat(x["tsugi"]):
        return
    if not x.get("iso") and ban == x.get("koukai"):
        return
    try:
        kekka = koushin(p["id"])
        naze = kekka if SONOMAMA in kekka else ""
        if kekka != x.get("naze"):
            M.log("写し " + kekka)
    except Exception as e:
        if isinstance(e, Nai) and ima < dt.datetime.fromisoformat(x["oikake"]):
            return
        naze = str(e)[:600]
        shiraseru_dame(p, naze, ima)
    with P.JOU:
        tochuu = (P._y("utsushi.json", {}).get(p["id"]) or {}).get("iso") != x.get("iso")  # 写している間に、また頼まれた
        kaku(p["id"], naze=naze, **({"tsugi": "" if tochuu else (ima + YARINAOSHI).isoformat(timespec="minutes")} if naze else {"koukai": ban, "tsugi": "", "shiraseta": "", **({} if tochuu else {"iso": ""})}))


def shiraseru_dame(p: dict, naze: str, ima) -> None:
    """同じわけは、1日1回だけ。"""
    ato = f"{ima:%Y-%m-%d} {naze}"
    if (P._y("utsushi.json", {}).get(p["id"]) or {}).get("shiraseta") == ato:
        return
    kaku(p["id"], shiraseta=ato)
    M.log(f"写しを新しく出来ませんでした {p['id']} {naze}")
    M.oshiraseru(f"参加用の写しを新しく出来ませんでした：{p['na']}（{p['repo']}）\n{naze}\n前の写しのまま、参加は続けられます。見る道具：mon/utsushi.py miru {p['id']}")


def mainichi(ima) -> None:
    """集める係から：1日1回、朝4時の後に。採用した案の、済んでいない仕事の知らせ。"""
    if ima.hour < 4:
        return
    kyou, u = f"{ima:%Y-%m-%d}", P._y("utsushi.json", {})
    for p in P.hyou():
        x = u.get(p["id"]) or {}
        if not p.get("moto") or p.get("j") != "ok" or x.get("mita") == kyou:
            continue
        try:
            if mada(p["id"]):  # 採用したのに本物に入らないと、写しも古いまま止まる。1日1回、受け持ちの主任へ
                an = P._y("an.json", {})
                M.oshiraseru("\n".join(b for b in ((f"{w}：{p['na']}（{'、'.join(k.split('#')[1] + ' 番' for k in ks)}）。{doushite}" if ks else "") for w, doushite, ks in (
                    ("採用された案が、まだ本物に入っていません", f"本物に入れて世に出したら、rireki.py noseru {p['id']} \"<使う人に見える違いを1行>\" --an <番号> を押してください（1行をもう載せてあるなら、同じ文に --hi <その行の日付> と --an を付ける）。", [k for k in mada(p["id"]) if not an[k].get("modoshi")]),
                    ("社長が取り消した案が、まだ写しから戻っていません", f"写しから戻して、kenpin.py torikeshi {p['repo']} <番号> を押してください。本物には入れないでください。", [k for k in mada(p["id"]) if an[k].get("modoshi")]))) if b)
                             + "\nそれまで参加用の写しは古いままです。", p.get("ate", ""))
                M.okosu(p.get("ate", ""), "採用か取り消しの後の仕事が、まだ済んでいない案があります。", "頼み帳を見て、済ませてください。")
            k = p.get("koukai")  # 公開先を聞けないままだと、写しが黙って止まる。1日1回は確かめて、だめなら知らせる
            if not k:
                raise RuntimeError("世に出した版が決まっていません。hyou.json の koukai を書いてください")
            if not k.get("ban"):
                eda_ban(k["repo"], k["eda"])
        except Exception as e:
            shiraseru_dame(p, str(e)[:600], ima)
        kaku(p["id"], mita=kyou)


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
