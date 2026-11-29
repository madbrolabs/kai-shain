"""門番（mon.py）のアドオン：KAIアカウントの受け口（kai_account/server.py）への道。

/kai/tsukuru・/kai/hairu・/kai/koushin・/kai/deru・/kai/taikai・/kai/mail・/kai/naosu・/kai/kawasu・/kai/kagi・/kai/watashi・/kai/hajime（とその下）だけを、127.0.0.1 の受け口へそのまま渡す。
社員ページの ID の入口（kai.py の /kai/・/kai/api/…）とは道が重ならない。kai.py より先に付ける。
受け口が止まっていたら、ここから1回起こす（pythonw・窓なし・30秒に1回まで）。起きなければ 503。
口の番号＝内緒の場所/kai_account/settei.json の port（無ければ 8811）。
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from aiohttp import ClientConnectorError, ClientSession, ClientTimeout, web

KOKO = Path(__file__).resolve().parent
SERVER = KOKO.parent / "kai_account" / "server.py"
NAISHO = Path(os.environ.get("KAI_NAISHO", r"C:\cl\kai_shain_private"))
NO_WIN = 0x08000000 | 0x00000008   # 窓を出さない・門番から切り離す
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
       "transfer-encoding", "upgrade", "host", "content-length"}
_okoshita = [0.0]


def port() -> int:
    try:
        return int(json.loads((NAISHO / "kai_account" / "settei.json").read_text(encoding="utf-8")).get("port", 8811))
    except Exception:
        return 8811


def okosu() -> None:
    if time.time() - _okoshita[0] < 30 or not SERVER.exists():
        return
    _okoshita[0] = time.time()
    py = sys.executable
    if py.lower().endswith("python.exe"):
        w = py[:-10] + "pythonw.exe"
        py = w if Path(w).exists() else py
    subprocess.Popen([py, "-I", "-X", "utf8", str(SERVER)], cwd=str(SERVER.parent), creationflags=NO_WIN,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     env=dict(os.environ, KAI_NAISHO=str(NAISHO)))


async def watasu(req: web.Request) -> web.StreamResponse:
    url = f"http://127.0.0.1:{port()}{req.rel_url}"
    hdr = {k: v for k, v in req.headers.items() if k.lower() not in HOP and k.lower() != "cookie"}
    hdr["X-KAI-IP"] = req.headers.get("Cf-Connecting-IP") or (req.remote or "")
    body = await req.read()
    for kai in range(8):
        try:
            async with ClientSession(timeout=ClientTimeout(total=60)) as cs:
                async with cs.request(req.method, url, headers=hdr, data=body or None, allow_redirects=False) as up:
                    data = await up.read()
                    res = web.Response(status=up.status, body=data)
                    for k, v in up.headers.items():
                        if k.lower() not in HOP and k.lower() != "content-encoding":
                            res.headers[k] = v
                    return res
        except ClientConnectorError:
            if kai == 0:
                okosu()
            await asyncio.sleep(0.5)
    return web.json_response({"ok": False, "err": "yasumi"}, status=503, headers={"Access-Control-Allow-Origin": "*"})


def tsukeru(app: web.Application) -> None:
    for p in ("/kai/tsukuru", "/kai/koushin", "/kai/deru", "/kai/taikai", "/kai/naosu", "/kai/mail", "/kai/kawasu", "/kai/hairu", "/kai/hairu/{x:.*}", "/kai/kagi", "/kai/watashi", "/kai/watashi/{x:.*}",
              "/kai/hajime", "/kai/hajime/{x:.*}"):
        app.router.add_route("*", p, watasu)
