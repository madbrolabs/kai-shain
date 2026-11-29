"""KAIアカウントの受け口の試験（作り物の Google・Apple の鍵で、本物と同じ確かめの道を通す）。

使い方: python -I -X utf8 shiken.py
  ・内緒の場所は使わない（一時のフォルダに作って、終わったら消す）。ベータの表も作り物（ファイル）を読む。
  ・作り物の Google は鍵を「URL から取る」道、Apple と shiken は「ファイルから読む」道を通す。
  ・門番のアドオン（mon/kai_account_michi.py）を通しても同じに動くかも見る。
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
import secrets
import shutil
import sys
import tempfile
import time
from pathlib import Path

KOKO = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="kai_account_shiken_"))
os.environ["KAI_NAISHO"] = str(TMP)
sys.path.insert(0, str(KOKO))
sys.path.insert(0, str(KOKO / "buhin" / "python"))
sys.path.insert(0, str(KOKO.parent / "mon"))

from aiohttp import ClientSession, web  # noqa: E402

import fuda  # noqa: E402
import server  # noqa: E402

KEKKA: list[tuple[bool, str]] = []


def mite(ok: bool, na: str) -> None:
    KEKKA.append((bool(ok), na))
    print(("○ " if ok else "× ") + na)


# ───────── 作り物の RSA の鍵（標準の部品だけ） ─────────

def _sosuu(bits: int) -> int:
    while True:
        n = secrets.randbits(bits) | (1 << (bits - 1)) | 1
        if all(n % p for p in (3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)) and _mr(n):
            return n


def _mr(n: int, k: int = 24) -> bool:
    d, r = n - 1, 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(k):
        a = secrets.randbelow(n - 3) + 2
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


class RsaKagi:
    def __init__(self, kid: str, bits: int = 2048):
        e = 65537
        while True:
            p, q = _sosuu(bits // 2), _sosuu(bits // 2)
            phi = (p - 1) * (q - 1)
            if p != q and phi % e and (p * q).bit_length() == bits:
                break
        self.n, self.e, self.d, self.kid = p * q, e, pow(e, -1, phi), kid

    def jwk(self) -> dict:
        b = lambda i: fuda.b64u(i.to_bytes((i.bit_length() + 7) // 8, "big"))
        return {"kty": "RSA", "kid": self.kid, "alg": "RS256", "use": "sig", "n": b(self.n), "e": b(self.e)}

    def jwt(self, naka: dict, alg: str = "RS256", kid: str | None = None) -> str:
        h = fuda.b64u(json.dumps({"alg": alg, "kid": kid or self.kid, "typ": "JWT"}).encode())
        p = fuda.b64u(json.dumps(naka).encode())
        k = (self.n.bit_length() + 7) // 8
        t = fuda._SHA256_ATAMA + hashlib.sha256(f"{h}.{p}".encode()).digest()
        em = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
        s = pow(int.from_bytes(em, "big"), self.d, self.n).to_bytes(k, "big")
        return f"{h}.{p}.{fuda.b64u(s)}"


GOOGLE_AUD = "shiken-web.apps.googleusercontent.com"
APPLE_AUD = "jp.madbro.shiken"


def g_naka(sub: str, mail: str = "", ev=True, **kw) -> dict:
    ima = int(time.time())
    d = {"iss": "https://accounts.google.com", "aud": GOOGLE_AUD, "sub": sub, "iat": ima, "exp": ima + 3600}
    if mail:
        d.update(email=mail, email_verified=ev)
    d.update(kw)
    return d


def a_naka(sub: str, mail: str = "", ev="true", **kw) -> dict:
    ima = int(time.time())
    d = {"iss": "https://appleid.apple.com", "aud": APPLE_AUD, "sub": sub, "iat": ima, "exp": ima + 600}
    if mail:
        d.update(email=mail, email_verified=ev)
    d.update(kw)
    return d


async def hontai() -> None:
    print("作り物の鍵を作っています（数秒）…")
    gk, ak, sk, nise = RsaKagi("g1"), RsaKagi("a1"), RsaKagi("s1"), RsaKagi("g1")
    (TMP / "apple_jwks.json").write_text(json.dumps({"keys": [ak.jwk()]}))
    (TMP / "shiken_jwks.json").write_text(json.dumps({"keys": [sk.jwk()]}))
    (TMP / "beta.json").write_text(json.dumps({"beta@example.com": {"apps": ["kotodama", "enishi"], "kikai": ["android"], "l": "en", "tameshi": False}}))

    # 作り物の Google の鍵の置き場（URL から取る道を通す）
    jw = web.Application()
    jw.router.add_get("/certs", lambda r: web.json_response({"keys": [gk.jwk()]}))
    jr = web.AppRunner(jw)
    await jr.setup()
    await web.TCPSite(jr, "127.0.0.1", 0).start()
    jport = jr.addresses[0][1]

    settei = {
        "port": 0, "renda": 1000, "beta_shiken_fairu": str(TMP / "beta.json"),
        "saki": {"google": {"jwks": f"http://127.0.0.1:{jport}/certs", "aud": [GOOGLE_AUD]},
                 "apple": {"jwks": "", "jwks_fairu": str(TMP / "apple_jwks.json"), "aud": [APPLE_AUD, "jp.madbro.shiken.web"]},
                 "shiken": {"tsukau": True, "jwks_fairu": str(TMP / "shiken_jwks.json")}},
    }
    (TMP / "kai_account").mkdir(parents=True, exist_ok=True)
    (TMP / "kai_account" / "settei.json").write_text(json.dumps(settei))
    os.environ["KAI_NAISHO"] = str(TMP)
    server.NAISHO = TMP
    server.OKIBA = TMP / "kai_account"
    server.SETTEI, server.KOUZA = server.OKIBA / "settei.json", server.OKIBA / "kouza.json"
    server.HIMITSU, server.LOG = server.OKIBA / "secret" / "kai_sign.json", server.OKIBA / "kai_account.log"

    U = server.Uke()
    ar = web.AppRunner(server.tsukuru_app(U))
    await ar.setup()
    await web.TCPSite(ar, "127.0.0.1", 0).start()
    port = ar.addresses[0][1]
    B = f"http://127.0.0.1:{port}"

    async with ClientSession() as cs:
        async def post(path, d, tok=None, hdr=None):
            h = dict(hdr or {})
            if tok:
                h["Authorization"] = "Bearer " + tok
            async with cs.post(B + path, json=d, headers=h) as r:
                return r.status, await r.json()

        async def get(path, tok=None, hdr=None, base=B):
            h = dict(hdr or {})
            if tok:
                h["Authorization"] = "Bearer " + tok
            async with cs.get(base + path, headers=h) as r:
                try:
                    return r.status, await r.json(), r.headers
                except Exception:
                    return r.status, await r.text(), r.headers

        # 1 公開の鍵
        st, k, hd = await get("/kai/kagi")
        mite(st == 200 and len(k["keys"]) == 1 and k["keys"][0]["crv"] == "Ed25519" and "d" not in k["keys"][0], "公開の鍵（/kai/kagi）は Ed25519 が1つ・内緒の部分は出ない")

        # 2 Google で初めて（ベータの表にいる人）
        st, r = await post("/kai/hairu", {"saki": "google", "id_token": gk.jwt(g_naka("g-111", "Beta@Example.com")), "app": "kotodama"})
        kid1, tok1 = r.get("kai_id", ""), r.get("kai_fuda", "")
        mite(st == 200 and r["ok"] and kid1.startswith("k_") and r["atarashii"] and not r["hajime_zumi"], "Google で初めて入ると kai_id と KAI の札が返る")
        mite((r.get("beta") or {}).get("shoki_tester") is True and r["beta"]["apps"] == ["kotodama", "enishi"], "ベータの表にいるメールなら、初期テスターの印と参加したアプリを引き継ぐ")

        # 3 もう一度
        st, r = await post("/kai/hairu", {"saki": "google", "id_token": gk.jwt(g_naka("g-111", "beta@example.com"))})
        mite(st == 200 and r["kai_id"] == kid1 and not r["atarashii"], "同じ Google の人は、何回入っても同じ kai_id")

        # 4 Apple で同じ確かめ済みメール → 1人に結ぶ
        st, r = await post("/kai/hairu", {"saki": "apple", "id_token": ak.jwt(a_naka("a-999", "beta@example.com"))})
        mite(st == 200 and r["kai_id"] == kid1, "Apple でも同じ確かめ済みのメールなら、Google と同じ1人に結ぶ")

        # 5 確かめていないメールは結ばない
        st, r = await post("/kai/hairu", {"saki": "apple", "id_token": ak.jwt(a_naka("a-777", "beta@example.com", ev="false"))})
        kid2 = r.get("kai_id")
        mite(st == 200 and kid2 and kid2 != kid1 and not r.get("beta"), "確かめていないメールでは結ばない（別の人として作る・ベータも引き継がない）")

        # 6 通さない札
        ng = {
            "署名が違う（偽の鍵で同じ kid）": ("google", nise.jwt(g_naka("g-111")), "shomei"),
            "受け取り手（aud）が違う": ("google", gk.jwt(g_naka("g-111", aud="other.apps.googleusercontent.com")), "aud"),
            "期限切れ": ("google", gk.jwt(g_naka("g-111", exp=int(time.time()) - 3600, iat=int(time.time()) - 7200)), "kireta"),
            "発行元（iss）が違う": ("google", gk.jwt(g_naka("g-111", iss="https://evil.example")), "iss"),
            "署名の形が none": ("google", gk.jwt(g_naka("g-111"), alg="none"), "alg"),
            "知らない鍵の番号": ("google", gk.jwt(g_naka("g-111"), kid="zz"), "kid"),
            "Apple の札を Google として出す": ("google", ak.jwt(a_naka("a-999")), "kid"),
            "形が崩れている": ("google", "abc.def", "katachi"),
            "sub が空": ("apple", ak.jwt(a_naka("")), "sub"),
        }
        for na, (saki, tk, err) in ng.items():
            st, r = await post("/kai/hairu", {"saki": saki, "id_token": tk})
            mite(st == 401 and r.get("err") == err, f"通さない：{na}（{r.get('err')}）")
        st, r = await post("/kai/hairu", {"saki": "facebook", "id_token": "x"})
        mite(st == 400 and r["err"] == "saki", "知らない入り方は断る")

        # 7 nonce（Apple は sha256 にした字が入る）
        raw = "n-" + secrets.token_hex(8)
        st, r = await post("/kai/hairu", {"saki": "apple", "nonce": raw, "id_token": ak.jwt(a_naka("a-999", nonce=hashlib.sha256(raw.encode()).hexdigest()))})
        mite(st == 200 and r["kai_id"] == kid1, "nonce が合えば通す（Apple の sha256 の形）")
        st, r = await post("/kai/hairu", {"saki": "apple", "nonce": "chigau", "id_token": ak.jwt(a_naka("a-999", nonce="hoka"))})
        mite(st == 401 and r["err"] == "nonce", "nonce が違えば通さない")

        # 8 試しの札（shiken）
        ima = int(time.time())
        st, r = await post("/kai/hairu", {"saki": "shiken", "id_token": sk.jwt({"iss": "kai-shiken", "aud": "kai-shiken", "sub": "t-1", "iat": ima, "exp": ima + 60})})
        mite(st == 200 and r["kai_id"].startswith("k_"), "試しの札（shiken）は、設定で使う時だけ通る")
        s_off = fuda.Saki("shiken", dict(fuda.KITEI_SAKI["shiken"]))
        try:
            s_off.tashikameru("a.b.c")
            mite(False, "設定が無い入り方は『準備中』")
        except fuda.Dame as e:
            mite(str(e) == "junbi_mada", "設定が無い入り方は『準備中』（Google・Apple の札が出来るまで本番では通らない）")
        real = fuda.saki_tsukuru({})
        mite(not real["google"].junbi() and not real["apple"].junbi() and not real["shiken"].junbi(), "既定のままなら、どの入り方も開かない（受け取り手の番号を書いた時だけ開く）")

        # 9 わたし
        st, r, _ = await get("/kai/watashi")
        mite(st == 401, "札なしでは中身を見せない")
        bad = tok1[:-4] + ("AAAA" if not tok1.endswith("AAAA") else "BBBB")
        st, r, _ = await get("/kai/watashi", tok=bad)
        mite(st == 401, "書き換えた札では見せない")
        st, r, _ = await get("/kai/watashi", tok=tok1)
        mite(st == 200 and r["kai_id"] == kid1 and r["iri"] == ["apple", "google"] and r["kotoba"] == "en" and "mail_h" not in r,
             "札があれば中身を返す（入り方は Google・Apple の2つ・言葉はベータの登録から・メールの印は出さない）")
        st, r = await post("/kai/watashi", {"seibetsu": "x", "kotoba": "fr"}, tok=tok1)
        mite(st == 400 and set(r["mondai"]) == {"seibetsu", "kotoba"}, "決まった選び以外は断る")
        st, r = await post("/kai/watashi", {"yobina": "  たろう<b>  ", "seibetsu": "otoko", "kotoba": "ja", "nendai": "30",
                                            "shounin": {"ai_gakushuu": True, "kangen": True}}, tok=tok1)
        mite(st == 200 and r["hajime_zumi"] and r["yobina"] == "たろうb" and r["shounin"]["han"] == server.SHOUNIN_HAN and r["shounin"]["hiduke"],
             "呼び名・性別・言葉・年代・承認を1回で書ける（承認に版と日時が付く）")
        st, r = await post("/kai/hairu", {"saki": "apple", "id_token": ak.jwt(a_naka("a-999"))})
        mite(st == 200 and r["hajime_zumi"], "2つ目のアプリ（別の入り方）からは『初めての画面』が要らない（hajime_zumi）")

        # 10 アプリの uid と結ぶ
        U.s["apps"] = {"kotodama": {"kagi_h": hashlib.sha256(b"app-key-1").hexdigest()}}
        st, r = await post("/kai/watashi/musubu", {"app": "kotodama", "uid": "beta-abcd1234"}, tok=tok1)
        mite(st == 403, "アプリの鍵なしでは結べない")
        H = {"X-KAI-App-Kagi": "app-key-1"}
        st, r = await post("/kai/watashi/musubu", {"app": "kotodama", "uid": "beta-abcd1234"}, tok=tok1, hdr=H)
        mite(st == 200 and r["kai_id"] == kid1, "アプリのサーバーが今の uid を kai_id に結べる")
        st, r = await post("/kai/watashi/musubu", {"app": "kotodama", "uid": "beta-abcd1234"}, tok=None, hdr=H)
        mite(st == 401, "人の札なしでは結べない")
        st, r = await post("/kai/hairu", {"saki": "google", "id_token": gk.jwt(g_naka("g-222"))})
        tok3 = r["kai_fuda"]
        st, r = await post("/kai/watashi/musubu", {"app": "kotodama", "uid": "beta-abcd1234"}, tok=tok3, hdr=H)
        mite(st == 409, "別の人がもう結んだ uid は取れない")
        st, r, _ = await get("/kai/watashi/dare?app=kotodama&uid=beta-abcd1234", hdr=H)
        mite(st == 200 and r["kai_id"] == kid1, "アプリの鍵で、uid から kai_id を引ける")
        st, r, _ = await get("/kai/watashi", tok=tok1)
        mite(r["apps"] == {"kotodama": "beta-abcd1234"} and "kotodama" in r["hiraita"], "わたしの中身に、結んだアプリの uid が出る")

        # 11 各アプリのサーバーの部品で確かめる
        import kai_fuda
        kf = kai_fuda.KaiFuda(B + "/kai/kagi")
        mite(await asyncio.to_thread(kf.tashikameru, tok1) == kid1, "アプリのサーバー用の部品（buhin/python/kai_fuda.py）で札を確かめられる")
        try:
            await asyncio.to_thread(kf.tashikameru, bad)
            mite(False, "部品は書き換えた札を通さない")
        except kai_fuda.KaiFudaDame:
            mite(True, "部品は書き換えた札を通さない")
        old, _ = fuda.kai_fuda_tsukuru(U.seed, kid1, 1, ima=time.time() - 3 * 86400)
        try:
            await asyncio.to_thread(kf.tashikameru, old)
            mite(False, "部品は期限切れの札を通さない")
        except kai_fuda.KaiFudaDame as e:
            mite(str(e) == "kireta", "部品は期限切れの札を通さない")
        other = secrets.token_bytes(32)
        forged, _ = fuda.kai_fuda_tsukuru(other, kid1, 30)
        try:
            await asyncio.to_thread(kf.tashikameru, forged)
            mite(False, "部品は別の鍵で作った札を通さない")
        except kai_fuda.KaiFudaDame:
            mite(True, "部品は別の鍵で作った札を通さない")
        mite((KOKO / "ed25519_jun.py").read_bytes() == (KOKO / "buhin" / "python" / "ed25519_jun.py").read_bytes(), "部品に添えた ed25519_jun.py は本体と同じ中身")
        p = json.loads(fuda.b64u_d(tok1.split(".")[1]))
        mite(p["exp"] - p["iat"] >= 300 * 86400, "KAI の札は長持ち（既定 365日）")

        # 12 初めての画面
        st, h, hd = await get("/kai/hajime?modori=" + "jp.madbro.rokuon%3A%2Fkai" + "&kotoba=vi")
        mite(st == 200 and '"modori": "jp.madbro.rokuon:/kai"' in h and '"kotoba": "vi"' in h and "frame-ancestors 'none'" in hd.get("Content-Security-Policy", ""),
             "初めての画面：決めた戻り先（アプリ）と言葉が入る・よその枠に入れない")
        for bad_m in ("https://evil.example/", "https://kailab.co.jp.evil.example/", "javascript:alert(1)", "http://localhost.evil.example/"):
            st, h, hd = await get("/kai/hajime?modori=" + bad_m)
            mite('"modori": ""' in h, f"知らない戻り先は使わない（{bad_m}）")
        st, h, hd = await get("/kai/hajime?modori=%22%3C/script%3E")
        mite("</script><" not in h.replace("</script>\n</body>", ""), "戻り先に字を混ぜても頁が壊れない")
        mite(all(f"{l}: {{" in h for l in ("ja", "en", "zh", "ko", "es", "vi")), "初めての画面は6か国語")

        # 13 しまってある物
        raw_k = (TMP / "kai_account" / "kouza.json").read_text(encoding="utf-8")
        mite("beta@example.com" not in raw_k.lower() and "kai_fuda" not in raw_k, "台帳（kouza.json）にメールの字そのものと札は残さない")
        U2 = server.Uke()
        mite(U2.d["hito"][kid1]["yobina"] == "たろうb" and U2.seed == U.seed, "起こし直しても中身と署名の鍵は同じ")
        mite("beta@example.com" not in (TMP / "kai_account" / "kai_account.log").read_text(encoding="utf-8").lower(), "ログにもメールを書かない")

        # 14 連打よけ
        U.s["renda"] = 2
        U.renda.clear()
        codes = []
        for _ in range(3):
            st, r = await post("/kai/hairu", {"saki": "google", "id_token": "a.b.c"})
            codes.append(st)
        mite(codes[-1] == 429, "同じ所からの連打は止める")
        U.s["renda"] = 1000

        # 15 門番のアドオンを通す
        import kai_account_michi as michi
        michi.port = lambda: port
        ma = web.Application()
        michi.tsukeru(ma)
        mr = web.AppRunner(ma)
        await mr.setup()
        await web.TCPSite(mr, "127.0.0.1", 0).start()
        MB = f"http://127.0.0.1:{mr.addresses[0][1]}"
        st, k2, _ = await get("/kai/kagi", base=MB)
        mite(st == 200 and k2 == k, "門番の道（/kai/kagi）から同じ公開の鍵が取れる")
        st, r, _ = await get("/kai/watashi", tok=tok1, base=MB)
        mite(st == 200 and r["kai_id"] == kid1, "門番の道を通しても札で中身が見られる")
        async with cs.post(MB + "/kai/hairu", json={"saki": "google", "id_token": gk.jwt(g_naka("g-111"))}) as rr:
            j = await rr.json()
        mite(rr.status == 200 and j["kai_id"] == kid1, "門番の道から入れる")
        async with cs.options(MB + "/kai/hairu", headers={"Origin": "https://kailab.co.jp", "Access-Control-Request-Method": "POST"}) as rr:
            mite(rr.status == 204 and rr.headers.get("Access-Control-Allow-Origin") == "*", "ブラウザのアプリから呼べる（CORS）")
        await mr.cleanup()
        michi.port = lambda: 1   # 受け口が居ない時
        michi._okoshita[0] = time.time()   # 試験では起こさない
        ma2 = web.Application()
        michi.tsukeru(ma2)
        mr2 = web.AppRunner(ma2)
        await mr2.setup()
        await web.TCPSite(mr2, "127.0.0.1", 0).start()
        st, r, _ = await get("/kai/kagi", base=f"http://127.0.0.1:{mr2.addresses[0][1]}")
        mite(st == 503 and r["err"] == "yasumi", "受け口が止まっている時は 503（門番は落ちない）")
        await mr2.cleanup()

    await ar.cleanup()
    await jr.cleanup()


def main() -> int:
    try:
        asyncio.run(hontai())
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    n_ok = sum(1 for o, _ in KEKKA if o)
    print(f"\n{n_ok}/{len(KEKKA)} 通った")
    return 0 if KEKKA and n_ok == len(KEKKA) else 1


if __name__ == "__main__":
    sys.exit(main())
