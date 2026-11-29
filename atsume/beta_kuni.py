"""ベータテスト参加の頁の外国語版を作る係（2026-11-29 社長「外国人も入るようにな。外国のページも作るんだぞ。」）。
使い方: python -I -X utf8 atsume/beta_kuni.py
  - atsume/beta_kotoba/<言葉>.json の文から docs/<言葉>/beta/index.html を作る（手で直さない。直す時は json を直して作り直す）。
  - 日本語版 docs/beta/index.html には、印 <!--gengo_*--> の間だけ書き込む（言葉の切り替え・日本語以外のブラウザに出す帯）。
  - 見た目（<style>）は日本語版の物をそのまま使う＝日本語版の見た目を直せば、作り直すだけで全部の言葉に移る。
参加のリンク：下の APPS だけを正とする。まだ開いていない物は open=False（準備中の札・リンクを出さない）。
  主任から「通った」と届いたら open=True にして作り直す（日本語版の参加ボタンは手で直す）。
メールの登録（2026-11-29 社長「ベータテスター登録メールアドレスはこちら　みたいなのでいいじゃね」）：
  - 各頁の特典の下と各アプリの節に、メール1つで登録できる欄を出す（日本語版も同じ部品・印 <!--touroku*--> の間）。
  - 文は beta_kotoba/<言葉>.json の "touroku"（日本語は ja.json）。受け口＝UKETSUKE_URL（KAI Lab の Google の Apps Script）。
  - 確かめのメールの文は uketsuke/gas/Kotoba.js に書き出す（GAS へ置くのは C:/cl/kai_shain_private/beta_uketsuke/oku.sh）。
  - 止める頁 docs/beta/teishi/index.html も作る（確かめのメールのリンクの先）。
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
        "play": "https://play.google.com/apps/testing/jp.madbrolab.dokudan", "play_open": True,   # 2026-11-29 10:49 公開（独壇場主任）
        "group_app": "enishi",   # 集まりのボタンの名前は縁ything の物（行き先が enishi-testers なので）
        "ios": "https://testflight.apple.com/join/tHW7aBAE", "ios_open": False,   # Apple のベータ確認待ち 2026-11-29
        "thumb": "img/beta/dokudan_feature.jpg", "atama": "img/beta/dokudan_feature.jpg",
        "photos": ["img/beta/dokudan_g1.jpg", "img/beta/dokudan_g2.jpg", "img/beta/dokudan_g3.jpg"], "gamen": "gamen",
    },
}
JUN_APP = ["babel", "enishi", "kotodama", "dokudan"]

# メール登録の受け口（KAI Lab の Google アカウントの Apps Script・Webアプリ）。社長の PC が消えていても動く。
UKETSUKE_URL = "https://script.google.com/macros/s/AKfycbxDemGmkMc4uKcHaYLR9QHZP7GHcy1IEz_yUH-LypskwWq98hThxnSij5tvX0KrkuzWGA/exec"
GAS_KOTOBA = ROOT / "uketsuke" / "gas" / "Kotoba.js"

TOUROKU_CSS = """/* メールの登録の欄（atsume/beta_kuni.py が書く） */
.touroku{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px 20px;margin:18px 0 0;position:relative}
.touroku h3{margin:0 0 4px;font-size:18px;line-height:1.5}
.touroku>p{margin:0 0 12px;font-size:14.5px;color:var(--sub);line-height:1.7}
.touroku .tm{display:block;margin:0 0 12px}
.touroku .tm>span,.touroku legend{display:block;font-weight:700;font-size:14px;margin:0 0 6px;padding:0}
.touroku input[type=email]{display:block;width:100%;max-width:460px;box-sizing:border-box;font:inherit;font-size:16px;padding:11px 14px;border:1px solid var(--line);border-radius:12px;background:var(--bg);color:var(--ink)}
.touroku input[type=email]:focus{outline:2px solid var(--acc);outline-offset:1px}
.touroku fieldset{border:0;margin:0 0 12px;padding:0;min-width:0}
.touroku .chk{display:flex;flex-wrap:wrap;gap:8px}
.touroku .chk label{display:inline-flex;align-items:center;gap:7px;border:1px solid var(--line);border-radius:99px;padding:6px 14px;font-size:14.5px;line-height:1.5;cursor:pointer;background:var(--bg)}
.touroku .chk input{width:17px;height:17px;margin:0;accent-color:var(--acc);flex:none}
.touroku .chk label:has(input:checked){border-color:var(--acc);box-shadow:inset 0 0 0 1px var(--acc)}
.touroku .btn{margin:2px 0 0;border:0;font:inherit;font-size:16px;font-weight:700;cursor:pointer}
.touroku .btn[disabled]{opacity:.6;cursor:wait}
.touroku .kekka{margin:10px 0 0;font-weight:700;font-size:14.5px;line-height:1.6}
.touroku .kekka:empty{display:none}
.touroku .kekka.ok{color:var(--acc)}
.touroku .kekka.ng{color:#b3261e}
.touroku .tm-note{margin:10px 0 0;font-size:12.5px;color:var(--sub)}
.touroku .hp{position:absolute;left:-9999px;top:auto;width:1px;height:1px;overflow:hidden}
.sanka+.touroku,.tok+.touroku{margin-top:14px}
@media (prefers-color-scheme:dark){.touroku .btn{color:#0b1520}.touroku .kekka.ng{color:#ff8a80}}
/* お願いの一言とまとめて参加の箱（2026-11-29 社長「お願いするような感じで」） */
.hero-in p.tanomu{font-weight:700;margin-top:10px}
.matome{background:var(--card);border:2px solid var(--acc);border-radius:16px;padding:18px 20px;margin:18px 0 0}
.matome h3{margin:0 0 6px;font-size:18px;line-height:1.5;color:var(--acc)}
.matome p{margin:0 0 8px;font-size:15px;line-height:1.75}
.matome .nara{display:flex;flex-wrap:wrap;gap:8px;margin:4px 0 12px}
.matome .nara .btn{margin:0;padding:8px 18px;font-size:15px}
.matome .nara.g .btn{background:transparent;color:var(--acc);border:2px solid var(--acc);padding:12px 28px;font-size:17px;font-weight:700}
.matome .chui{font-size:13.5px;color:var(--sub);margin:0}
.mezasu{background:var(--card);border:1px solid var(--line);border-left:5px solid var(--navy);border-radius:16px;padding:18px 20px;margin:18px 0 0}
.mezasu h3{margin:0 0 8px;font-size:18px;line-height:1.5;color:var(--ink)}
.mezasu p{margin:0;font-size:15px;line-height:1.85}
@media (prefers-color-scheme:dark){.mezasu{border-left-color:var(--acc)}}
@media (prefers-color-scheme:dark){.matome .nara:not(.g) .btn{color:#0b1520}}"""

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


def app_p(key, t):
    """各アプリの節の登録の欄の一言（まだ開いていない物を先に）。"""
    A = APPS[key]
    if not A["play_open"]:
        return t["app_p_soon"]
    if A["ios"] and not A["ios_open"]:
        return t["app_p_ios"]
    return t["app_p_open"]


def mezasu_html(X):
    """「KAI Lab が目指していること」の段（2026-11-29 社長OK）。まとめて参加の箱のすぐ上に置く。"""
    E = lambda x: html.escape(x, quote=True)
    return f'<section class="mezasu" id="mezasu">\n<h3>{E(X["h"])}</h3>\n<p>{E(X["p"])}</p>\n</section>\n'


def matome_html(M, names, btn_tester, chui):
    """まとめて参加の箱。APPS の play_open が True の物だけ、集まりと「テスターになる」を並べる。"""
    hiraki = [k for k in JUN_APP if APPS[k]["play_open"]]
    if not hiraki:
        return ""
    E = lambda x: html.escape(x, quote=True)
    # 集まりは縁ything の物（enishi-testers）1つだけ。受付中のアプリはどれもここから参加できると各主任が確かめ済み（2026-11-29）
    gs = [(APPS["enishi"]["group"], names["enishi"])]
    groups = M["and"].join(M["g"].replace("{app}", n) for _, n in gs)
    g_btn = "".join(f'<a class="btn" href="{u}" target="_blank" rel="noopener">{E(M["gbtn"].replace("{app}", n))}</a>' for u, n in gs)
    t_btn = "".join(f'<a class="btn" href="{APPS[k]["play"]}" target="_blank" rel="noopener">{E(M["bfmt"].replace("{app}", names[k]).replace("{btn}", btn_tester))}</a>' for k in hiraki)
    return ('<section class="matome" id="matome">\n'
            f'<h3>{E(M["h"])}</h3>\n'
            f'<p>{E(M["p"].replace("{groups}", groups))}</p>\n'
            f'<div class="nara g">{g_btn}</div>\n'
            f'<p>{E(M["p2"].replace("{btn}", btn_tester))}</p>\n'
            f'<div class="nara">{t_btn}</div>\n'
            f'<p>{E(M["wake"])}</p>\n'
            f'<p class="chui">{E(chui)}</p>\n'
            '</section>')


def touroku_p(t):
    """上の登録の欄の一言。受付前のアプリ（APPS の play_open が False）の名前を自動で並べる。全部開いたら iPhone 版の話だけ。"""
    mada = [t["p_mada_app"][k] for k in JUN_APP if not APPS[k]["play_open"]]
    if not mada:
        return t["p_nashi"]
    return t["p"].replace("{mada}", t["p_mada_sep"].join(mada))


def touroku_form(t, basho, app=None):
    """メール1つで登録する欄。app を渡すとそのアプリの節の小さい欄（アプリは決まっている）。"""
    E = lambda x: html.escape(x, quote=True)
    kikai = "".join(f'<label><input type="checkbox" name="kikai" value="{k}"> {E(t[k])}</label>' for k in ("android", "iphone"))
    if app:
        h, p, apps = t["app_h"].replace("{app}", t["app"][app]), app_p(app, t), ""
    else:
        h, p = t["h"], touroku_p(t)
        apps = (f'<fieldset><legend>{E(t["apps_label"])}</legend><div class="chk">'
                + "".join(f'<label><input type="checkbox" name="app" value="{k}"> {E(t["app"][k])}</label>' for k in JUN_APP)
                + "</div></fieldset>\n")
    da = f' data-app="{app}"' if app else ""
    fid = f"touroku-{app}" if app else "touroku"
    return (f'<form class="touroku" id="{fid}" data-basho="{basho}"{da} novalidate>\n'
            f'<h3>{E(h)}</h3>\n<p>{E(p)}</p>\n'
            f'<label class="tm"><span>{E(t["mail_label"])}</span><input type="email" name="mail" autocomplete="email" inputmode="email" maxlength="254" placeholder="{E(t["mail_ph"])}" required></label>\n'
            + apps +
            f'<fieldset><legend>{E(t["kikai_label"])}</legend><div class="chk">{kikai}</div></fieldset>\n'
            '<div class="hp" aria-hidden="true"><label>Website <input type="text" name="hp" tabindex="-1" autocomplete="off"></label></div>\n'
            f'<button class="btn" type="submit">{E(t["btn"])}</button>\n'
            '<p class="kekka" role="status" aria-live="polite"></p>\n'
            f'<p class="tm-note">{E(t["note"])}</p>\n</form>')


def touroku_js(t, l):
    """登録の欄を動かす（受け口へ text/plain で送る＝前問い合わせなし）。"""
    M = {k: t[k] for k in ("okuri", "ok_shin", "ok_mata", "err_mail", "err_app", "err_kikai", "err", "err_many")}
    js = """(function(){var U=%s,L=%s,M=%s,t0=Date.now(),cid="";
try{cid=localStorage.getItem("kai_beta_cid")||"";if(!cid){cid=Math.random().toString(36).slice(2)+Date.now().toString(36);localStorage.setItem("kai_beta_cid",cid)}}catch(e){}
function ck(f,n){return Array.prototype.map.call(f.querySelectorAll("input[name="+n+"]:checked"),function(x){return x.value})}
Array.prototype.forEach.call(document.querySelectorAll("form.touroku"),function(f){
var o=f.querySelector(".kekka"),b=f.querySelector("button[type=submit]");
function say(k,c){o.textContent=M[k];o.className="kekka"+(c?" "+c:"")}
f.addEventListener("submit",function(ev){ev.preventDefault();if(b.disabled)return;
var mail=f.mail.value.trim(),apps=f.getAttribute("data-app")?[f.getAttribute("data-app")]:ck(f,"app"),kikai=ck(f,"kikai");
if(!/^[^\\s@]+@[^\\s@]+\\.[^\\s@]{2,}$/.test(mail)){say("err_mail","ng");f.mail.focus();return}
if(!apps.length){say("err_app","ng");return}
if(!kikai.length){say("err_kikai","ng");return}
b.disabled=true;say("okuri");
fetch(U,{method:"POST",body:JSON.stringify({a:"touroku",mail:mail,apps:apps,kikai:kikai,l:L,basho:f.getAttribute("data-basho"),hp:f.hp.value,t:Date.now()-t0,cid:cid})})
.then(function(r){return r.json()}).then(function(j){
if(j.ok){say(j.shin?"ok_shin":"ok_mata","ok")}
else if(j.err==="mail"){say("err_mail","ng")}else if(j.err==="app"){say("err_app","ng")}else if(j.err==="kikai"){say("err_kikai","ng")}
else if(j.err==="konzatsu"||j.err==="renda"){say("err_many","ng")}else{say("err","ng")}
}).catch(function(){say("err","ng")}).then(function(){setTimeout(function(){b.disabled=false},2500)});
});});})();""" % (json.dumps(UKETSUKE_URL), json.dumps(l), json.dumps(M, ensure_ascii=False))
    return "<script>" + js + "</script>"


def gas_kotoba(touroku):
    """確かめのメールの文を GAS 用に書き出す（uketsuke/gas/Kotoba.js）。"""
    d = {l: {"m_subject": t["m_subject"], "m_body": t["m_body"], "app": t["app"],
             "kikai": {"android": t["android"], "iphone": t["iphone"]}, "sep": t["sep"]} for l, t in touroku.items()}
    out = ("// このファイルは atsume/beta_kuni.py が atsume/beta_kotoba/*.json の \"touroku\" から作った物。手で直さない。\n"
           "var BU_KOTOBA = " + json.dumps(d, ensure_ascii=False, indent=1) + ";\n")
    out = out.replace(chr(0x2028), chr(92) + "u2028").replace(chr(0x2029), chr(92) + "u2029")
    GAS_KOTOBA.parent.mkdir(parents=True, exist_ok=True)
    data = out.encode("utf-8")
    if not GAS_KOTOBA.exists() or GAS_KOTOBA.read_bytes() != data:
        GAS_KOTOBA.write_bytes(data)
        print("書いた", GAS_KOTOBA.relative_to(ROOT))


def teishi_page(touroku, style):
    """確かめのメールの「止める」リンクの先。?t=札&l=言葉。ボタンを押して初めて止める（メールの見張りが開いただけでは止まらない）。"""
    M = {l: {k: t[k] for k in ("t_title", "t_h", "t_p", "t_btn", "t_ok", "t_err", "t_back", "okuri", "err_many")} for l, t in touroku.items()}
    fonts = {"zh": '"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans SC",system-ui,sans-serif',
             "ko": '"Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",system-ui,sans-serif',
             "en": '-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,"Noto Sans",sans-serif'}
    fonts["es"] = fonts["vi"] = fonts["en"]
    js = """(function(){var U=%s,M=%s,F=%s;
var q=new URLSearchParams(location.search),t=q.get("t")||"",l=q.get("l")||"";
if(!M[l]){l="ja";var N=navigator.languages||[navigator.language||""];for(var i=0;i<N.length;i++){var c=String(N[i]).toLowerCase().split(/[-_;]/)[0];if(M[c]){l=c;break}}}
var m=M[l];document.documentElement.lang=l;document.title=m.t_title;if(F[l])document.body.style.fontFamily=F[l];
var $=function(i){return document.getElementById(i)};
$("h").textContent=m.t_h;$("p").textContent=m.t_p;$("b").textContent=m.t_btn;$("back").textContent=m.t_back;
$("back").href=l==="ja"?"../":"../../"+l+"/beta/";
if(!/^[0-9a-f]{32}$/i.test(t)){$("p").textContent=m.t_err;$("b").hidden=true;return}
$("b").onclick=function(){var b=this;b.disabled=true;$("k").textContent=m.okuri;
fetch(U,{method:"POST",body:JSON.stringify({a:"tomeru",t:t})}).then(function(r){return r.json()}).then(function(j){
if(j.ok){$("k").textContent=m.t_ok;b.hidden=true;$("p").hidden=true}else{$("k").textContent=j.err==="konzatsu"?m.err_many:m.t_err;b.disabled=false}
}).catch(function(){$("k").textContent=m.t_err;b.disabled=false})};})();""" % (
        json.dumps(UKETSUKE_URL), json.dumps(M, ensure_ascii=False), json.dumps(fonts))
    page = f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<title>KAI Lab</title>
<link rel="icon" href="../../img/kai_logo_s.png">
<link rel="stylesheet" href="../../seihin.css">
<!-- このファイルは atsume/beta_kuni.py が作った物。手で直さない。 -->
<style>
{style}
.teishi{{max-width:560px;margin:48px auto;padding:0 16px}}
.teishi .toibox{{text-align:center}}
.teishi h1{{font-size:21px;line-height:1.5;margin:6px 0 10px}}
.teishi #k{{font-weight:700;color:var(--acc);margin:12px 0 0}}
.teishi #k:empty{{display:none}}
.teishi button.btn{{border:0;font:inherit;font-weight:700;font-size:16px;cursor:pointer}}
.teishi .logo{{display:block;margin:0 auto 18px;width:120px}}
@media (prefers-color-scheme:dark){{.teishi button.btn{{color:#0b1520}}}}
</style>
</head>
<body>
<main class="teishi">
<a href="../../"><img class="logo" src="../../img/kai_logo_s.png" alt="KAI"></a>
<div class="toibox">
<h1 id="h"></h1>
<p id="p"></p>
<button class="btn" type="button" id="b"></button>
<p id="k" role="status" aria-live="polite"></p>
</div>
<div class="owari" style="text-align:center;margin:18px 0"><a class="btn s" id="back" href="../"></a></div>
</main>
<script>{js}</script>
</body>
</html>
"""
    out = DOCS / "beta" / "teishi" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    data = page.replace("\n", "\r\n").encode("utf-8")
    if not out.exists() or out.read_bytes() != data:
        out.write_bytes(data)
        print("書いた", out.relative_to(ROOT))


def oki(s, mae, ato, naka):
    """印の間を入れ替える。無ければ False。"""
    pat = re.compile(re.escape(mae) + r".*?" + re.escape(ato), re.S)
    if not pat.search(s):
        return s, False
    return pat.sub(lambda m: mae + naka + ato, s, count=1), True


def nihongo_ni_kaku(langs, kotoba, ja_t, ja_all):
    p = DOCS / "beta" / "index.html"
    raw = p.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    s = raw.replace("\r\n", "\n")
    head = "\n" + alternates(langs) + "\n<style>\n" + GENGO_CSS + "\n" + TOUROKU_CSS + "\n</style>\n"
    # メールの登録の欄：特典の下・各アプリの節の終わり・頁の終わりの動かす係
    M = ja_all["matome"]
    for mae, ato, naka in [
            ("<!--tanomu_ue-->", "<!--/tanomu_ue-->", '<p class="tanomu">' + html.escape(ja_all["onegai_ue"]) + "</p>"),
            ("<!--matome-->", "<!--/matome-->", "\n" + mezasu_html(ja_all["mezasu"]) + matome_html(M, ja_t["p_mada_app"], M["btn"], M["chui"]) + "\n")]:
        s, ok = oki(s, mae, ato, naka)
        if not ok:
            sys.exit("日本語の頁に印が無い: " + mae)
    for mae, ato, naka, ikari, mae_ni in [("<!--touroku-->", "<!--/touroku-->", "\n" + touroku_form(ja_t, "ue") + "\n", None, None)] + [
            (f"<!--touroku_{k}-->", f"<!--/touroku_{k}-->", "\n" + touroku_form(ja_t, k, k) + "\n", None, k) for k in JUN_APP] + [
            ("<!--touroku_js-->", "<!--/touroku_js-->", touroku_js(ja_t, "ja"), "</body>", None)]:
        s, ok = oki(s, mae, ato, naka)
        if ok:
            continue
        blk = mae + naka + ato
        if ikari == "</body>":
            s = s.replace(ikari, blk + "\n" + ikari, 1)
        elif mae_ni:   # そのアプリの節の </section> の前
            i = s.index(f'<section class="app" id="{mae_ni}">')
            j = s.index("\n</section>", i)
            s = s[:j] + "\n" + blk + s[j:]
        else:   # 特典の後の一言の後
            i = s.index('<p class="tokuten-ato">')
            j = s.index("</p>", i) + len("</p>")
            s = s[:j] + "\n" + blk + s[j:]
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
    t = T["touroku"]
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
            steps = [f'<li><b>{e(J["s1_b"])}</b><span>{e(J["s1_span"])}</span><a class="btn" href="{A["group"]}" target="_blank" rel="noopener">{e(J["btn_group"].replace("{app}", T["apps"][A.get("group_app", key)]["short"]))}</a></li>',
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
{touroku_form(t, key, key)}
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
{TOUROKU_CSS}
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
<p class="tanomu">{e(T["onegai_ue"])}</p>
</div>
</div>
</header>
<main class="w">

<div class="tokuten" aria-label="{e(T["perks_label"])}">
{perks}
</div>
<p class="tokuten-ato">{e(T["perks_note"])}</p>
{mezasu_html(T["mezasu"])}{matome_html(T["matome"], t["p_mada_app"], T["join"]["btn_tester"], T["join"]["chui_work"])}
{touroku_form(t, "ue")}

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
{touroku_js(t, l)}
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
    if "__" in UKETSUKE_URL:
        sys.exit("UKETSUKE_URL がまだ入っていない")
    touroku = {l: json.loads((KOTOBA / f"{l}.json").read_text(encoding="utf-8"))["touroku"] for l in langs}
    for l in langs:
        if l != "ja":
            tsukuru(l, kotoba[l], langs, style)
    nihongo_ni_kaku(langs, kotoba, touroku["ja"], json.loads((KOTOBA / "ja.json").read_text(encoding="utf-8")))
    gas_kotoba(touroku)
    teishi_page(touroku, style)
    print("言葉:", " ".join(langs))


if __name__ == "__main__":
    main()
