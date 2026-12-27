"""「はじめての方へ」の頁の写真を撮る（赤い枠と番号つき）。
使い方: python -I -X utf8 atsume/hajimete_shashin.py
  - 窓を出さない headless の Chrome（音なし）で、ログインしていない状態で撮る。終わったら閉じて、消えたのを確かめる。
  - 撮る物：ベータの頁の「まとめて参加」の箱（この倉庫の docs を直接開く）／Google グループの頁（ログイン前）／Google のログインの画面。
  - ログインした後でしか出ない画面（「グループに参加」「テスターになる」「インストール」など）は撮れない。人が撮って同じ名前で置く。
  - 置き場：docs/img/beta/hajimete/<種類>_<言葉>_<sp|pc>.jpg。撮った後は atsume/beta_kuni.py を流し直す。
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
OUT = ROOT / "docs" / "img" / "beta" / "hajimete"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9353
UA_SP = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
UA_PC = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
GROUP = "https://groups.google.com/g/enishi-testers"
TESTER = "https://play.google.com/apps/testing/jp.madbrolab.enything"   # ログイン前に開くと Google のログインの画面へ回される

# 赤い枠：[探し方, 値, 番号]。探し方＝css（形で探す）／text（字がぴったりの一番小さい物）
WAKU = {
    "matome": {"ja": [["css", "#matome .nara.g", 1], ["css", "#matome .nara:not(.g)", 2]],
               "en": [["css", "#matome .nara.g", 1], ["css", "#matome .nara:not(.g)", 2]]},
    "group": {"ja": [["text", "ログイン", 1]], "en": [["text", "Sign in", 1]]},
    "login": {"ja": [["css", "#identifierId,input[name=identifier],input[type=email],input[autocomplete~=username]", 1], ["text", "アカウントを作成", 2]],
              "en": [["css", "#identifierId,input[name=identifier],input[type=email],input[autocomplete~=username]", 1], ["text", "Create account", 2]]},
}

WAKU_JS = r"""(function(list){
function chiisai(t){var best=null,ba=1e12;document.querySelectorAll('a,button,span,div,[role=button]').forEach(function(e){
 if((e.innerText||'').trim()!==t)return;var r=e.getBoundingClientRect();if(r.width<4||r.height<4)return;var a=r.width*r.height;if(a<ba){ba=a;best=e}});return best}
var miss=[];list.forEach(function(w){var e=w[0]==='css'?document.querySelector(w[1]):chiisai(w[1]);if(!e){miss.push(w[1]);return}
 if(w[0]==='text'&&e.closest){e=e.closest('a,button,[role=button]')||e}
 var r=e.getBoundingClientRect(),p=6,d=document.createElement('div');
 d.style.cssText='position:absolute;z-index:2147483647;pointer-events:none;border:4px solid #e53935;border-radius:10px;box-sizing:border-box;'
  +'left:'+(r.left+scrollX-p)+'px;top:'+(r.top+scrollY-p)+'px;width:'+(r.width+2*p)+'px;height:'+(r.height+2*p)+'px';
 var b=document.createElement('div');b.textContent=w[2];
 b.style.cssText='position:absolute;left:-14px;top:-14px;width:28px;height:28px;border-radius:50%;background:#e53935;color:#fff;font:700 16px/28px system-ui,sans-serif;text-align:center';
 d.appendChild(b);document.body.appendChild(d)});return JSON.stringify(miss)})(__LIST__)"""


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ud = tempfile.mkdtemp(prefix="hj_chrome_")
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
                await cmd("Network.setCacheDisabled", cacheDisabled=True)
                for l in ("ja", "en"):
                    for sz in ("sp", "pc"):
                        mob = sz == "sp"
                        await cmd("Network.setUserAgentOverride", userAgent=UA_SP if mob else UA_PC, acceptLanguage=l)
                        await cmd("Emulation.setDeviceMetricsOverride", width=390 if mob else 1280, height=844 if mob else 800,
                                  deviceScaleFactor=2 if mob else 1, mobile=mob)
                        for kind, url in (("matome", (ROOT / "docs" / ("beta" if l == "ja" else "en/beta") / "index.html").as_uri()),
                                          ("group", GROUP + f"?hl={l}"), ("login", TESTER + f"?hl={l}")):
                            if sys.argv[1:] and kind not in sys.argv[1:]:   # 種類を渡すと、その写真だけ撮る（例：matome）
                                continue
                            await cmd("Network.clearBrowserCookies")
                            await cmd("Page.navigate", url=url)
                            await asyncio.sleep(6)
                            if kind == "matome":
                                await ev("document.getElementById('matome').scrollIntoView({block:'start'});window.scrollBy(0,-16)")
                                await asyncio.sleep(0.5)
                            miss = json.loads(await ev(WAKU_JS.replace("__LIST__", json.dumps(WAKU[kind][l], ensure_ascii=False))) or "[]")
                            if miss:
                                nakatta.append(f"{kind}_{l}_{sz}: 枠の相手が見つからない {miss}")
                            clip = None
                            if kind == "matome":
                                r = json.loads(await ev("JSON.stringify((function(){var r=document.getElementById('matome').getBoundingClientRect();return {x:r.left+scrollX,y:r.top+scrollY,w:r.width,h:r.height}})())"))
                                clip = {"x": max(0, r["x"] - 12), "y": max(0, r["y"] - 12), "width": r["w"] + 24, "height": r["h"] + 24, "scale": 1}
                            kw = {"format": "png"}
                            if clip:
                                kw.update(clip=clip, captureBeyondViewport=True)
                            img = Image.open(io.BytesIO(base64.b64decode((await cmd("Page.captureScreenshot", **kw))["data"]))).convert("RGB")
                            mw = 680 if mob else 1100
                            if img.width > mw:
                                img = img.resize((mw, round(img.height * mw / img.width)), Image.LANCZOS)
                            if mob and kind != "matome":   # 下の白い所は切る
                                img = img.crop((0, 0, img.width, min(img.height, 1080)))
                            f = OUT / f"{kind}_{l}_{sz}.jpg"
                            img.save(f, "JPEG", quality=80, optimize=True, progressive=True)
                            print("撮った", f.relative_to(ROOT), img.size, f.stat().st_size // 1024, "KB")
    finally:
        p.kill()
        p.wait(timeout=10)
        # 子の Chrome も残さない（この頁の使い捨ての作業場を使う物だけ）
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
        shutil.rmtree(ud, ignore_errors=True)
        print("Chrome を閉じた", "作業場:", "消えた" if not Path(ud).exists() else "残っている")
    for x in nakatta:
        print("！", x)


if __name__ == "__main__":
    asyncio.run(main())
