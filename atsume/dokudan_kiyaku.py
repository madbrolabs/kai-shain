"""独壇場の Google Play に出す頁2つ（子どもの安全の決まり・個人の情報の扱い）を、公式の住所に置く係（2026-11-29 主任の頼み）。
使い方: python -I -X utf8 atsume/dokudan_kiyaku.py
  - 言葉は独壇場の正本 C:/cl/haishin/static/anzen.json・privacy.json を一字も変えずに docs/dokudan/static/ へ写す（このスクリプトが写す）。
  - 頁の作り（言葉の紙を読んで並べる）は正本 static/anzen.html・privacy.html と同じ。見た目だけ公式サイト（seihin.css）の型。
  - 住所：https://kailab.co.jp/dokudan/anzen/ ・ /dokudan/privacy/（英語は ?lang=en。無い時はブラウザの言葉、合わなければ en＝正本と同じ）。
  - 消すボタンの先は KESU_URL＝独壇場のマイページ。縁ything のアカウントの消し方の頁（/enything/kesu/）もここで作る（ENYTHING_KESU）。②のボタンの先（縁ything の消す頁）は公開の住所が届くまで準備中（ENYTHING_KESU_BUTTON）。
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "dokudan"
SEIHON = Path(r"C:\cl\haishin\static")

KESU_URL = "https://dokudan.kailab.co.jp/#account"   # 独壇場のマイページ（2026-12-25 独立）

STYLE = """
.dk-top{background:#0d2843;color:#fff}
.dk-top nav{padding:12px 0}
.dk-top nav a.logo{border:0;padding:0;backdrop-filter:none}
#dk .w2{max-width:720px;margin:0 auto;padding:22px 16px 48px}
#dk .lang{float:right;font-size:15px;color:var(--acc);font-weight:700;text-decoration:none;border:1px solid var(--acc);border-radius:99px;padding:1px 12px;margin:4px 0 0 10px}
#dk .hd{display:flex;align-items:center;gap:12px;margin:6px 0 4px}
#dk .hd img{width:52px;height:52px;border-radius:12px;flex:none}
#dk h1{font-size:25px;margin:0;line-height:1.35}
#dk .ban{color:var(--sub);font-size:14px;margin:6px 0 12px}
#dk .mae{margin:0 0 14px}
#dk section{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px 18px;margin:12px 0;scroll-margin-top:12px}
#dk h2{font-size:19px;margin:0 0 6px;color:var(--acc);letter-spacing:0}
#dk h3{font-size:17px;margin:14px 0 2px}
#dk ul,#dk ol{margin:0;padding-inline-start:1.4em}
#dk li{margin:6px 0;overflow-wrap:anywhere}
#dk #zero,#dk #kesu{border:2px solid #c2410c}
#dk .pp{display:block;text-align:center;color:var(--acc);font-weight:700;margin:18px 0 0}
#dk .kesu{display:block;text-align:center;background:var(--card);border:2px solid #c2410c;color:#c2410c;border-radius:14px;padding:14px;font-weight:700;text-decoration:none;margin:18px 0 0}
#dk #kesu .kesu{margin:16px 0 2px}
#dk .modoru{display:block;text-align:center;color:var(--sub);margin:16px 0 0}
#dk footer{max-width:720px;margin:0 auto;padding:0 16px 32px;color:var(--sub);font-size:13px;text-align:center}
@media (prefers-color-scheme:dark){#dk #zero,#dk #kesu,#dk .kesu{border-color:#ff8a65}#dk .kesu{color:#ff8a65}}
"""

ATAMA = """<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}｜独壇場 DOKUDAN</title>
<!-- このファイルは atsume/dokudan_kiyaku.py が作った物。手で直さない。言葉は static/{name}.json（独壇場の正本 C:/cl/haishin/static/{name}.json の写し・一字も変えない）。 -->
<link rel="icon" href="../static/ikon_192.png">
<link rel="stylesheet" href="../../seihin.css">
<style>{style}</style>
</head>
<body id="dk">
<header class="dk-top"><div class="w"><nav><a class="logo" href="../../" title="KAI Lab"><img src="../../img/kai_logo_shiro_s.png" alt="KAI"></a><span class="sp"></span><a id="home" href="../../">KAI Lab</a></nav></div></header>
<main class="w2">
  <a class="lang" id="lg" href="#"></a>
  <div class="hd"><img id="ic" src="../static/ikon_192.png" alt="独"><h1 id="dai">…</h1></div>
  <p class="ban" id="ban"></p>
  <p class="mae" id="mae"></p>
  <div id="naka"></div>
"""

SHIRI = """</main>
<footer>© KAI Lab Japan ／ <a href="mailto:partners@kai-lab.jp">partners@kai-lab.jp</a></footer>
<script>
(async () => {{
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({{ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }}[c]));
  const $ = (s) => document.querySelector(s);
  const all = await fetch('../static/{name}.json?v={v}', {{ cache: 'no-store' }}).then((r) => r.json());
  const q = new URLSearchParams(location.search);
  const want = (q.get('lang') || (navigator.language || 'en')).split('-')[0];
  const lang = all[want] ? want : 'en';
  const d = all[lang];
  document.documentElement.lang = lang;
  document.title = d.title + '｜独壇場 DOKUDAN';
  $('#home').textContent = lang === 'ja' ? '← KAI Lab トップへ' : '← KAI Lab';
  $('#dai').textContent = d.title;
  $('#ban').textContent = d.ban;
  $('#mae').textContent = d.mae;
  /* 部品ごとの行は {{a, t}} の形。会社のサイトでは全部出す */
  d.sections.forEach((s) => [s, ...(s.bu || [])].forEach((x) => {{ ['li', 'ol'].forEach((k) => {{ if (x[k]) x[k] = x[k].map((y) => y.t || y); }}); }}));
  const ul = (a) => (a && a.length ? `<ul>${{a.map((x) => `<li>${{esc(x)}}</li>`).join('')}}</ul>` : '');
  const ol = (a) => `<ol>${{a.map((x) => `<li>${{esc(x)}}</li>`).join('')}}</ol>`;
  $('#naka').innerHTML = d.sections.map((s) => `<section${{s.id ? ` id="${{esc(s.id)}}"` : ''}}><h2>${{esc(s.h)}}</h2>${{ul(s.li)}}${{(s.bu || []).map((b) => `<h3>${{esc(b.h)}}</h3>${{b.ol ? ol(b.ol) : ul(b.li)}}`).join('')}}</section>`).join('');
{naka_js}
  if (location.hash.length > 1) {{ const t = document.getElementById(location.hash.slice(1)); if (t) t.scrollIntoView(); }}
  const other = Object.keys(all).filter((k) => k !== lang);
  if (other.length) {{ $('#lg').textContent = all[other[0]].lang; $('#lg').href = '?lang=' + other[0]; }}
  document.body.dataset.yometa = '1';
}})();
</script>
</body>
</html>
"""

PAGES = {
    "anzen": {
        "title": "Child Safety Standards", "v": "2",
        "shita": '  <a class="pp" id="pp" href="../privacy/"></a>\n  <a class="modoru" href="../../beta/#dokudan">独壇場 DOKUDAN</a>\n',
        "naka_js": "  $('#pp').textContent = d.privacy;\n  $('#pp').href = '../privacy/?lang=' + lang;",
    },
    "privacy": {
        "title": "Privacy Policy", "v": "4",
        "shita": '  <a class="kesu" id="ks" href="#"></a>\n  <a class="modoru" id="az" href="../anzen/"></a>\n  <a class="modoru" href="../../beta/#dokudan">独壇場 DOKUDAN</a>\n',
        "naka_js": ("  const EN = %s;\n"
                    "  $('#ks').textContent = '🗑 ' + d.kesu;\n"
                    "  $('#ks').href = EN;\n"
                    "  const kesuSetsu = document.getElementById('kesu');\n"
                    "  if (kesuSetsu) kesuSetsu.appendChild($('#ks'));\n"
                    "  $('#az').textContent = '🛡 ' + d.anzen;\n"
                    "  $('#az').href = '../anzen/?lang=' + lang;"),
    },
}


# 縁ything のアカウントの消し方（https://kailab.co.jp/enything/kesu/）。文は縁ything主任の文（主任経由 2026-11-29）。
ENYTHING_KESU_BUTTON = None   # 縁ything の消す頁の公開の住所（KAGOYA・末尾 / まで）。届くまで None＝②は準備中。galleria・ts.net は入れない。
ENYTHING_KESU = {
    "ja": {"title": "縁ything のアカウントの消し方", "ban": "KAI Lab Japan ／ 2026年11月29日",
           "mae": "縁ything（エニシ）のアカウントは、次のどれかで消せます。",
           "s": [["① アプリの中で消す", "プロフィールの一番下の『🗑 アカウントを消す』を押す"],
                 ["② この頁のボタンから消す", "下のボタンから、縁ything の消す頁を開きます。"],
                 ["③ メールで頼む", "{m} へ「アカウントを消したい」とメールしてください。7日以内に消します。", "消える物：名前・やりとり・声・写真", "残る物：安全のため、通報の記録だけは残します（名前や番号は伏せています）。データ協力ですでに渡したデータは戻せません。"]],
           "btn": "🗑 アカウントを消す", "junbi": "準備中・近日ひらきます", "subject": "アカウントを消したい", "lang": "日本語", "home": "← KAI Lab トップへ"},
    "en": {"title": "How to delete your Enything account", "ban": "KAI Lab Japan / November 29, 2026",
           "mae": "You can delete your Enything account in any of these ways.",
           "s": [["① Delete in the app", "Profile → \"Delete account\""],
                 ["② Delete from this page", "Open Enything's deletion page with the button below."],
                 ["③ Ask by email", "Email {m} with \"Delete my account\". We delete it within 7 days.", "What is deleted: your name, messages, voice and photos.", "Kept: for safety, only report records are kept (names and numbers are hidden). Data already shared through Data Cooperation cannot be returned."]],
           "btn": "🗑 Delete account", "junbi": "Coming soon", "subject": "Delete my account", "lang": "English", "home": "← KAI Lab"},
}

ENYTHING_JS = r"""(() => {
  const all = X.M;
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const $ = (s) => document.querySelector(s);
  const q = new URLSearchParams(location.search);
  const want = (q.get('lang') || (navigator.language || 'en')).split('-')[0];
  const lang = all[want] ? want : 'en';
  const d = all[lang], ma = 'partners@kai-lab.jp';
  document.documentElement.lang = lang;
  document.title = d.title + '｜KAI Lab';
  $('#home').textContent = d.home;
  $('#dai').textContent = d.title;
  $('#ban').textContent = d.ban;
  $('#mae').textContent = d.mae;
  const m = `<a class="m" href="mailto:${ma}?subject=${encodeURIComponent(d.subject)}">${ma}</a>`;
  $('#naka').innerHTML = d.s.map((s, i) => {
    let h = `<section id="k${i + 1}"><h2>${esc(s[0])}</h2><ul>` + s.slice(1).map((x) => `<li>${esc(x).replace('{m}', m)}</li>`).join('') + '</ul>';
    if (i === 1) h += X.B ? `<a class="kesu" href="${esc(X.B)}kesu?lang=${lang}">${esc(d.btn)}</a>` : `<span class="junbi">${esc(d.btn)}（${esc(d.junbi)}）</span>`;
    return h + '</section>';
  }).join('');
  const other = Object.keys(all).filter((k) => k !== lang);
  $('#lg').textContent = all[other[0]].lang; $('#lg').href = '?lang=' + other[0];
  document.body.dataset.yometa = '1';
})();"""


def enything_kesu():
    if ENYTHING_KESU_BUTTON and ("ts.net" in ENYTHING_KESU_BUTTON or "galleria" in ENYTHING_KESU_BUTTON):
        sys.exit("ENYTHING_KESU_BUTTON に社長の PC の住所は入れない")
    data = json.dumps({"M": ENYTHING_KESU, "B": ENYTHING_KESU_BUTTON}, ensure_ascii=False)
    page = f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{ENYTHING_KESU["ja"]["title"]}｜KAI Lab</title>
<!-- このファイルは atsume/dokudan_kiyaku.py が作った物。手で直さない。英語は ?lang=en（無い時はブラウザの言葉、合わなければ en）。 -->
<link rel="icon" href="../../img/kai_logo_s.png">
<link rel="stylesheet" href="../../seihin.css">
<style>{STYLE}
#dk .junbi{{display:block;text-align:center;border:2px dashed var(--line);color:var(--sub);border-radius:14px;padding:12px;font-weight:700;margin:12px 0 2px}}
#dk section a.m{{color:var(--acc);font-weight:700;overflow-wrap:anywhere}}
#dk #k2 .kesu{{margin:12px 0 2px}}
</style>
</head>
<body id="dk">
<header class="dk-top"><div class="w"><nav><a class="logo" href="../../" title="KAI Lab"><img src="../../img/kai_logo_shiro_s.png" alt="KAI"></a><span class="sp"></span><a id="home" href="../../">KAI Lab</a></nav></div></header>
<main class="w2">
  <a class="lang" id="lg" href="#"></a>
  <h1 id="dai">…</h1>
  <p class="ban" id="ban"></p>
  <p class="mae" id="mae"></p>
  <div id="naka"></div>
</main>
<footer>© KAI Lab Japan ／ <a href="mailto:partners@kai-lab.jp">partners@kai-lab.jp</a></footer>
<script>
const X = {data};
{ENYTHING_JS}
</script>
</body>
</html>
"""
    out = ROOT / "docs" / "enything" / "kesu" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    b = page.replace("\n", "\r\n").encode("utf-8")
    if not out.exists() or out.read_bytes() != b:
        out.write_bytes(b)
        print("書いた", out.relative_to(ROOT))


def main(dake=None):
    enything_kesu()
    (OUT / "static").mkdir(parents=True, exist_ok=True)
    for f in ("anzen.json", "privacy.json", "ikon_192.png"):
        shutil.copyfile(SEIHON / f, OUT / "static" / f)
    for name, P in PAGES.items():
        if dake and name not in dake:
            continue
        naka_js = P["naka_js"]
        if name == "privacy":
            if "__" in KESU_URL:
                sys.exit("KESU_URL がまだ決まっていない（privacy は作らない）")
            naka_js = naka_js % repr(KESU_URL)
        page = (ATAMA.format(title=P["title"], name=name, style=STYLE) + P["shita"]
                + SHIRI.format(name=name, v=P["v"], naka_js=naka_js))
        out = OUT / name / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        data = page.replace("\n", "\r\n").encode("utf-8")
        if not out.exists() or out.read_bytes() != data:
            out.write_bytes(data)
            print("書いた", out.relative_to(ROOT))


if __name__ == "__main__":
    main(sys.argv[1:] or None)
