"""道の試験：Windows の「よその機械の共有」の道（\\\\機械\\… や //機械/…）を送られても、開きに行かずにすぐ断る。作り物の内緒の場所・返事の無い番地だけを使う。
使い方: C:/AI/ComfyUI/python_embeded/python.exe -I -X utf8 mon/shiken_michi.py   合格＝最後の行が OK
"""
import asyncio
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

TMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
N = Path(TMP.name)
os.environ["KAI_NAISHO"] = str(N)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import eigyou  # noqa: E402
import kai  # noqa: E402

FID = "0123456789ab"
YOSO = ("%5C%5C192.0.2.7%5Cs%5Cx", "//192.0.2.7/s/x", "///192.0.2.7/s/x", "%2F%2F192.0.2.7%2Fs%2Fx", "C:/Windows/win.ini", "..%5C..%5Cx")


class Michi(unittest.TestCase):
    def test_img(self):
        async def f():
            from aiohttp import ClientSession, web
            from yarl import URL
            app = web.Application()
            kai.tsukeru(app)
            r = web.AppRunner(app)
            await r.setup()
            s = web.TCPSite(r, "127.0.0.1", 0)
            await s.start()
            ne = f"http://127.0.0.1:{s._server.sockets[0].getsockname()[1]}"
            try:
                async with ClientSession() as c:
                    for d in ("img", "eigyou", "iriguchi"):
                        for y in YOSO:
                            t = time.time()
                            async with c.get(URL(f"{ne}/kai/{d}/{y}", encoded=True)) as k:
                                self.assertEqual((k.status, time.time() - t < 2), (404, True), (d, y))
                    e = next(p for p in (kai.DOCS / "img").iterdir() if p.is_file())
                    async with c.get(f"{ne}/kai/img/{e.name}") as k:
                        self.assertEqual(k.status, 200)
            finally:
                await r.cleanup()
        asyncio.run(f())

    def test_eigyou(self):
        b = N / "eigyou" / "kakushi" / FID / "e"
        b.mkdir(parents=True)
        (b / "a.html").write_text("a", encoding="utf-8")
        (N / "eigyou" / "tana.json").write_text(json.dumps({"tana": [{"id": FID, "hiraku": "e/a.html"}]}), encoding="utf-8")
        t = time.time()
        for y in ("\\\\192.0.2.7\\s\\x", "//192.0.2.7/s/x", "C:/Windows/win.ini", "../x"):
            self.assertIsNone(eigyou.fairu(FID, y), y)
        self.assertLess(time.time() - t, 2)
        self.assertEqual(eigyou.fairu(FID, "e/a.html").name, "a.html")
        self.assertEqual(eigyou.fairu(FID, "").name, "a.html")


if __name__ == "__main__":
    unittest.main(verbosity=1)
