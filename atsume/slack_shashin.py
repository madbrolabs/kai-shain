"""社員ページの「Slack の入れ方」の頁の写真を撮る（公式の頁を、赤い枠と番号つきで）。
使い方: python -I -X utf8 atsume/slack_shashin.py [--miru]
  --miru … 撮らずに、頁に見えているボタン・リンクの字だけを出す（画面の言葉を記憶で書かないための確かめ）。
  - 窓を出さない headless の Chrome（音なし）。終わったら閉じて、消えたのを確かめる。
  - 撮れるのは公式のダウンロードの頁とストアの頁だけ。Slack のアプリの中の画面（ログイン・プロフィール）は人が撮る。
  - 置き場：docs/img/shain/slack/<名前>.jpg
"""
from __future__ import annotations

import asyncio
import base64
import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import aiohttp
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "img" / "shain" / "slack"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9355
UA = {
    "win": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "mac": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "android": "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36",
}
# App Store の頁は iPhone の UA だとストアのアプリへ回されて頁が開かないので、Mac の UA で幅だけスマホにする
# 名前, 住所, UA, 幅, 赤い枠 [[探し方, 値, 番号]]（text＝字がぴったりの一番小さい物）
SHOTS_ALL = [
    ("pc_win", "https://slack.com/intl/ja-jp/downloads/windows", "win", 1280, [["text", "__WIN__", 1]]),
    ("pc_mac", "https://slack.com/intl/ja-jp/downloads/mac", "mac", 1280, [["text", "__MAC__", 1]]),
    ("sp_iphone", "https://apps.apple.com/jp/app/slack/id618783545", "mac", 390, []),
    ("sp_android", "https://play.google.com/store/apps/details?id=com.Slack&hl=ja", "android", 390, [["text", "__AND__", 1]]),
]
SHOTS = [x for x in SHOTS_ALL if len(sys.argv) < 3 or x[0] in sys.argv[2:]]
WAKU_JSON = ROOT / "atsume" / "slack_waku.json"   # 枠を付けるボタンの字（--miru で見た本物の字だけを書く）

MIRU_JS = r"""JSON.stringify([].map.call(document.querySelectorAll('a,button,[role=button]'),function(e){var r=e.getBoundingClientRect();
 if(r.width<4||r.height<4||r.top>2400)return null;return (e.innerText||e.getAttribute('aria-label')||'').trim().replace(/\s+/g,' ').slice(0,60)}).filter(function(t){return t}))"""

WAKU_JS = r"""(function(list){
function chiisai(t){var best=null,ba=1e12;document.querySelectorAll('a,button,span,div,[role=button]').forEach(function(e){
 if((e.innerText||'').trim()!==t)return;var r=e.getBoundingClientRect();if(r.width<4||r.height<4)return;var a=r.width*r.height;if(a<ba){ba=a;best=e}});return best}
var miss=[],top=null;list.forEach(function(w){var e=w[0]==='css'?document.querySelector(w[1]):chiisai(w[1]);if(!e){miss.push(w[1]);return}
 if(w[0]==='text'&&e.closest){e=e.closest('a,button,[role=button]')||e}
 e.scrollIntoView({block:'center'});var r=e.getBoundingClientRect(),p=6,d=document.createElement('div');if(top===null)top=r.top+scrollY;
 d.style.cssText='position:absolute;z-index:2147483647;pointer-events:none;border:4px solid #e53935;border-radius:10px;box-sizing:border-box;'
  +'left:'+(r.left+scrollX-p)+'px;top:'+(r.top+scrollY-p)+'px;width:'+(r.width+2*p)+'px;height:'+(r.height+2*p)+'px';
 var b=document.createElement('div');b.textContent=w[2];
 b.style.cssText='position:absolute;left:-14px;top:-14px;width:28px;height:28px;border-radius:50%;background:#e53935;color:#fff;font:700 16px/28px system-ui,sans-serif;text-align:center';
 d.appendChild(b);document.body.appendChild(d)});return JSON.stringify({miss:miss,top:top})})(__LIST__)"""


async def main(miru: bool):
    OUT.mkdir(parents=True, exist_ok=True)
    waku = json.loads(WAKU_JSON.read_text(encoding="utf-8")) if WAKU_JSON.exists() else {}
    ud = tempfile.mkdtemp(prefix="slack_chrome_")
    p = subprocess.Popen([CHROME, "--headless=new", "--mute-audio", f"--remote-debugging-port={PORT}", f"--user-data-dir={ud}",
                          "--no-first-run", "--hide-scrollbars", "about:blank"],
                         creationflags=0x08000000, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    nakatta = []
    try:
        async with aiohttp.ClientSession() as s:
            tabs = None
            for _ in range(40):
                try:
                    async with s.get(f"http://127.0.0.1:{PORT}/json") as rr:
                        tabs = await rr.json()
                    break
                except Exception:
                    await asyncio.sleep(0.5)
            ws_url = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
            async with s.ws_connect(ws_url, max_msg_size=0) as ws:
                n = 0

                async def cmd(m, **pa):
                    nonlocal n
                    n += 1
                    my = n
                    await ws.send_json({"id": my, "method": m, "params": pa})
                    while True:
                        msg = json.loads((await ws.receive()).data)
                        if msg.get("id") == my:
                            return msg.get("result", {})

                async def ev(x):
                    return (await cmd("Runtime.evaluate", expression=x, returnByValue=True)).get("result", {}).get("value")

                await cmd("Network.enable")
                for name, url, ua, w, wk in SHOTS:
                    mob = w < 500
                    await cmd("Network.setUserAgentOverride", userAgent=UA[ua], acceptLanguage="ja-JP,ja")
                    await cmd("Emulation.setDeviceMetricsOverride", width=w, height=844 if mob else 800,
                              deviceScaleFactor=2 if mob else 1, mobile=mob)
                    await cmd("Network.clearBrowserCookies")
                    await cmd("Page.navigate", url=url)
                    await asyncio.sleep(7)
                    if miru:
                        print("■", name, await ev("location.href"), await ev("document.title"))
                        print("  ", json.loads(await ev(MIRU_JS) or "[]"))
                        continue
                    wk = [[a, waku.get(b, b), c] for a, b, c in wk]
                    r = json.loads(await ev(WAKU_JS.replace("__LIST__", json.dumps(wk, ensure_ascii=False))) or "{}")
                    if r.get("miss"):
                        nakatta.append(f"{name}: 枠の相手が見つからない {r['miss']}")
                    await asyncio.sleep(0.8)
                    h = 844 if mob else 800
                    y = max(0, (r.get("top") or 0) - h * 0.35)
                    clip = {"x": 0, "y": y, "width": w, "height": h * (0.75 if mob else 0.7), "scale": 1}
                    img = Image.open(io.BytesIO(base64.b64decode((await cmd("Page.captureScreenshot", format="png", clip=clip, captureBeyondViewport=True))["data"]))).convert("RGB")
                    mw = 680 if mob else 1100
                    if img.width > mw:
                        img = img.resize((mw, round(img.height * mw / img.width)), Image.LANCZOS)
                    f = OUT / f"{name}.jpg"
                    img.save(f, "JPEG", quality=80, optimize=True, progressive=True)
                    print("撮った", f.relative_to(ROOT), img.size, f.stat().st_size // 1024, "KB")
    finally:
        p.kill()
        p.wait(timeout=10)
        for _ in range(20):
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                                f"Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object {{ $_.CommandLine -like '*{Path(ud).name}*' }} | ForEach-Object {{ $_.ProcessId }}"],
                               capture_output=True, text=True, creationflags=0x08000000)
            ids = [x.strip() for x in r.stdout.split() if x.strip().isdigit()]
            if not ids:
                break
            for i in ids:
                subprocess.run(["taskkill", "/F", "/PID", i], capture_output=True, creationflags=0x08000000)
            time.sleep(0.5)
        else:
            print("Chrome が残っている")
        time.sleep(1)
        shutil.rmtree(ud, ignore_errors=True)
        print("Chrome を閉じた", "作業場:", "消えた" if not Path(ud).exists() else "残っている")
    for x in nakatta:
        print("！", x)


if __name__ == "__main__":
    asyncio.run(main("--miru" in sys.argv))
