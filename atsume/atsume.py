"""KAI社員ページ 集める係（コア）。

指示書・報告書・コミットの日誌・ダメ出しのメモ・仕事の歴から、ソフトごとの「開発部屋」の材料を機械で集め、
1つの data.json にする。新しく書く手間はかけない（今ある物を読むだけ）。
使い方: python -I -X utf8 atsume.py <設定.json> <出す場所/data.json>
罠メモ: 設定（集める元の場所）は内緒の場所に置く。鍵らしい行は丸ごと捨てる（暗号にする前の守り）。
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

JST = dt.timezone(dt.timedelta(hours=9))
NO_WINDOW = 0x08000000

# 鍵・合言葉らしい物が混じる行は捨てる
KAGI = re.compile(
    r"(ghp_|github_pat_|gho_|sk-[A-Za-z0-9]|AIza[0-9A-Za-z]|xox[bp]-|-----BEGIN|"
    r"(password|passwd|token|secret)\s*[:=]\s*\S|"
    r"(合言葉|パスワード|鍵|暗証)\s*[:：=＝は]\s*[`「\"']?[A-Za-z0-9_\-]{6,}|"
    r"[A-Za-z0-9_\-+/]{36,})",
    re.I,
)
HIZUKE = re.compile(r"(20\d\d)-(\d\d)-(\d\d)(?:[ T]?(\d\d):(\d\d))?")
HIZUKE_FILE = re.compile(r"_(20\d\d)(\d\d)(\d\d)(?:_(\d\d)(\d\d))?")
# 開発でない私事の見出しは読まない
SHIJI_NOZOKU = re.compile(r"様子|体調|健康|耳|お金の練習")
KOBANASHI = re.compile(r"いきさつ|事件|落とし穴|失敗|ハマ|踏んだ|反省|止まった|固まっ|壊れ|しくじ|叱|ダメ出し|だめ出し")


# パソコンの中の場所（C:\… や ~/…）は読む人に要らないので名前だけ残す
BASHO = re.compile(r"(?:[A-Za-z]:[\\/]|~/)[^\s　、。（）()「」]*?([^\\/\s　、。（）()「」]+)(?=[\s　、。（）()「」]|$)")


# 家での呼び名は会社のページでは「社長」（2026-11-25 社長の指示）
YOBINA = re.compile(r"ハイロ(様|さん|さま)?")

# 社員（社長以外）の版に出さない内輪の話（2026-11-25 社長「変なことまで共有しなくていい」）
NAIWA = re.compile(r"オフレコ|真実|不正|権限の段|グランドマスター|叱|ダメ出し|だめ出し|反省|scold|めんどく|お伺い|係長|主任|社長「|社長（|経由|給料|お金|体調|小話|いきさつ|事件")
TOKKYO = re.compile(
    r"特許|出願|発明|請求項|弁理士|先行技術|進歩性|優先権|拒絶理由|(?:EN|DK|BB|ＥＮ|ＤＫ|ＢＢ)[-－‐‑–]\d+",
    re.I,
)


def kirei(s: str, n: int = 420) -> str:
    s = re.sub(r"\*\*|`|~~", "", s).strip()
    s = YOBINA.sub("社長", s)
    s = BASHO.sub(r"\1", s)
    s = re.sub(r"^[-*・]\s*", "", s)
    s = re.sub(r"\s+", " ", s)
    return s if len(s) <= n else s[: n - 1] + "…"


def hizuke(s: str) -> str:
    m = HIZUKE.search(s)
    if not m:
        return ""
    y, mo, d, h, mi = m.groups()
    return f"{y}-{mo}-{d}" + (f" {h}:{mi}" if h else "")


def anzen(s: str, scrub: list[str]) -> bool:
    return not KAGI.search(s)


def yomu(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def shijisho_kara(path: Path, scrub: list[str]) -> dict:
    """指示書を見出しごとに分け、思い・決まった事・採らなかった案・進み・小話を拾う。"""
    out = {k: [] for k in ("omoi", "kimatta", "fusaiyou", "susumi", "kobanashi")}
    midashi = ""
    midashi_hi = ""
    saigo_hi = ""
    for raw in yomu(path).splitlines():
        line = raw.rstrip()
        if line.startswith("#"):
            midashi = line.lstrip("#").strip()
            midashi_hi = hizuke(midashi)
            saigo_hi = ""
            continue
        if not line.strip() or SHIJI_NOZOKU.search(midashi):
            continue
        if not anzen(line, scrub):
            continue
        t = kirei(line)
        if len(t) < 6:
            continue
        hi = hizuke(line) or saigo_hi or midashi_hi
        saigo_hi = hi
        item = {"hi": hi, "text": t, "moto": path.stem, "midashi": kirei(midashi, 80)}
        if "思い" in midashi:
            out["omoi"].append(item)
        elif "【決" in line or (("決まった" in midashi or "決" in midashi[:3]) and raw.lstrip().startswith("-")):
            out["kimatta"].append(item)
        elif "採らなかった" in midashi or "不採用" in line:
            out["fusaiyou"].append(item)
        elif "進み" in midashi or re.match(r"\s*-\s*(進み|20\d\d-)", raw):
            out["susumi"].append(item)
        if KOBANASHI.search(line) and raw.lstrip().startswith("-"):
            out["kobanashi"].append(item)
    return out


def houkoku_kara(d: Path, scrub: list[str]) -> list[dict]:
    res = []
    if not d.is_dir():
        return res
    for p in sorted(d.glob("*.md")):
        if "報告" not in p.name and "公開" not in p.name:
            continue
        txt = yomu(p)
        lines = txt.splitlines()
        daimei = kirei(lines[0].lstrip("#"), 120) if lines else p.stem
        naiyou, tore = [], False
        for ln in lines[1:]:
            if ln.startswith("## "):
                tore = "出来た" in ln or "済んだ" in ln
                continue
            if tore and ln.strip() and anzen(ln, scrub):
                naiyou.append(ln.strip())
        m = HIZUKE_FILE.search(p.stem)
        hi = f"{m[1]}-{m[2]}-{m[3]}" + (f" {m[4]}:{m[5]}" if m and m[4] else "") if m else ""
        res.append({"hi": hi, "daimei": daimei, "naiyou": kirei(" ".join(naiyou), 600), "moto": p.name})
    return res


def git_kara(repo: Path, scrub: list[str]) -> list[dict]:
    if not (repo / ".git").exists():
        return []
    try:
        r = subprocess.run(
            ["git", "-C", str(repo), "log", "-n", "80", "--date=format:%Y-%m-%d %H:%M", "--pretty=%ad\t%s"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
            creationflags=NO_WINDOW if sys.platform == "win32" else 0,
        )
    except Exception:
        return []
    res = []
    for ln in r.stdout.splitlines():
        if "\t" not in ln:
            continue
        hi, s = ln.split("\t", 1)
        if anzen(s, scrub):
            res.append({"hi": hi, "text": kirei(s, 200), "repo": repo.name})
    return res


def memo_kara(d: Path, nozoku: list[str]) -> list[dict]:
    res = []
    # 見出しは MEMORY.md の日本語の題を使う（description は英語が多い）
    dai = dict((m[2], m[1]) for m in re.finditer(r"^- \[(.+?)\]\((.+?)\)", yomu(d / "MEMORY.md"), re.M))
    for p in sorted(d.glob("*.md")):
        if p.name == "MEMORY.md" or any(n in p.name for n in nozoku):
            continue
        txt = yomu(p)
        if "type: feedback" not in txt:
            continue
        m = re.search(r"^description:\s*(.+)$", txt, re.M)
        setsumei = m[1].strip().strip('"') if m else ""
        body = txt.split("---", 2)[-1].strip()
        why = re.search(r"\*\*Why:?\*\*:?\s*(.+)", body)
        honbun = [ln for ln in body.splitlines() if ln.strip() and not ln.startswith("**") and anzen(ln, [])]
        res.append({
            "namae": p.stem,
            "setsumei": kirei(dai.get(p.name, setsumei), 240),
            "honbun": kirei(" ".join(honbun), 500),
            "naze": kirei(why[1], 300) if why else "",
            "hi": hizuke(body) or hizuke(setsumei),
            "_zen": setsumei + "\n" + body,
        })
    return res


# 書類の中で、埋まった住所・番号などは社員ページへ出さない（空欄の【社長記入】は残す）
FUSE = [re.compile(r"〒?\d{3}-\d{4}"), re.compile(r"\d{2,4}-\d{2,4}-\d{3,4}"), re.compile(r"\d{7,}")]


# 公式のダウンロード・料金のページへのリンクは、長い道や数字が鍵・番号に見えて消されないよう、確かめる間だけ外して後で戻す
# （2026-11-27 入口の作り直し。決まったサイトだけ）
KOUSHIKI = re.compile(r"\]\((https://(?:claude\.ai|claude\.com|chatgpt\.com|apps\.apple\.com|play\.google\.com|get\.microsoft\.com)/[^)\s]*)\)")


def fuseji(t: str, kakusu: list[str]) -> str:
    out = []
    for ln in t.splitlines():
        mamoru: list[str] = []

        def kae(m, mamoru=mamoru):
            mamoru.append(m.group(1))
            return f"](\x00{len(mamoru) - 1}\x00)"
        ln = KOUSHIKI.sub(kae, ln)
        if KAGI.search(ln):
            continue
        ln = YOBINA.sub("社長", ln)
        for w in kakusu:
            if w:
                ln = ln.replace(w, "【社長記入】")
        for r in FUSE:
            ln = r.sub("【社長記入】", ln)
        for i, u in enumerate(mamoru):
            ln = ln.replace(f"](\x00{i}\x00)", f"]({u})")
        out.append(ln)
    return "\n".join(out)


def anken_mei(namae: str) -> str:
    return re.sub(r"(主任|係長)$", "", namae.strip()).rstrip()


def rekishi_kara(settei: dict, scrub: list[str]) -> dict[str, list[dict]]:
    rekishi = settei.get("rekishi")
    if not rekishi or not rekishi.get("path"):
        return {}

    atesaki: dict[str, list[str]] = {}
    for soft in settei["soft"]:
        for namae in soft.get("anken", [soft["namae"]]):
            anken = anken_mei(namae)
            if anken and soft["id"] not in atesaki.get(anken, []):
                atesaki.setdefault(anken, []).append(soft["id"])
    nozoku = {anken_mei(n) for n in rekishi.get("nozoku", [])}
    ima = dt.datetime.now(JST)
    kara = ima - dt.timedelta(days=rekishi.get("hibi", 21))
    susumi: dict[str, list[dict]] = {}
    try:
        source = Path(rekishi["path"]).open(encoding="utf-8-sig", errors="replace")
    except OSError:
        return {}
    with source:
        for line in source:
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    continue
                hi = dt.datetime.fromisoformat(row.get("ji", ""))
            except (ValueError, TypeError):
                continue
            hi = hi.astimezone(JST) if hi.tzinfo else hi.replace(tzinfo=JST)
            if not kara <= hi <= ima:
                continue

            anken = row.get("anken")
            midashi = row.get("midashi")
            if not isinstance(anken, str) or not isinstance(midashi, str):
                continue
            anken = anken_mei(anken)
            ban = str(row.get("ban") or "")
            if not anken or any(KAGI.search(s) for s in (anken, midashi, ban)):
                continue
            text = kirei(fuseji(midashi, scrub))
            if not text:
                continue
            item = {"hi": hi.strftime("%Y-%m-%d %H:%M"), "text": text,
                    "moto": "仕事の歴", "ban": fuseji(ban, scrub)}
            if anken in atesaki:
                for soft_id in atesaki[anken]:
                    susumi.setdefault(soft_id, []).append(item)
            elif anken not in nozoku:
                namae = kirei(fuseji(anken, scrub))
                susumi.setdefault("sonota", []).append(dict(item, text=f"【{namae}】{text}"))
    return susumi


# 見出しだけで中身の無い行／アドレス・番号・鍵らしき文字列の行／同じ中身の繰り返しは見せない（2026-11-25 社長）
MIENAI = re.compile(r"[:：]\s*$|https?:|https?[A-Za-z0-9]{6,}|\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}|/h/|(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Z])[A-Za-z0-9_-]{16,}")
ATAMA = re.compile(r"^\s*(20\d\d-\d\d-\d\d(\s+\d\d:\d\d)?\s*)?")


def seiri(xs: list[dict], *, hi_mo: bool = False) -> list[dict]:
    mita, out = set(), []
    for x in xs:
        t = x.get("text") or x.get("daimei") or x.get("setsumei") or ""
        if t and MIENAI.search(t):
            continue
        if MIENAI.search(" ".join(str(v) for v in x.values() if isinstance(v, str)).replace("：", "").replace(":", "")):
            continue
        kagi = (x.get("hi", ""), t) if hi_mo else ATAMA.sub("", t + "|" + (x.get("naiyou") or "")).strip()
        if kagi in mita:
            continue
        mita.add(kagi)
        out.append(x)
    return out


def csv_hyou(t: str) -> str:
    """表計算の CSV を、画面で読める表（md の表）にする。中身が見出しだけなら「まだ書き込みはありません」を添える。"""
    import csv
    import io
    rows = [[c.strip().replace("|", "／") for c in r] for r in csv.reader(io.StringIO(t)) if any(c.strip() for c in r)]
    if not rows:
        return "（まだ中身がありません）"
    w = max(len(r) for r in rows)
    rows = [r + [""] * (w - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * w] + ["| " + " | ".join(r) + " |" for r in rows[1:]]
    if len(rows) == 1:
        out.append("\n（まだ書き込みはありません。表計算のソフトで開いて書き込めます）")
    return "\n".join(out)


def shoukai_yomu(p: Path, settei: dict) -> dict:
    """shoukai.json の soft を、{galleria} などの波かっこを juusho（と mon.url から作る {kai}）で埋めて返す。"""
    t = json.loads(p.read_text(encoding="utf-8"))
    ju = dict(t.get("juusho") or {})
    mu = str((settei.get("mon") or {}).get("url", "")).rstrip("/")
    if mu:
        ju.setdefault("kai", mu + "/kai")

    def ume(x):
        if isinstance(x, str):
            return re.sub(r"\{([a-z_]+)\}", lambda m: ju.get(m.group(1), m.group(0)), x)
        if isinstance(x, list):
            return [ume(v) for v in x]
        if isinstance(x, dict):
            return {k: ume(v) for k, v in x.items()}
        return x
    return ume(t.get("soft") or {})


def hoka_no_mono(settei: dict) -> dict:
    """門番の行き先・開発の表・会社設立の書類・手引き・AIの包み（社長と社員の両方の箱へ）。鍵は箱ごとに別で入れる。"""
    o: dict = {"kaihatsu": [], "shorui": [], "tebiki": [], "tsutsumi": None}
    for s in settei["soft"]:
        if s.get("kaihatsu"):
            o["kaihatsu"].append(dict(s["kaihatsu"], id=s["id"], namae=s["namae"]))
    o["kaihatsu"] += settei.get("kaihatsu_hoka", [])
    st = settei.get("setsuritsu")
    if st:
        for f in st["files"]:
            fp = Path(st["dir"]) / f
            if fp.exists():
                naka = fp.read_text(encoding="utf-8-sig")
                if fp.suffix.lower() == ".csv":
                    naka = csv_hyou(naka)
                o["shorui"].append({"daimei": re.sub(r"^\d+_|\.(md|csv)$", "", f).replace("_", "・") + ("（表）" if fp.suffix.lower() == ".csv" else ""),
                                    "hi": dt.datetime.fromtimestamp(fp.stat().st_mtime, JST).strftime("%Y-%m-%d %H:%M"),
                                    "md": fuseji(naka, st.get("kakusu", []))})
        o["shorui_midashi"] = st.get("midashi", "会社設立へ向けて")
    tb = settei.get("tebiki_dir")
    if tb:
        for fp in sorted(Path(tb).glob("*.md")):
            o["tebiki"].append({"id": fp.stem, "md": fuseji(fp.read_text(encoding="utf-8"), [])})
    at = settei.get("ai_tsutsumi")
    if at:
        try:
            ban = json.loads((Path(at["dir"]) / at["ban"]).read_text(encoding="utf-8"))
            fp = Path(at["dir"]) / at["file"]
            o["tsutsumi"] = {"namae": fp.name, "ban": ban.get("ban"), "koushin": ban.get("koushin"),
                             "md": fuseji(fp.read_text(encoding="utf-8"), [])}
        except Exception:
            pass
    yr = settei.get("yaritai")  # 「やりたい人がいたら進めてね」の札の表（内緒の場所の JSON・札は fuda に1項目足すだけで増える）
    if yr:
        try:
            t = json.loads(Path(yr).read_text(encoding="utf-8"))
            if t.get("fuda"):
                o["yaritai"] = {"midashi": t.get("midashi", "やりたい人がいたら進めてね"), "hitokoto": t.get("hitokoto", ""),
                                "shain_kakusu": t.get("shain_kakusu") or [],
                                "fuda": [f for f in t["fuda"] if f.get("daimei")]}
        except Exception:
            pass
    sk = settei.get("shoukai")  # ソフトの説明（プレゼンの形）。住所は表の juusho の1か所で替える
    if sk:
        try:
            o["shoukai"] = shoukai_yomu(Path(sk), settei)
        except Exception:
            pass
    sl = settei.get("slack")  # 会社の Slack（招待のリンク・最初の部屋）。公開の倉庫・鍵の外の頁には出さない＝鍵の中身の札だけ
    if sl and str(sl.get("url", "")).startswith("https://"):
        o["slack"] = {k: sl.get(k, "") for k in ("namae", "url", "heya")}
    mon = settei.get("mon")
    if mon:
        k = json.loads(Path(mon["kagi"]).read_text(encoding="utf-8"))
        o["mon"] = {"url": mon["url"], "_shain": k["shain"], "_shachou": k["shachou"]}
    return o


YARITAI_DASU = ("id", "daimei", "hitokoto", "imamade", "korekara", "dekiru", "okane_zero", "okane_kakeru", "dankai", "dare")  # dankai_shousai は社内の部屋どうしのやり取りの記録なので出さない
KAIHATSU_DASU = ("id", "namae", "repo", "tameshi", "apk", "page", "setsumei", "renshuu")


# 特許の言い換え・割合の数字・社内の置き場（札の文に混じる物）
UCHIWA = re.compile(TOKKYO.pattern + r"|知財|芽：|三者委員会|次の相談へ|窓口の相談|US ?\d{6,}|【[0-9０-９]{4}】|段落|取り分|うちがいただく|還元|指示書|local_|課長へ", re.I)


def uchiwa_nuki(v):
    """社員の版：特許や社内の話が混じる文だけを抜く（並びは、その行ごと抜く）。PCの中の場所は名前だけ残す。"""
    if isinstance(v, list):
        return [uchiwa_nuki(x) for x in v if not UCHIWA.search(str(x))]
    if not isinstance(v, str):
        return v
    v = re.sub(r"（[^（）]*）", lambda m: "" if UCHIWA.search(m.group(0)) else m.group(0), v)
    return BASHO.sub(r"\1", "".join(b for b in re.split(r"(?<=[。\n])", v) if not UCHIWA.search(b))).strip()


def shain_ban(data: dict, p: Path, shachou_dake: set[str]) -> None:
    """社員の版：エピソード（小話・ダメ出しと学び・ラボの心得）と、思い・決まった事・採らなかった案は社長だけ（「〜_小話.md」の思い・小話は社員にも出す）。
    進み・出来た事・工事日誌は、内輪や特許の話が混じる行を落として出す。"""
    def ok(x: dict) -> bool:
        # 罠：出どころ（moto＝帳面の名前「〜主任」）まで網にかけると、主任の指示書の行が全部落ちる
        bun = json.dumps({k: v for k, v in x.items() if k != "moto"}, ensure_ascii=False)
        return not (NAIWA.search(bun) or TOKKYO.search(bun))

    def kokai(x: dict) -> bool:  # 社長が「社員にも」と言った話は「〜_小話.md」に書く＝社員の版にも出す
        return str(x.get("moto", "")).endswith("_小話")  # 帳面ごと社員向けに書く物なので内輪の言葉の網はかけない
    soft = []
    for h in data["soft"]:
        if h["id"] in shachou_dake:
            continue
        soft.append({"id": h["id"], "namae": h["namae"], "hitokoto": h["hitokoto"],
                     "omoi": [x for x in h["omoi"] if kokai(x)], "kimatta": [], "fusaiyou": [],
                     "kobanashi": [x for x in h["kobanashi"] if kokai(x)], "dameshi": [],
                     # 仕事の歴の見出しは社長の版だけ（まだ出願していない仕組みの中身が混じるため・特許部 2026-12-09）
                     "susumi": [x for x in h["susumi"] if x.get("moto") != "仕事の歴" and ok(x)],
                     "houkoku": [], "commit": []})  # 画面でも隠している記録なので、箱にも入れない（2026-12-27）
    hoka = {k: v for k, v in data.get("hoka", {}).items()}
    if "kaihatsu" in hoka:
        hoka["kaihatsu"] = [{k: s[k] for k in KAIHATSU_DASU if k in s} for s in hoka["kaihatsu"] if s.get("id") not in shachou_dake]
    if "tebiki" in hoka:  # 主任（社内の AI）向けの手引きは、参加する人の画面に出さない（2026-12-27）
        hoka["tebiki"] = [t for t in hoka["tebiki"] if not t["id"].startswith("主任向け")]
    if not str((hoka.get("tsutsumi") or {}).get("namae", "参加者の包み")).startswith("参加者の包み"):  # 社内の AI 向けの包みは渡さない
        hoka["tsutsumi"] = None
    if "shoukai" in hoka:
        hoka["shoukai"] = {k: v for k, v in hoka["shoukai"].items() if k not in shachou_dake}
    if hoka.get("yaritai"):  # 特許の出願待ち・下書きの札は社長だけ（2026-12-06 社長・課長の頼み 1209-163459-33）
        yr = hoka["yaritai"]
        # 画面に出す項目だけ。特許の見立て（tokkyo_jiku）などは、画面に出ていなくても箱に入れない（2026-12-27）
        fuse = [str(w) for w in yr.get("shain_kakusu", []) if w]  # 札は出してよいが、まだ出せない中身の行（言葉は内緒の札の表に書く。ここは公開の倉庫なので書かない）
        def dasu(v):
            if isinstance(v, list):
                return uchiwa_nuki([x for x in v if not any(w in str(x) for w in fuse)])
            return uchiwa_nuki("".join(b for b in re.split(r"(?<=[。\n])", v) if not any(w in b for w in fuse)) if isinstance(v, str) else v)
        hoka["yaritai"] = dict({k: v for k, v in yr.items() if k != "shain_kakusu"}, fuda=[{k: dasu(f[k]) for k in YARITAI_DASU if k in f} for f in yr.get("fuda", [])
                                        if not re.search(r"出願待ち|特許の下書き|BB-002", str(f.get("dankai", ""))) and uchiwa_nuki(f.get("daimei", ""))])
    if "mon" in hoka:
        hoka["mon"] = {"url": hoka["mon"]["url"], "kagi": hoka["mon"]["_shain"], "dare": "shain"}
    p.write_text(json.dumps({"tsukutta": data["tsukutta"], "soft": soft, "lab_dameshi": [], "hoka": hoka},
                            ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> None:
    settei = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    out_path = Path(sys.argv[2])
    scrub = settei.get("scrub", [])
    rekishi = rekishi_kara(settei, scrub)
    shachou_dake = {s["id"] for s in settei["soft"] if s.get("shachou_dake")}
    shachou_dake.add("sonota")
    soft = settei["soft"]
    if rekishi.get("sonota"):
        soft = [*soft, {"id": "sonota", "namae": "そのほかの案件",
                        "hitokoto": "ソフトの部屋がまだ無い案件の、最近の進み"}]
    sdir = Path(settei["shijisho_dir"])
    memos = memo_kara(Path(settei["memory_dir"]), settei.get("memory_nozoku", []))
    tsukatta = set()
    soft_out = []
    for s in soft:
        heya = {"id": s["id"], "namae": s["namae"], "hitokoto": s.get("hitokoto", ""),
                "omoi": [], "kimatta": [], "fusaiyou": [],
                "susumi": rekishi.get(s["id"], []), "kobanashi": [],
                "houkoku": [], "commit": [], "dameshi": []}
        for f in s.get("shijisho", []):
            got = shijisho_kara(sdir / f, scrub)
            for k, v in got.items():
                heya[k].extend(v)
        for d in s.get("houkoku", []):
            heya["houkoku"].extend(houkoku_kara(Path(d), scrub))
        for g in s.get("git", []):
            heya["commit"].extend(git_kara(Path(g), scrub))
        for mm in memos:
            if any(k.lower() in mm["_zen"].lower() for k in s.get("kotoba", [])):
                heya["dameshi"].append({k: v for k, v in mm.items() if k != "_zen"})
                tsukatta.add(mm["namae"])
        for k in ("susumi", "houkoku", "commit", "kobanashi", "kimatta"):
            heya[k].sort(key=lambda x: x.get("hi", ""), reverse=True)
        for k in heya:
            if isinstance(heya[k], list):
                heya[k] = seiri(heya[k], hi_mo=k == "susumi" and s["id"] in rekishi)
        heya["susumi"] = heya["susumi"][:300]
        heya["kobanashi"] = heya["kobanashi"][:40]
        heya["kimatta"] = heya["kimatta"][:80]
        soft_out.append(heya)
    lab = [{k: v for k, v in mm.items() if k != "_zen"} for mm in memos if mm["namae"] not in tsukatta]
    data = {
        "tsukutta": dt.datetime.now(JST).isoformat(timespec="minutes"),
        "soft": soft_out,
        "lab_dameshi": lab,
        "hoka": hoka_no_mono(settei),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    shachou = dict(data, hoka=dict(data["hoka"]))
    if "mon" in shachou["hoka"]:
        m = shachou["hoka"]["mon"]
        shachou["hoka"]["mon"] = {"url": m["url"], "kagi": m["_shachou"], "dare": "shachou"}
    out_path.write_text(json.dumps(shachou, ensure_ascii=False, indent=1), encoding="utf-8")
    shain_ban(data, out_path.with_name(out_path.stem + "_shain.json"), shachou_dake)
    kazu = {h["namae"]: {k: len(h[k]) for k in ("omoi", "kimatta", "fusaiyou", "susumi", "kobanashi", "houkoku", "commit", "dameshi")} for h in soft_out}
    print(json.dumps({"lab_dameshi": len(lab), **kazu}, ensure_ascii=False))


if __name__ == "__main__":
    main()
