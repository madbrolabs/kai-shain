"""アドオン：更新の歴（プロジェクトページの部品）。「12月28日　強敵17人を描き直しました」を、ソフトごとに新しい順で見せる（2026-12-28 社長「4つとも作って」）。

使い方（受け持ちの主任が、本番に入れたらすぐ。1回の更新に1行）:
  python -I -X utf8 C:/cl/kai_shain_honban/mon/rireki.py noseru <ソフト> "<使う人に見える違いを1行>" [--an <採用した案の番号>]… [--hi 2026-12-28]
      （ソフト＝一閃 か issen。--an を付けると「岩田さんの案」と名前が出て、本人へ「本物に入りました」と知らせる。kenpin.py ireta は押さなくてよい。
       付け忘れたら、同じ文に --hi <その行の日付> と --an を付けてもう一度。途中で切れた時も、同じ命令をもう一度）
  python -I -X utf8 C:/cl/kai_shain_honban/mon/rireki.py nashi  <ソフト>                 使う人に見える違いが無い更新だった時（書き忘れの知らせを止める）
  python -I -X utf8 C:/cl/kai_shain_honban/mon/rireki.py miru   [<ソフト>]               載っている行と、その番号
  python -I -X utf8 C:/cl/kai_shain_honban/mon/rireki.py naosu  <ソフト> <行の番号> "<1行>"
  python -I -X utf8 C:/cl/kai_shain_honban/mon/rireki.py kesu   <ソフト> <行の番号>
押すのは、世に出した後。載せると、参加用の写しも数分で、世に出した版と同じになる（utsushi.py の sugu）。

書き方：ふつうの日本語で60字まで。「〜ました」で終える。使う人が見て分かる違いだけ。
書かない：仕組みややり方の説明・まだ公開していない物・特許の話・お金・社内の話・サーバーや版の記号・人の名前（案の名前は --an で付く）。
決まり（2026-12-28）：GitHub の記録から文や数や日付を作らない（人の書いた題も、そのまま載せない。主任が1行を書く）。人ごと・ソフトごとの回数・順位・グラフを出さない（残りの件数も出さない）。
置き場：内緒の場所/project/rireki.json {"no":最後の番号,"nashi":{ソフト:時刻},"reki":{ソフト:[{no,hi,kaita,bun,an:[{n,dare,github}],kesu:消した時刻}]}}（消した行も残す）
"""
from __future__ import annotations

import datetime as dt
import re
import sys
from pathlib import Path

M = None  # 門番（mon）
P = None  # project
NAGASA = 60
MIERU = 5  # はじめに見せる件数。残りは「もっと見る」
WASURE = dt.timedelta(hours=1)  # 公開してから、歴の1行を待つ時間
MAE = dt.timedelta(minutes=30)  # 公開の少し前に書いた1行も、その更新の分と見る
SOTO = re.compile(r"https?://|@|[A-Za-z]:[\\/]|\b[0-9a-f]{7,40}\b|発明|弁理士|知財|請求項|主任|サーバー|本番|未公開|まだ公開|公開前|非公開|近日|契約|取り分|[\d０-９,，.]+\s*[百千万億]*\s*円|[一-龠々](?<![皆客姉兄父母屋])さん")


def _k() -> dict:
    k = P._y("rireki.json", {})
    k.setdefault("no", 0), k.setdefault("nashi", {}), k.setdefault("reki", {})
    return k


def bun_miru(bun: str) -> str:
    """載せてよい1行か。よければ形を整えて返す。だめなら ValueError。"""
    import utsushi
    utsushi.tsunagu(M)
    b = M.kirei(bun, 400).rstrip("。 ")
    if not b:
        raise ValueError("1行を書いてください")
    if len(b) > NAGASA:
        raise ValueError(f"長すぎます（{len(b)}字）。{NAGASA}字までにしてください")
    kotoba = utsushi.kotoba()
    for shu, r in {**utsushi.SHIRABE, "社内": P.DASANAI, "そと": SOTO, **({"namae": "|".join(map(re.escape, kotoba))} if kotoba else {})}.items():
        m = re.search(getattr(r, "pattern", r), b, re.A)  # A＝日本語の字の隣も、言葉の切れ目と見る
        if m:
            raise ValueError(f"歴に出せない字があります（{'人の名前など' if shu == 'namae' else m[0][:20]}）。使う人に見える違いだけを、ふつうの言葉で書いてください")
    return b


def hi_miru(hi: str) -> str:
    kyou = dt.datetime.now(M.JST).date()
    if not hi:
        return kyou.isoformat()
    try:
        d = dt.date.fromisoformat(hi) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", hi) else None
    except ValueError:
        d = None
    if not d or not dt.date(2026, 1, 1) <= d <= kyou:
        raise ValueError("日付は 2026-12-28 の形で、今日までの日にしてください")
    return hi


def iki(pid: str, k: dict | None = None) -> list[dict]:
    """消していない行。新しい順。"""
    return sorted((x for x in (k or _k())["reki"].get(pid, []) if not x.get("kesu")), key=lambda x: (x["hi"], x["no"]), reverse=True)


def tasu(pid: str, bun: str, an: list[dict] = (), hi: str = "") -> dict:
    """1行足す。同じ日の同じ1行があれば、案の名前だけをそこへ足す。"""
    b, hi = bun_miru(bun), hi_miru(hi)
    with P.JOU:
        k = _k()
        x = next((x for x in iki(pid, k) if x["bun"] == b and x["hi"] == hi), None)
        if x and not an:
            raise ValueError(f"同じ日の同じ1行が、もう載っています（{x['no']} 番）")
        if x:
            x["an"] += an
        else:
            k["no"] += 1
            x = {"no": k["no"], "hi": hi, "kaita": M.ima(), "bun": b, "an": list(an)}
            k["reki"].setdefault(pid, []).append(x)
        P._k("rireki.json", k)
    M.log(f"更新の歴 {pid} {x['no']} 番")
    return x


def an_no(p: dict, n: int) -> dict:
    """案の番号から、出した人。"""
    x = next((x for x in P.prs(p) if x["n"] == int(n)), {})
    return {"n": int(n), "dare": P.github_no(x.get("dare", "")), "github": str(x.get("dare") or "")}


def noseru(p: dict, bun: str, an: list[int] = (), hi: str = "") -> str:
    """主任が本番に入れた後。案の番号があれば、その案を「本物に入った」と記して、本人へも知らせる。"""
    import utsushi
    utsushi.tsunagu(M)
    if p.get("renshuu"):
        raise ValueError("練習には、更新の歴はありません")
    b, hi, an = bun_miru(bun), hi_miru(hi), list(dict.fromkeys(int(n) for n in an))
    rec = {n: P.ireru_yoi(p, n) for n in an}  # 1つでもだめなら、何も書かずに止まる
    aru = {n: x for x in iki(p["id"]) for n in (a["n"] for a in x["an"]) if n in rec}
    tsuzuki = bool(an) and len(aru) == len(an) and any(not r.get("ireta") for r in rec.values())  # 載せた直後に切れた時の続き
    for n, x in aru.items():
        if rec[n].get("ireta") and not tsuzuki or not p.get("moto"):
            raise ValueError(f"案 {n} 番は、もう歴に載っています（{x['no']} 番「{x['bun']}」）")
    if tsuzuki:
        kekka = "歴にはもう載っているので、続きを済ませました"
    else:
        x = tasu(p["id"], b, [an_no(p, n) for n in an if n not in aru], hi)
        kekka = f"{p['na']}の歴に載せました（{x['no']} 番・{x['hi']}）：{b}"
    if not p.get("moto"):
        return kekka
    for n in an:
        P.ireta(p, n)
    utsushi.tanomu(p["id"])
    nokori = [k.split("#")[1] for k in utsushi.mada(p["id"])]
    return kekka + (f"\n採用した案 {'・'.join(nokori)} 番が、まだ「本物に入った」になっていません。それまで、参加用の写しは古いままです。この更新に入っているなら、同じ文に --hi {x['hi']} --an {' --an '.join(nokori)} を付けて、もう一度どうぞ"
                    if nokori else "\n参加用の写しは、数分で、世に出した版と同じになります")


def an_nashi(p: dict, n: int) -> str:
    """採用した案を本物に入れて出したが、使う人に見える違いが無い時（kenpin.py ireta … nashi）。"""
    import utsushi
    utsushi.tsunagu(M)
    k = P.ireta(p, n)
    utsushi.tanomu(p["id"])
    return k


def an_hazusu(pid: str, n: int) -> None:
    """採用の取り消し：その案の名前を歴から外す。その案だけの行は消す。"""
    with P.JOU:
        k = _k()
        for x in iki(pid, k):
            if any(a["n"] == int(n) for a in x["an"]):
                x["an"] = [a for a in x["an"] if a["n"] != int(n)]
                x.setdefault("hazushita", []).append(int(n))
                if not x["an"]:
                    x["kesu"] = M.ima()
        P._k("rireki.json", k)


def an_shirase(p: dict, n: int) -> None:
    """新しい企画（本物＝その倉庫）は、採用された時にもう本物に入っている。人の題は見ずに載せず、主任へ1行を頼む。"""
    M.oshiraseru(f"{p['na']} の案 {n} 番が入りました。使う人に見える違いがあれば、更新の歴に1行書いてください（無ければ、何もしなくてよい）：rireki.py noseru {p['id']} \"<1行>\" --an {n}", p.get("ate", ""))


def an_gyou(pid: str, n: int) -> list[str]:
    """取り消すと消える行（その案の名前だけが付いた行）。"""
    return [f"{x['no']} 番「{x['bun']}」" for x in iki(pid) if [a["n"] for a in x["an"]] == [int(n)]]


def miseru(p: dict, prs: list[dict] | None = None) -> list[dict]:
    """画面に出す形。案のページがまだある時だけ、番号を付ける（押すと開く）。"""
    aru = {x["n"] for x in (prs if prs is not None else P.prs(p))} if p.get("j") == "ok" else set()
    def dare(a: dict) -> str:  # 載せた後で ID と結んだ人も、名前で出す。GitHub の名前は出さない
        i = a.get("dare") or P.github_no(a.get("github", ""))
        return P.na(i) if i else "参加した人"
    return [{"hi": x["hi"], "b": x["bun"], "an": [{"n": a["n"] if a["n"] in aru else 0, "d": dare(a)} for a in x["an"]]} for x in iki(p["id"])]


def wasuremono(p: dict, ima: dt.datetime) -> None:
    """公開先が新しくなったのに、1時間たっても1行も「無し」も無ければ、受け持ちの主任へ1回だけ知らせる。部屋を起こすのは、1日1回まで。"""
    import utsushi
    utsushi.tsunagu(M)
    u = P._y("utsushi.json", {}).get(p["id"]) or {}
    kara = u.get("reki_kara")
    if not kara:
        return
    k, kara = _k(), dt.datetime.fromisoformat(kara)
    kaita = [x["kaita"] for x in k["reki"].get(p["id"], [])] + [k["nashi"].get(p["id"], "")]
    if any(t and dt.datetime.fromisoformat(t) >= kara - MAE for t in kaita):
        return utsushi.kaku(p["id"], reki_kara="")
    if ima - kara < WASURE:
        return
    an = "".join(" --an " + k.split("#")[1] for k in utsushi.mada(p["id"]))
    utsushi.kaku(p["id"], reki_kara="", okoshita=f"{ima:%Y-%m-%d}")
    M.oshiraseru(f"{p['na']}の公開先が {kara:%m-%d %H:%M} ごろ新しくなりましたが、プロジェクトページの「更新の歴」に1行がありません。\n"
                 f"使う人に見える違いがあれば：rireki.py noseru {p['id']} \"<1行>\"{an}{'（採用した案がこの更新に入っていなければ、--an は外す）' if an else ''}\n無ければ：rireki.py nashi {p['id']}\n道具：C:/cl/kai_shain_honban/mon/rireki.py（書き方は頭の文）", p.get("ate", ""))
    if u.get("okoshita") != f"{ima:%Y-%m-%d}":
        M.okosu(p.get("ate", ""), f"{p['na']}の更新の歴に、1行がありません。", "載せるか「無し」にしてください。")


def tsunagu(mon_) -> None:
    global M, P
    M, P = mon_, mon_.PJ


def main(a: list[str]) -> int:
    def soft(s: str) -> dict:
        p = next((p for p in P.hyou() if s in (p["id"], p["na"])), None)
        if not p:
            raise ValueError(f"プロジェクトページに無いソフトです：{s}（ある物：{'、'.join(p['na'] for p in P.hyou() if not p.get('renshuu'))}）")
        return p
    shu, a, an, hi = (a[0] if a else ""), a[1:], [], ""
    while len(a) >= 2 and a[-2] in ("--an", "--hi"):
        if a[-2] == "--hi":
            hi = a[-1]
        elif a[-1].isdigit():
            an.insert(0, int(a[-1]))
        else:
            shu = ""
        a = a[:-2]
    try:
        if shu == "noseru" and len(a) == 2:
            print(noseru(soft(a[0]), a[1], an, hi))
        elif an or hi:
            print(__doc__)
            return 2
        elif shu == "nashi" and len(a) == 1:
            p = soft(a[0])
            with P.JOU:
                k = _k()
                k["nashi"][p["id"]] = M.ima()
                P._k("rireki.json", k)
            print(f"{p['na']}：載せる物は無し、と控えました")
        elif shu == "miru" and len(a) < 2:
            for p in [soft(a[0])] if a else [p for p in P.hyou() if not p.get("renshuu")]:
                print(p["na"] + "".join(f"\n  {x['no']:>4} 番  {x['hi']}  {x['bun']}" + "".join(f"［案 {n['n']} 番］" for n in x["an"]) for x in iki(p["id"])))
        elif shu in ("naosu", "kesu") and len(a) == (3 if shu == "naosu" else 2) and a[1].isdigit():
            p = soft(a[0])
            b = bun_miru(a[2]) if shu == "naosu" else ""
            with P.JOU:
                k = _k()
                x = next((x for x in iki(p["id"], k) if x["no"] == int(a[1])), None)
                if not x:
                    raise ValueError(f"{p['na']}に {a[1]} 番の行はありません")
                x.update({"kesu": M.ima()} if shu == "kesu" else {"mae": x.get("mae", []) + [x["bun"]], "bun": b})
                P._k("rireki.json", k)
            print(f"{p['na']} {a[1]} 番を" + ("消しました" if shu == "kesu" else f"直しました：{b}"))
        else:
            print(__doc__)
            return 2
    except (ValueError, RuntimeError) as e:
        print("止めました：" + str(e))
        return 1
    return 0


if __name__ == "__main__":
    import os
    args = sys.argv[1:]
    sys.argv[1:] = [os.environ["KAI_NAISHO"]] if os.environ.get("KAI_NAISHO") else []
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import mon
    mon.pj_tsunagu()
    tsunagu(mon)
    sys.exit(main(args))
