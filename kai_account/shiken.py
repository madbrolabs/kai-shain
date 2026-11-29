"""KAIアカウントの受け口の試験（メールの6桁の番号で入る道を、本物と同じに通す）。

使い方: python -I -X utf8 shiken.py
  ・内緒の場所は使わない（一時のフォルダに作って、終わったら消す）。
  ・メールは送らない（設定 mail_shiken_fairu のファイルに書かれた番号を読む）。ベータの表も作り物（ファイル）を読む。
  ・門番のアドオン（mon/kai_account_michi.py）を通しても同じに動くかも見る。
"""
from __future__ import annotations

import asyncio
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
MAILS = TMP / "mails.jsonl"


def mite(ok: bool, na: str) -> None:
    KEKKA.append((bool(ok), na))
    print(("○ " if ok else "× ") + na)


def todoita(mail: str) -> dict | None:
    """そのメールへ最後に送った番号（作り物の郵便受け）。"""
    if not MAILS.exists():
        return None
    l = [json.loads(x) for x in MAILS.read_text(encoding="utf-8").splitlines() if x.strip()]
    l = [x for x in l if x["mail"] == mail.strip().lower()]
    return l[-1] if l else None


async def hontai() -> None:
    (TMP / "beta.json").write_text(json.dumps({"beta@example.com": {"apps": ["kotodama", "enishi"], "kikai": ["android"], "l": "en", "tameshi": False}}))
    settei = {"port": 0, "renda": 1000, "mail_jikan": 1000, "mail_ip_jikan": 1000,
              "beta_shiken_fairu": str(TMP / "beta.json"), "mail_shiken_fairu": str(MAILS)}
    (TMP / "kai_account").mkdir(parents=True, exist_ok=True)
    (TMP / "kai_account" / "settei.json").write_text(json.dumps(settei))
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
        async def post(path, d, tok=None, hdr=None, base=B):
            h = dict(hdr or {})
            if tok:
                h["Authorization"] = "Bearer " + tok
            async with cs.post(base + path, json=d, headers=h) as r:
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

        def mae_ni(mail: str, byou: int = 61) -> None:
            """「1分に1回」の待ちを、試験では時計を戻して飛ばす。"""
            mh = U.mail_h(mail.strip().lower())
            if mh in U.okutta:
                U.okutta[mh] -= byou

        async def hairu(mail: str, app: str = "", base=B):
            mae_ni(mail)
            st, r = await post("/kai/mail", {"mail": mail, "kotoba": "ja"}, base=base)
            assert st == 200, r
            return await post("/kai/hairu", {"mail": mail, "bangou": todoita(mail)["bangou"], "app": app}, base=base)

        # 1 公開の鍵
        st, k, hd = await get("/kai/kagi")
        mite(st == 200 and len(k["keys"]) == 1 and k["keys"][0]["crv"] == "Ed25519" and "d" not in k["keys"][0], "公開の鍵（/kai/kagi）は Ed25519 が1つ・内緒の部分は出ない")

        # 2 番号を送る
        st, r = await post("/kai/mail", {"mail": "  Beta@Example.com ", "kotoba": "vi"})
        t = todoita("beta@example.com")
        mite(st == 200 and r["ok"] and r["byou"] == 600 and t and len(t["bangou"]) == 6 and t["bangou"].isdigit() and t["kotoba"] == "vi",
             "メールを書くと、そのメールへ6桁の番号が届く（大文字・空白は直す・言葉も渡る）")
        for bad in ("", "abc", "a@b", "a b@example.com", "x" * 250 + "@example.com", "<x>@example.com"):
            st, r = await post("/kai/mail", {"mail": bad})
            mite(st == 400 and r["err"] == "mail", f"メールの形でなければ送らない（{bad[:20]!r}）")
        st, r = await post("/kai/mail", {"mail": "beta@example.com"})
        mite(st == 429 and r["err"] == "mada" and 1 <= r["ato"] <= 60, f"同じメールへの送りは1分に1回まで（あと {r.get('ato')} 秒）")
        mite(len(MAILS.read_text(encoding="utf-8").splitlines()) == 1, "断った時はメールを送らない")

        # 3 番号で入る（ベータの表にいる人）
        b1 = t["bangou"]
        st, r = await post("/kai/hairu", {"mail": "beta@example.com", "bangou": b1, "app": "kotodama"})
        kid1, tok1 = r.get("kai_id", ""), r.get("kai_fuda", "")
        mite(st == 200 and r["ok"] and kid1.startswith("k_") and len(kid1) == 18 and r["atarashii"] and not r["hajime_zumi"], "番号を入れると kai_id と KAI の札が返る（パスワードは無い）")
        mite((r.get("beta") or {}).get("shoki_tester") is True and r["beta"]["apps"] == ["kotodama", "enishi"], "ベータの表にいるメールなら、初期テスターの印と参加したアプリを引き継ぐ")
        st, r = await post("/kai/hairu", {"mail": "beta@example.com", "bangou": b1})
        mite(st == 401 and r["err"] == "bangou_nai", "同じ番号は2回使えない（1回きり）")

        # 4 もう一度入る → 同じ kai_id
        st, r = await hairu("BETA@example.com")
        mite(st == 200 and r["kai_id"] == kid1 and not r["atarashii"], "同じメールなら、何回入っても同じ kai_id")
        st, r = await hairu("other@example.com")
        kid2, tok2 = r["kai_id"], r["kai_fuda"]
        mite(st == 200 and kid2 != kid1 and r["atarashii"] and not r.get("beta"), "別のメールは別の人（ベータの表に無ければ印も無い）")

        # 5 まちがい5回で作り直し
        mae_ni("five@example.com")
        await post("/kai/mail", {"mail": "five@example.com"})
        ok_b = todoita("five@example.com")["bangou"]
        warui = f"{(int(ok_b) + 1) % 1000000:06d}"
        noko = []
        for i in range(4):
            st, r = await post("/kai/hairu", {"mail": "five@example.com", "bangou": warui})
            noko.append((st, r["err"], r.get("nokori")))
        mite(noko == [(401, "chigau", 4), (401, "chigau", 3), (401, "chigau", 2), (401, "chigau", 1)], f"番号が違うと断り、残りの回数を返す（{noko}）")
        st, r = await post("/kai/hairu", {"mail": "five@example.com", "bangou": warui})
        mite(st == 401 and r["err"] == "tsukurinaoshi", "5回まちがえたら、その番号は使えない（作り直し）")
        st, r = await post("/kai/hairu", {"mail": "five@example.com", "bangou": ok_b})
        mite(st == 401 and r["err"] == "bangou_nai", "5回まちがえた後は、正しい番号でも入れない")
        st, r = await post("/kai/hairu", {"mail": "five@example.com", "bangou": "12a456"})
        mite(st == 401, "数字6つでなければ通さない")

        # 6 10分で切れる
        mae_ni("toki@example.com")
        await post("/kai/mail", {"mail": "toki@example.com"})
        U.bangou[U.mail_h("toki@example.com")]["exp"] = time.time() - 1
        st, r = await post("/kai/hairu", {"mail": "toki@example.com", "bangou": todoita("toki@example.com")["bangou"]})
        mite(st == 401 and r["err"] == "kireta", "10分たった番号は使えない")

        # 7 送り直すと前の番号は使えない
        mae_ni("naoshi@example.com")
        await post("/kai/mail", {"mail": "naoshi@example.com"})
        mae_b = todoita("naoshi@example.com")["bangou"]
        mae_ni("naoshi@example.com")
        st, _ = await post("/kai/mail", {"mail": "naoshi@example.com"})
        ato_b = todoita("naoshi@example.com")["bangou"]
        if mae_b != ato_b:
            st, r = await post("/kai/hairu", {"mail": "naoshi@example.com", "bangou": mae_b})
            mite(st == 401, "送り直したら、前の番号は使えない")
        else:
            mite(True, "送り直したら、前の番号は使えない（同じ番号が出たので見られず）")
        st, r = await post("/kai/hairu", {"mail": "naoshi@example.com", "bangou": ato_b})
        mite(st == 200, "送り直した新しい番号で入れる")

        # 8 わたし・承認
        st, r, _ = await get("/kai/watashi")
        mite(st == 401, "札なしでは中身を見せない")
        bad = tok1[:-4] + ("AAAA" if not tok1.endswith("AAAA") else "BBBB")
        st, r, _ = await get("/kai/watashi", tok=bad)
        mite(st == 401, "書き換えた札では見せない")
        st, r, _ = await get("/kai/watashi", tok=tok1)
        mite(st == 200 and r["kai_id"] == kid1 and r["kotoba"] == "en" and "mail_h" not in r and "mail" not in r,
             "札があれば中身を返す（言葉はベータの登録から・メールは出さない）")
        st, r = await post("/kai/watashi", {"seibetsu": "x", "kotoba": "fr", "shounin": {"kyouryoku": "hai"}}, tok=tok1)
        mite(st == 400 and set(r["mondai"]) == {"seibetsu", "kotoba", "shounin"}, "決まった選び以外は断る")
        st, r = await post("/kai/watashi", {"yobina": "  たろう<b>  ", "seibetsu": "otoko", "kotoba": "ja", "nendai": "30"}, tok=tok1)
        mite(st == 200 and not r["hajime_zumi"], "承認がまだなら『初めての画面』は済んでいない")
        st, r = await post("/kai/watashi", {"shounin": {"kyouryoku": True}}, tok=tok1)
        mite(st == 200 and r["hajime_zumi"] and r["yobina"] == "たろうb" and r["shounin"]["kyouryoku"] is True
             and r["shounin"]["doui_v"] == 1 and server.DOUI_V == 1 and r["shounin"]["hiduke"],
             "承認は『協力する／しない』を版1（doui_v=1）と日時つきで残す")
        st, r = await post("/kai/watashi", {"yobina": "はな", "seibetsu": "kotaenai", "shounin": {"kyouryoku": False}}, tok=tok2)
        mite(st == 200 and r["hajime_zumi"] and r["shounin"]["kyouryoku"] is False, "協力しない人も、選んだことを残して始められる")
        st, r = await hairu("beta@example.com", app="enishi")
        mite(st == 200 and r["hajime_zumi"], "2つ目のアプリからは『初めての画面』が要らない（hajime_zumi）")
        U.d["hito"][kid2]["shounin"]["doui_v"] = 0
        st, r, _ = await get("/kai/watashi", tok=tok2)
        mite(not r["hajime_zumi"], "承認の文の版が上がったら、もう一度聞く")
        U.d["hito"][kid2]["shounin"]["doui_v"] = 1

        # 9 共通の画面 → 引換券 → アプリが札に換える
        himitsu = secrets.token_urlsafe(32)
        kagi_h = hashlib.sha256(himitsu.encode()).hexdigest()
        st, r = await post("/kai/hajime/kari", {"kagi": kagi_h})
        mite(st == 401, "札なしでは引換券を作らない")
        st, r = await post("/kai/hajime/kari", {"kagi": "abc"}, tok=tok1)
        mite(st == 400, "kagi の形が違えば作らない")
        st, r = await post("/kai/hajime/kari", {"kagi": kagi_h}, tok=tok1)
        kari = r.get("kari", "")
        mite(st == 200 and len(kari) >= 30, "画面が済むと1回きりの引換券が出る")
        st, r = await post("/kai/kawasu", {"kari": kari, "himitsu": "chigau"})
        mite(st == 401 and r["err"] == "himitsu", "合言葉が違えば換えない（横取りした引換券は使えない）")
        st, r = await post("/kai/kawasu", {"kari": kari, "himitsu": himitsu})
        mite(st == 401 and r["err"] == "kari", "まちがえた引換券は、その場で使えなくなる")
        st, r = await post("/kai/hajime/kari", {"kagi": kagi_h}, tok=tok1)
        st, r = await post("/kai/kawasu", {"kari": r["kari"], "himitsu": himitsu})
        mite(st == 200 and r["kai_id"] == kid1 and r["kai_fuda"] and r["hajime_zumi"], "引換券と合言葉で KAI の札に換えられる")
        st, r = await post("/kai/hajime/kari", {"kagi": kagi_h}, tok=tok1)
        k3 = r["kari"]
        U.kari[hashlib.sha256(k3.encode()).hexdigest()]["exp"] = time.time() - 1
        st, r = await post("/kai/kawasu", {"kari": k3, "himitsu": himitsu})
        mite(st == 401, "時間が過ぎた引換券は使えない")
        st, r = await post("/kai/hajime/hairu", {"mail": "beta@example.com", "bangou": "000000"})
        mite(st == 401 and r["err"] in ("bangou_nai", "chigau"), "画面の入り口（/kai/hajime/hairu）も番号を確かめる")

        # 10 アプリの uid と結ぶ
        U.s["apps"] = {"kotodama": {"kagi_h": hashlib.sha256(b"app-key-1").hexdigest()}}
        st, r = await post("/kai/watashi/musubu", {"app": "kotodama", "uid": "beta-abcd1234"}, tok=tok1)
        mite(st == 403, "アプリの鍵なしでは結べない")
        H = {"X-KAI-App-Kagi": "app-key-1"}
        st, r = await post("/kai/watashi/musubu", {"app": "kotodama", "uid": "beta-abcd1234"}, tok=tok1, hdr=H)
        mite(st == 200 and r["kai_id"] == kid1, "アプリのサーバーが今の uid を kai_id に結べる")
        st, r = await post("/kai/watashi/musubu", {"app": "kotodama", "uid": "beta-abcd1234"}, tok=None, hdr=H)
        mite(st == 401, "人の札なしでは結べない")
        st, r = await post("/kai/watashi/musubu", {"app": "kotodama", "uid": "beta-abcd1234"}, tok=tok2, hdr=H)
        mite(st == 409, "別の人がもう結んだ uid は取れない")
        st, r, _ = await get("/kai/watashi/dare?app=kotodama&uid=beta-abcd1234", hdr=H)
        mite(st == 200 and r["kai_id"] == kid1, "アプリの鍵で、uid から kai_id を引ける")
        st, r, _ = await get("/kai/watashi", tok=tok1)
        mite(r["apps"] == {"kotodama": "beta-abcd1234"} and "kotodama" in r["hiraita"] and "enishi" in r["hiraita"], "わたしの中身に、結んだアプリの uid と開いたアプリが出る")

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
        forged, _ = fuda.kai_fuda_tsukuru(secrets.token_bytes(32), kid1, 30)
        try:
            await asyncio.to_thread(kf.tashikameru, forged)
            mite(False, "部品は別の鍵で作った札を通さない")
        except kai_fuda.KaiFudaDame:
            mite(True, "部品は別の鍵で作った札を通さない")
        mite((KOKO / "ed25519_jun.py").read_bytes() == (KOKO / "buhin" / "python" / "ed25519_jun.py").read_bytes(), "部品に添えた ed25519_jun.py は本体と同じ中身")
        p = json.loads(fuda.b64u_d(tok1.split(".")[1]))
        mite(p["exp"] - p["iat"] >= 300 * 86400, "KAI の札は長持ち（既定 365日）")

        # 12 共通の画面
        kg = "a" * 64
        st, h, hd = await get(f"/kai/hajime?modori=jp.madbro.rokuon%3A%2Fkai&kotoba=vi&kagi={kg}&app=rokuon")
        mite(st == 200 and '"modori": "jp.madbro.rokuon:/kai"' in h and '"kotoba": "vi"' in h and f'"kagi": "{kg}"' in h and '"app": "rokuon"' in h
             and "frame-ancestors 'none'" in hd.get("Content-Security-Policy", ""),
             "共通の画面：決めた戻り先・言葉・kagi・アプリの名前が入る・よその枠に入れない")
        for bad_m in ("https://evil.example/", "https://kailab.co.jp.evil.example/", "javascript:alert(1)", "http://localhost.evil.example/"):
            st, h, hd = await get("/kai/hajime?modori=" + bad_m)
            mite('"modori": ""' in h, f"知らない戻り先は使わない（{bad_m}）")
        st, h, hd = await get("/kai/hajime?modori=%22%3C/script%3E&kagi=%3Cx")
        mite("</script><" not in h.replace("</script>\n</body>", "") and '"kagi": ""' in h, "戻り先や kagi に字を混ぜても頁が壊れない")
        mite(all(f"{l}: {{" in h for l in ("ja", "en", "zh", "ko", "es", "vi")), "共通の画面は6か国語")
        bun = "協力を選んだ会話（声と文字）は、名前などを消したうえで、AI づくり・言葉の研究・音楽などの素材をはじめ、さまざまな用途で使える形でお預かりし、必要としている所へ届けます。その収益は協力した方へのお礼に回します。いつでも切れます"
        mite(bun in h, "承認の文は、決まった文のまま（版1）")
        mite(all(w not in h for w in ("Google", "appleid", "id_token", "type=\"password\"")), "画面に Google・Apple の入り方・パスワードの欄は無い")

        # 13 しまってある物
        raw_k = (TMP / "kai_account" / "kouza.json").read_text(encoding="utf-8")
        mite("@example.com" not in raw_k.lower() and "kai_fuda" not in raw_k, "台帳（kouza.json）にメールの字そのものと札は残さない")
        mite(all(b not in raw_k for b in (b1, ok_b)), "台帳に番号は残さない")
        mite(not any(len(v["h"]) != 64 or "bangou" in v for v in U.bangou.values()), "手元の番号も印（ハッシュ）だけで持つ")
        U2 = server.Uke()
        mite(U2.d["hito"][kid1]["yobina"] == "たろうb" and U2.seed == U.seed, "起こし直しても中身と署名の鍵は同じ")
        lg = (TMP / "kai_account" / "kai_account.log").read_text(encoding="utf-8").lower()
        mite("@example.com" not in lg and b1 not in lg, "ログにもメールと番号を書かない")

        # 14 連打よけ・1日の上限
        U.s["renda"] = 2
        U.kazoe.d.clear()
        codes = []
        for _ in range(3):
            st, r = await post("/kai/hairu", {"mail": "x@example.com", "bangou": "123456"})
            codes.append(st)
        mite(codes[-1] == 429, "同じ所からの連打は止める")
        U.s["renda"] = 1000
        U.s["mail_jikan"] = 2
        U.kazoe.d.clear()
        cs2 = []
        for _ in range(3):
            mae_ni("many@example.com")
            st, r = await post("/kai/mail", {"mail": "many@example.com"})
            cs2.append(st)
        mite(cs2 == [200, 200, 429], "同じメールへの1時間の上限を超えたら送らない")
        U.s["mail_jikan"] = 1000
        U.s["mail_nichi"] = U.nichi[1]
        st, r = await post("/kai/mail", {"mail": "kyou@example.com"})
        mite(st == 429 and r["err"] == "kyou", "1日の上限を超えたら送らない")
        U.s["mail_nichi"] = 300

        # 15 メールが送れない時
        U.s["mail_shiken_fairu"] = str(TMP / "nai" / "mails.jsonl")   # 書けない所
        try:
            st, r = await post("/kai/mail", {"mail": "fail@example.com"})
        except Exception:
            st, r = 0, {}
        U.s["mail_shiken_fairu"] = str(MAILS)
        mite(st == 503 and r.get("err") == "okurenai" and U.mail_h("fail@example.com") not in U.bangou and U.mail_h("fail@example.com") not in U.okutta, "メールが送れない時は番号を残さない（すぐ送り直せる）")

        # 16 門番のアドオンを通す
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
        st, r = await hairu("beta@example.com", base=MB)
        mite(st == 200 and r["kai_id"] == kid1, "門番の道から、番号を送って入れる（/kai/mail・/kai/hairu）")
        st, r = await post("/kai/hajime/kari", {"kagi": kagi_h}, tok=tok1, base=MB)
        st, r = await post("/kai/kawasu", {"kari": r["kari"], "himitsu": himitsu}, base=MB)
        mite(st == 200 and r["kai_id"] == kid1, "門番の道から引換券を換えられる（/kai/kawasu）")
        async with cs.options(MB + "/kai/mail", headers={"Origin": "https://kailab.co.jp", "Access-Control-Request-Method": "POST"}) as rr:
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
