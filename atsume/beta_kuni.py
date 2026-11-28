"""ベータテスト参加の頁の外国語版を作る係（2026-11-29 社長「外国人も入るようにな。外国のページも作るんだぞ。」）。
使い方: python -I -X utf8 atsume/beta_kuni.py
  - atsume/beta_kotoba/<言葉>.json の文から docs/<言葉>/beta/index.html を作る（手で直さない。直す時は json を直して作り直す）。
  - 日本語版 docs/beta/index.html には、印 <!--gengo_*--> の間だけ書き込む（言葉の切り替え・日本語以外のブラウザに出す帯）。
  - 見た目（<style>）は日本語版の物をそのまま使う＝日本語版の見た目を直せば、作り直すだけで全部の言葉に移る。
参加のリンク：下の APPS だけを正とする。まだ開いていない物は open=False（準備中の札・リンクを出さない）。
  主任から「通った」と届いたら open=True にして作り直す（日本語版の参加ボタンは手で直す）。
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
KOTOBA = Path(__file__).resolve().parent / "beta_kotoba"
SITE = "https://kailab.co.jp/"

# 並べる順（切り替えの帯もこの順）。日本語は手書きの頁。
JUNBAN = ["ja", "en", "zh", "ko", "es", "vi"]
NAMAE = {"ja": "日本語", "en": "English", "zh": "简体中文", "ko": "한국어", "es": "Español", "vi": "Tiếng Việt"}

# 参加のリンク（各アプリの主任から届いて開いて確かめた物だけ）
APPS = {
    "babel": {
        "group": "https://groups.google.com/g/babel-testers",
        "play": "https://play.google.com/apps/testing/jp.madbro.ribaberu", "play_open": True,
        "ios": "https://testflight.apple.com/join/3MZ5USfk", "ios_open": False,   # Apple のベータ審査待ち（2026-11-29）
        "thumb": "img/p/tsuuyaku_1.jpg",
        "photos": ["img/beta/babel_g1.jpg", "img/beta/babel_g2.jpg", "img/beta/babel_g3.jpg"], "gamen": "gamen",
    },
    "enishi": {
        "group": "https://groups.google.com/g/enishi-testers",
        "play": "https://play.google.com/apps/testing/jp.madbrolab.enything", "play_open": True,
        "ios": "https://testflight.apple.com/join/N6RkBEV5", "ios_open": False,   # アップルの確認待ち（2026-11-29）
        "thumb": "img/beta/enishi_1.jpg",
        "photos": ["img/beta/enishi_g1.jpg", "img/beta/enishi_g2.jpg", "img/beta/enishi_g3.jpg"], "gamen": "gamen",
    },
    "kotodama": {
        "group": "https://groups.google.com/g/enishi-testers",   # 言霊は enishi/babel の集まりで通る（主任 2026-11-29）
        "play": "https://play.google.com/apps/testing/jp.madbro.rokuon", "play_open": False,   # 審査待ち（2026-11-29）
        "ios": "https://testflight.apple.com/join/b6f8wJzv", "ios_open": False,   # 審査待ち（2026-11-29）
        "thumb": "img/beta/kotodama_1.jpg",
        "photos": ["img/beta/kotodama_g1.jpg", "img/beta/kotodama_g2.jpg"], "gamen": "gamen hiroi",
    },
    "dokudan": {
        "group": "https://groups.google.com/g/enishi-testers",   # 言霊・独壇場は enishi/babel の集まりで通る（主任 2026-11-29）
        "play": "https://play.google.com/apps/testing/jp.madbrolab.dokudan", "play_open": False,   # 審査待ち（2026-11-29）
        "ios": None, "ios_open": False,
        "thumb": "img/beta/dokudan_feature.jpg", "atama": "img/beta/dokudan_feature.jpg",
        "photos": ["img/beta/dokudan_g1.jpg", "img/beta/dokudan_g2.jpg", "img/beta/dokudan_g3.jpg"], "gamen": "gamen",
    },
}
JUN_APP = ["babel", "enishi", "kotodama", "dokudan"]

GENGO_CSS = """/* 言葉の切り替え（atsume/beta_kuni.py が書く） */
.gengo{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:6px;padding:12px 0 0;font-size:12.5px;line-height:1.7}
.gengo a{color:#fff;text-decoration:none;border:1px solid rgba(255,255,255,.4);border-radius:99px;padding:1px 11px}
.gengo a:hover{background:rgba(255,255,255,.14)}
.gengo a[aria-current]{background:#fff;color:#0d2843;border-color:#fff;font-weight:700}
#gengo-obi{background:#0d2843;color:#fff;font-size:15px;line-height:1.5}
#gengo-obi .w{display:flex;align-items:center;gap:10px;padding-top:9px;padding-bottom:9px}
#gengo-obi a{color:#fff;font-weight:700;flex:1;text-decoration:underline;text-underline-offset:3px}
#gengo-obi button{flex:none;background:none;border:1px solid rgba(255,255,255,.55);color:#fff;border-radius:99px;width:34px;height:34px;font-size:18px;line-height:1;cursor:pointer}
/* 日本の PC の system-ui（日本語の字）ではベトナム語の印が崩れるので、ラテン文字の言葉は欧文の字で */
.gengo a[lang=en],.gengo a[lang=es],.gengo a[lang=vi],#gengo-obi[lang=en],#gengo-obi[lang=es],#gengo-obi[lang=vi]{font-family:-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,"Noto Sans",sans-serif}"""


def aru_kotoba():
    """json がある言葉だけ（並べる順に）。"""
    return [l for l in JUNBAN if l == "ja" or (KOTOBA / f"{l}.json").exists()]


def href_of(l, kara):
    """kara（今いる頁の言葉）から l の頁への相対の住所。"""
    up = "../" if kara == "ja" else "../../"
    return up + ("beta/" if l == "ja" else f"{l}/beta/")


def gengo_bar(kara, langs, label):
    a = []
    for l in langs:
        cur = ' aria-current="page"' if l == kara else ""
        a.append(f'<a href="{href_of(l, kara)}" lang="{l}" hreflang="{l}"{cur}>{NAMAE[l]}</a>')
    return f'<div class="gengo" aria-label="{html.escape(label)}">' + "".join(a) + "</div>"


def alternates(langs):
    out = [f'<link rel="alternate" hreflang="{l}" href="{SITE}{"beta/" if l == "ja" else l + "/beta/"}">' for l in langs]
    out.append(f'<link rel="alternate" hreflang="x-default" href="{SITE}beta/">')
    return "\n".join(out)


def obi(langs, kotoba):
    """日本語版の一番上の帯：ブラウザの言葉が日本語でない時だけ、合う言葉の版を勧める。勝手に飛ばさない・閉じられる。"""
    msgs = {l: {"t": kotoba[l]["obi"], "c": kotoba[l]["obi_close"], "h": href_of(l, "ja")} for l in langs if l != "ja"}
    js = """(function(){var M=%s,K="kai_beta_gengo_obi";
try{if(localStorage.getItem(K)==="0")return}catch(e){}
var L=(navigator.languages&&navigator.languages.length?navigator.languages:[navigator.language||""]),p=null;
for(var i=0;i<L.length;i++){var b=String(L[i]||"").toLowerCase().split(/[-_;]/)[0];if(b==="ja")return;if(M[b]){p=b;break}}
if(!p){if(!L[0])return;p="en"}
var o=document.getElementById("gengo-obi"),a=o.querySelector("a"),x=o.querySelector("button"),m=M[p];
a.textContent=m.t;a.href=m.h+location.hash;a.lang=p;x.setAttribute("aria-label",m.c);x.title=m.c;o.lang=p;o.hidden=false;
x.onclick=function(){o.hidden=true;try{localStorage.setItem(K,"0")}catch(e){}};})();""" % json.dumps(msgs, ensure_ascii=False)
    return ('<div id="gengo-obi" hidden><div class="w"><a href="../en/beta/">English version →</a>'
            '<button type="button" aria-label="Close">×</button></div></div>\n<script>' + js + "</script>")


def oki(s, mae, ato, naka):
    """印の間を入れ替える。無ければ False。"""
    pat = re.compile(re.escape(mae) + r".*?" + re.escape(ato), re.S)
    if not pat.search(s):
        return s, False
    return pat.sub(lambda m: mae + naka + ato, s, count=1), True


def nihongo_ni_kaku(langs, kotoba):
    p = DOCS / "beta" / "index.html"
    raw = p.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    s = raw.replace("\r\n", "\n")
    head = "\n" + alternates(langs) + "\n<style>\n" + GENGO_CSS + "\n</style>\n"
    bar = gengo_bar("ja", langs, "言葉を選ぶ")
    ob = "\n" + obi(langs, kotoba) + "\n"
    for mae, ato, naka, ikari in [
        ("<!--gengo_head-->", "<!--/gengo_head-->", head, "</head>"),
        ("<!--gengo-->", "<!--/gengo-->", bar, None),
        ("<!--gengo_obi-->", "<!--/gengo_obi-->", ob, "<body>"),
    ]:
        s, ok = oki(s, mae, ato, naka)
        if ok:
            continue
        if mae == "<!--gengo_head-->":
            s = s.replace(ikari, mae + naka + ato + "\n" + ikari, 1)
        elif mae == "<!--gengo_obi-->":
            s = s.replace(ikari, ikari + "\n" + mae + naka + ato, 1)
        else:   # 頭の絵の中、nav の前
            i = s.index('<header class="hero"')
            j = s.index('<div class="w">', i) + len('<div class="w">')
            s = s[:j] + "\n" + mae + naka + ato + s[j:]
    out = s.replace("\n", nl)
    if out != raw:
        p.write_bytes(out.encode("utf-8"))
        print("書いた", p.relative_to(ROOT))


def e(s):
    return html.escape(s, quote=True)


def R(s):
    """文の中の {R}（頁の根）を外国語版の頁からの住所に。"""
    return s.replace("{R}", "../../")


def tsukuru(l, T, langs, style):
    a_html = []
    for key in JUN_APP:
        A, C = APPS[key], T["apps"][key]
        tags = []
        if A["play_open"]:
            tags.append(("ok", T["tag_android_open"]))
        else:
            tags.append(("jb", T["tag_join_soon"]))
        if A["ios_open"]:
            tags.append(("ok", T["tag_ios_open"]))
        else:
            tags.append(("jb", C.get("tag_ios") or T["tag_ios_soon"]))
        tg = "".join(f'<span class="fu {c}">{e(t)}</span>' for c, t in tags)
        figs = "".join(
            f'<figure><img src="../../{src}" alt="{e(alt)}" loading="lazy"><figcaption><b>{e(b)}</b>{e(sub)}</figcaption></figure>'
            for src, (alt, b, sub) in zip(A["photos"], C["photos"]))
        atama = f'<div class="atama"><img src="../../{A["atama"]}" alt="{e(C["atama_alt"])}" loading="lazy"></div>\n' if A.get("atama") else ""
        if C["handy"] and isinstance(C["handy"][0], list):
            handy = '<ul class="hito ben">\n' + "\n".join(f"<li><b>{e(b)}</b><span>{e(sp)}</span></li>" for b, sp in C["handy"]) + "\n</ul>"
        else:
            handy = '<ul class="hito">\n' + "\n".join(f"<li>{e(t)}</li>" for t in C["handy"]) + "\n</ul>"
        tok = ""
        if C.get("tok"):
            ps = "".join(f"<p>{e(x)}</p>" for x in C["tok"]["p"])
            if C["tok"].get("chui"):
                ps += f'<p class="chui">{e(C["tok"]["chui"])}</p>'
            tok = f'<div class="tok"><b>{e(C["tok"]["b"])}</b>{ps}</div>\n'
        if A["play_open"]:
            J = T["join"]
            steps = [f'<li><b>{e(J["s1_b"])}</b><span>{e(J["s1_span"])}</span><a class="btn" href="{A["group"]}" target="_blank" rel="noopener">{e(J["btn_group"].replace("{app}", C["short"]))}</a></li>',
                     f'<li><b>{e(J["s2_b"])}</b><span>{e(J["s2_span"])}</span><a class="btn" href="{A["play"]}" target="_blank" rel="noopener">{e(J["btn_tester"])}</a></li>']
            if A["ios_open"]:
                steps.append(f'<li><b>{e(J["s3_b"])}</b><span>{e(J["s3_span"])}</span><a class="btn" href="{A["ios"]}" target="_blank" rel="noopener">{e(J["btn_ios"])}</a></li>')
            chui = e(J["chui_work"]) + ("<br>" + R(C["join_note"]) if C.get("join_note") else "")
            join = (f'<div class="sanka">\n<details>\n<summary>{e(J["summary"].replace("{app}", C["short"]))}</summary>\n<div class="te">\n<ol>\n'
                    + "\n".join(steps) + f'\n</ol>\n<p class="chui">{chui}</p>\n</div>\n</details>\n</div>')
        else:
            join = f'<div class="sanka"><div class="mada"><span class="fu jb">{e(T["mada_tag"])}</span><p>{e(T["mada_p"])}</p></div></div>'
        a_html.append(f"""<section class="app" id="{key}">
<h2><small>{e(C["small"])}</small>{e(C["name"])}</h2>
<div class="yoko">{tg}</div>
<p class="hitokoto">{C["hitokoto"]}</p>
{atama}<div class="shashin {A["gamen"]}">
{figs}
</div>
<h3>{e(T["handy_h"])}</h3>
{handy}
<p class="onegai"><b>{e(T["ask_label"])}</b>{e(C["ask"])}</p>
{tok}{join}
</section>""")

    cards = "\n".join(
        f'<a href="#{k}"><img src="../../{APPS[k]["thumb"]}" alt="" loading="lazy"><div class="u"><div>'
        f'<span class="fu {"ok" if APPS[k]["play_open"] else "jb"}">{e(T["fu_open"] if APPS[k]["play_open"] else T["fu_soon"])}</span></div>'
        f'<b>{e(T["apps"][k]["name"])}</b><small>{e(T["apps"][k]["card"])}</small><span class="yaji">{e(T["see"])}</span></div></a>'
        for k in JUN_APP)
    perks = "\n".join(f"<div><i>{i}</i><b>{e(b)}</b><span>{e(sp)}</span></div>" for i, (b, sp) in enumerate(T["perks"], 1))
    H = T["how"]
    how = (f'<section class="app" id="join">\n<h2><small>{e(H["small"])}</small>{e(H["h"])}</h2>\n'
           f'<div class="toibox">\n<h3 style="margin-top:0">{e(H["android_h"])}</h3>\n<ol style="margin:0 0 14px;padding-left:1.4em">'
           + "".join(f"<li>{x}</li>" for x in H["android"]) + "</ol>\n"
           f'<h3>{e(H["ios_h"])}</h3>\n<p>{H["ios"]}</p>\n'
           + "".join(f'<p class="tokuten-ato" style="margin:8px 0 0">{x}</p>' for x in H["notes"]) + "\n</div>\n</section>")
    faq = "\n".join(f"<details><summary>{e(q)}</summary><p>{R(a)}</p></details>" for q, a in T["faq"])

    page = f"""<!doctype html>
<html lang="{T["html_lang"]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(T["title"])}</title>
<meta name="description" content="{e(T["desc"])}">
<meta property="og:title" content="{e(T["title"])}">
<meta property="og:description" content="{e(T["og_desc"])}">
<meta property="og:image" content="{SITE}img/hero.jpg">
<link rel="canonical" href="{SITE}{l}/beta/">
{alternates(langs)}
<link rel="icon" href="../../img/kai_logo_s.png">
<link rel="stylesheet" href="../../seihin.css">
<!-- このファイルは atsume/beta_kuni.py が atsume/beta_kotoba/{l}.json から作った物。手で直さない。 -->
<style>
{style}
{GENGO_CSS}
body{{font-family:{T["font"]}}}
{T.get("extra_css", "")}
</style>
</head>
<body>
<header class="hero" style="background-image:url(../../img/hero.jpg)">
<div class="w">
{gengo_bar(l, langs, T["gengo_label"])}
<nav><a class="logo" href="../../" title="{e(T["nav_logo_title"])}"><img src="../../img/kai_logo_shiro_s.png" alt="KAI"></a><span class="sp"></span><a class="toi" href="#toiawase">{e(T["nav_contact"])}</a><a href="../../" title="{e(T["nav_logo_title"])}">{e(T["nav_home"])}</a></nav>
<div class="hero-in">
<span class="tag">{e(T["tag"])}</span>
<h1>{T["h1"]}</h1>
<p>{e(T["hero_p"])}</p>
</div>
</div>
</header>
<main class="w">

<div class="tokuten" aria-label="{e(T["perks_label"])}">
{perks}
</div>
<p class="tokuten-ato">{e(T["perks_note"])}</p>

<h2><small>APPS</small>{e(T["apps_h"])}</h2>
<p class="lead">{e(T["apps_lead"])}</p>
<div class="fuda">
{cards}
</div>

{how}

{chr(10).join(a_html)}

<section class="app qa" id="shitsumon">
<h2><small>FAQ</small>{e(T["faq_h"])}</h2>
{faq}
</section>

<section id="toiawase">
<h2><small>CONTACT</small>{e(T["contact_h"])}</h2>
<div class="toibox">
<p>{e(T["contact_p"])}</p>
<p style="font-weight:700;margin:0 0 4px">KAI Lab</p>
<a class="btn" href="mailto:partners@kai-lab.jp" style="word-break:break-all;margin:0">partners@kai-lab.jp</a>
</div>
</section>

<div class="owari"><a class="btn s" href="../../">{e(T["back_home"])}</a></div>
<footer>© KAI Lab<span class="toi1">{e(T["footer_contact"])} <a href="mailto:partners@kai-lab.jp">partners@kai-lab.jp</a></span></footer>
</main>
</body>
</html>
"""
    out = DOCS / l / "beta" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    data = page.replace("\n", "\r\n").encode("utf-8")
    if not out.exists() or out.read_bytes() != data:
        out.write_bytes(data)
        print("書いた", out.relative_to(ROOT))


def main():
    langs = aru_kotoba()
    kotoba = {l: json.loads((KOTOBA / f"{l}.json").read_text(encoding="utf-8")) for l in langs if l != "ja"}
    ja = (DOCS / "beta" / "index.html").read_text(encoding="utf-8")
    style = re.search(r"<style>\n?(.*?)</style>", ja.replace("\r\n", "\n"), re.S).group(1).rstrip()
    if "gengo" in style:   # 印の中の <style> を拾わないように
        sys.exit("日本語版の最初の <style> が言葉の切り替えの物になっている")
    for l in langs:
        if l != "ja":
            tsukuru(l, kotoba[l], langs, style)
    nihongo_ni_kaku(langs, kotoba)
    print("言葉:", " ".join(langs))


if __name__ == "__main__":
    main()
