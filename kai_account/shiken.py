"""KAIアカウントの受け口の試験（メール＋パスワード・入りっぱなし・忘れた時の番号を、本物と同じに通す）。

使い方: python -I -X utf8 shiken.py
  ・内緒の場所は使わない（一時のフォルダに作って、終わったら消す）。
  ・メールは送らない（設定 mail_shiken_fairu のファイルに書かれた番号を読む）。ベータの表も作り物（ファイル）を読む。
  ・パスワードの印（scrypt）は試験だけ軽くする（本物は n=2**15）。
  ・門番のアドオン（mon/kai_account_michi.py）を通しても同じに動くかも見る。
  ・画面の autocomplete がブラウザで本当に効くかは、頭なし Chrome の見本（README「動かす・試す」）で別に見る。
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
PW1, PW2, PW3 = "kai-pass-1234", "atarashii-pw-5678", "mou-hitotsu-9012"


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


def todoita_zenbu() -> list[str]:
    """作り物の郵便受けに届いた番号の全部。"""
    if not MAILS.exists():
        return []
    return [json.loads(x)["bangou"] for x in MAILS.read_text(encoding="utf-8").splitlines() if x.strip()]


def mails_kazu() -> int:
    return len(MAILS.read_text(encoding="utf-8").splitlines()) if MAILS.exists() else 0


async def hontai() -> None:
    (TMP / "beta.json").write_text(json.dumps({"beta@example.com": {"apps": ["kotodama", "enishi"], "kikai": ["android"], "l": "en", "tameshi": False}}))
    settei = {"port": 0, "renda": 1000, "mail_jikan": 1000, "mail_ip_jikan": 1000, "tsukuru_ip_nichi": 1000, "scrypt_n": 2 ** 10,
              "beta_shiken_fairu": str(TMP / "beta.json"), "mail_shiken_fairu": str(MAILS)}
    (TMP / "kai_account").mkdir(parents=True, exist_ok=True)
    (TMP / "kai_account" / "settei.json").write_text(json.dumps(settei))
    server.NAISHO = TMP
    server.OKIBA = TMP / "kai_account"
    server.SETTEI, server.KOUZA = server.OKIBA / "settei.json", server.OKIBA / "kouza.kai"
    server.KOUZA_MOTO, server.DAICHOU_KAGI = server.OKIBA / "kouza.json", server.OKIBA / "secret" / "daichou_kagi.txt"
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

        async def hairu(mail: str, pw: str, app: str = "", base=B):
            return await post("/kai/hairu", {"mail": mail, "password": pw, "app": app}, base=base)

        async def bangou_dasu(mail: str, base=B) -> str:
            mae_ni(mail)
            st, r = await post("/kai/mail", {"mail": mail, "kotoba": "ja"}, base=base)
            assert st == 200, r
            return todoita(mail)["bangou"]

        # 1 公開の鍵
        st, k, hd = await get("/kai/kagi")
        mite(st == 200 and len(k["keys"]) == 1 and k["keys"][0]["crv"] == "Ed25519" and "d" not in k["keys"][0], "公開の鍵（/kai/kagi）は Ed25519 が1つ・内緒の部分は出ない")

        # 2 作る
        st, r = await post("/kai/tsukuru", {"mail": "  Beta@Example.com ", "password": PW1, "app": "kotodama"})
        kid1, tok1, ko1 = r.get("kai_id", ""), r.get("kai_fuda", ""), r.get("koushin", "")
        mite(st == 200 and r["ok"] and kid1.startswith("k_") and len(kid1) == 18 and r["atarashii"] and not r["hajime_zumi"]
             and tok1 and ko1.startswith("kak1."), "メール＋パスワードで作ると kai_id・短い札・更新の札が返る（大文字・空白は直す）")
        mite((r.get("beta") or {}).get("shoki_tester") is True and r["beta"]["apps"] == ["kotodama", "enishi"], "ベータの表にいるメールなら、初期テスターの印と参加したアプリを引き継ぐ")
        st, r = await post("/kai/tsukuru", {"mail": "BETA@example.com", "password": PW3})
        mite(st == 409 and r["err"] == "aru", "同じメールで2つ目は作れない（大文字でも同じメール）")
        st, r = await post("/kai/tsukuru", {"mail": "short@example.com", "password": "1234567"})
        mite(st == 400 and r["err"] == "password_mijikai" and r["min"] == 8, "パスワードは8字以上（7字は断る）")
        st, r = await post("/kai/tsukuru", {"mail": "short@example.com", "password": 12345678})
        mite(st == 400 and r["err"] == "password_mijikai", "パスワードが字でなければ断る")
        for bad in ("", "abc", "a@b", "a b@example.com", "x" * 250 + "@example.com", "<x>@example.com"):
            st, r = await post("/kai/tsukuru", {"mail": bad, "password": PW1})
            mite(st == 400 and r["err"] == "mail", f"メールの形でなければ作らない（{bad[:20]!r}）")
        st, r = await post("/kai/tsukuru", {"mail": "other@example.com", "password": PW1})
        kid2, tok2 = r["kai_id"], r["kai_fuda"]
        mite(st == 200 and kid2 != kid1 and not r.get("beta"), "別のメールは別の人（ベータの表に無ければ印も無い）")
        st, r = await post("/kai/tsukuru", {"mail": "gamen@example.com", "password": PW1, "koushin": False})
        mite(st == 200 and "koushin" not in r and r["kai_fuda"], "koushin:false なら更新の札は出さない（共通の画面の中で使う時）")

        # 3 入る
        st, r = await hairu("beta@example.com", PW1, app="kotodama")
        mite(st == 200 and r["kai_id"] == kid1 and not r["atarashii"] and r["koushin"].startswith("kak1.") and r["koushin"] != ko1,
             "正しいパスワードで入ると、同じ kai_id と新しい札が返る")
        st, r = await hairu("beta@example.com", "chigau-pass")
        mite(st == 401 and r["err"] == "chigau", "パスワードが違えば入れない")
        st, r2 = await hairu("nobody@example.com", PW1)
        mite(st == 401 and r2 == r, "無いメールでも同じ答え（アカウントがあるかを外に見せない）")
        st, r = await post("/kai/hairu", {"mail": "beta@example.com"})
        mite(st == 401 and r["err"] == "chigau", "パスワード無しでは入れない")

        # 4 別のアプリから入っても同じ kai_id
        st, r = await hairu("Beta@Example.com", PW1, app="enishi")
        mite(st == 200 and r["kai_id"] == kid1, "別のアプリ（enishi）から入っても同じ kai_id")

        # 5 まちがいが続いたら待ち
        await post("/kai/tsukuru", {"mail": "matsu@example.com", "password": PW1})
        U.machigai.clear()
        l = []
        for _ in range(5):
            st, r = await hairu("matsu@example.com", "warui-pass-0")
            l.append((st, r["err"]))
        mite(l[:4] == [(401, "chigau")] * 4 and l[4][0] == 429 and l[4][1] == "matsu", f"5回まちがえたら待ち（{l}）")
        st, r = await hairu("matsu@example.com", PW1)
        mite(st == 429 and r["err"] == "matsu" and 850 <= r["ato"] <= 901, f"待ちの間は正しいパスワードでも入れない（あと {r.get('ato')} 秒＝15分）")
        st, r = await hairu("other@example.com", PW1)
        mite(st == 200, "待ちはそのメールだけ（ほかの人は入れる）")
        U.machigai[U.mail_h("matsu@example.com")][1] = time.time() - 1
        st, r = await hairu("matsu@example.com", PW1)
        mite(st == 200, "待ちが明けたら入れる")
        for _ in range(5):
            st, r = await hairu("nobody2@example.com", "x" * 8)
        mite(st == 429 and r["err"] == "matsu", "無いメールも同じに待たせる（あるかを外に見せない）")

        # 6 入りっぱなし：短い札が切れても、更新の札で黙って続く
        p = json.loads(fuda.b64u_d(tok1.split(".")[1]))
        mite(p["exp"] - p["iat"] == 3600, "短い札は1時間（既定）")
        old, _ = fuda.kai_fuda_tsukuru(U.seed, kid1, 3600, ima=time.time() - 7200)
        st, r, _ = await get("/kai/watashi", tok=old)
        mite(st == 401 and r["err"] == "kireta", "切れた短い札では中身を見せない")
        st, r = await post("/kai/koushin", {"koushin": ko1})
        ko1b, tok1b = r.get("koushin", ""), r.get("kai_fuda", "")
        mite(st == 200 and r["kai_id"] == kid1 and ko1b.startswith("kak1.") and ko1b != ko1, "更新の札を出すと、新しい短い札と新しい更新の札が返る")
        st, r, _ = await get("/kai/watashi", tok=tok1b)
        mite(st == 200 and r["kai_id"] == kid1, "新しい短い札でそのまま続けられる（パスワードは打たない）")
        x = U.d["koushin"][hashlib.sha256(ko1b.encode()).hexdigest()]
        mite(x["exp"] - time.time() > 729 * 86400, "更新の札は使うたびに延びる（最後に使ってから2年）")
        st, r = await post("/kai/koushin", {"koushin": "kak1.dekitarame"})
        mite(st == 401 and r["err"] == "koushin", "知らない更新の札は断る")

        # 7 使い回し：古い更新の札がもう一度来たら、その人の更新の札を全部止める
        st, r = await hairu("beta@example.com", PW1)
        ko_betsu = r["koushin"]                         # 別の端末の分
        st, r = await post("/kai/koushin", {"koushin": ko1})   # 使い終えた札をもう一度
        mite(st == 401 and r["err"] == "tometa", "使い終えた更新の札がもう一度来たら断る（盗まれた印）")
        st1, _ = await post("/kai/koushin", {"koushin": ko1b})
        st2, _ = await post("/kai/koushin", {"koushin": ko_betsu})
        mite(st1 == 401 and st2 == 401, "その時は、その人の更新の札を全部止める（ほかの端末の分も）")
        st, r = await hairu("other@example.com", PW1)
        st, r = await post("/kai/koushin", {"koushin": r["koushin"]})
        mite(st == 200, "ほかの人の更新の札は止まらない")
        st, r, _ = await get("/kai/watashi", tok=tok1b)
        mite(st == 200, "短い札は、切れるまでの短い間だけ使える（手元で確かめるため）")

        # 8 出る
        st, r = await hairu("beta@example.com", PW1)
        koA, tokA = r["koushin"], r["kai_fuda"]
        st, r = await hairu("beta@example.com", PW1)
        koB = r["koushin"]
        st, r = await post("/kai/deru", {"koushin": koA})
        mite(st == 200 and r["ok"], "出る（/kai/deru）")
        stA, _ = await post("/kai/koushin", {"koushin": koA})
        stB, _ = await post("/kai/koushin", {"koushin": koB})
        mite(stA == 401 and stB == 401, "出ると、その人の更新の札は全部効かない（次はパスワードから）")
        st, r = await hairu("beta@example.com", PW1)
        koC = r["koushin"]
        st, r = await post("/kai/deru", {}, tok=tokA)
        st2, _ = await post("/kai/koushin", {"koushin": koC})
        mite(st == 200 and st2 == 401, "短い札だけでも出られる")
        st, r = await post("/kai/deru", {"koushin": "kak1.nai"})
        mite(st == 401, "札も更新の札も無ければ断る")

        # 9 忘れた時：メールの番号 → 新しいパスワード
        n0 = mails_kazu()
        st, r = await post("/kai/mail", {"mail": "nobody@example.com", "kotoba": "en"})
        mite(st == 200 and r["ok"] and mails_kazu() == n0, "無いメールには送らないが、答えは同じ（あるかを外に見せない）")
        st, r = await post("/kai/mail", {"mail": " BETA@example.com ", "kotoba": "vi"})
        t = todoita("beta@example.com")
        mite(st == 200 and r["byou"] == 600 and t and len(t["bangou"]) == 6 and t["bangou"].isdigit() and t["kotoba"] == "vi",
             "あるメールには6桁の番号が届く（言葉も渡る）")
        st, r = await post("/kai/mail", {"mail": "beta@example.com"})
        mite(st == 429 and r["err"] == "mada" and 1 <= r["ato"] <= 60, f"同じメールへの送りは1分に1回まで（あと {r.get('ato')} 秒）")
        b1 = t["bangou"]
        st, r = await hairu("beta@example.com", PW1)
        ko_mae = r["koushin"]
        warui = f"{(int(b1) + 1) % 1000000:06d}"
        st, r = await post("/kai/naosu", {"mail": "beta@example.com", "bangou": warui, "password": PW2})
        mite(st == 401 and r["err"] == "chigau" and r["nokori"] == 4, "番号が違えば断り、残りの回数を返す")
        st, r = await post("/kai/naosu", {"mail": "beta@example.com", "bangou": b1, "password": "short"})
        mite(st == 400 and r["err"] == "password_mijikai", "新しいパスワードも8字以上")
        st, r = await post("/kai/naosu", {"mail": "beta@example.com", "bangou": b1, "password": PW2})
        mite(st == 200 and r["kai_id"] == kid1 and r["koushin"].startswith("kak1."), "正しい番号＋新しいパスワードで作り直せて、そのまま入れる")
        ko_ato = r["koushin"]
        st, r = await hairu("beta@example.com", PW1)
        mite(st == 401, "作り直した後は、前のパスワードでは入れない")
        st, r = await hairu("beta@example.com", PW2)
        mite(st == 200 and r["kai_id"] == kid1, "新しいパスワードで入れる（kai_id は同じ）")
        st, _ = await post("/kai/koushin", {"koushin": ko_mae})
        st2, _ = await post("/kai/koushin", {"koushin": ko_ato})
        mite(st == 401 and st2 == 200, "作り直すと前の更新の札は全部止まる（作り直しで出た札は使える）")
        st, r = await post("/kai/naosu", {"mail": "beta@example.com", "bangou": b1, "password": PW3})
        mite(st == 401 and r["err"] == "bangou_nai", "同じ番号は2回使えない（1回きり）")
        # 番号のまちがい5回・時間切れ
        ok_b = await bangou_dasu("other@example.com")
        warui = f"{(int(ok_b) + 1) % 1000000:06d}"
        noko = []
        for _ in range(4):
            st, r = await post("/kai/naosu", {"mail": "other@example.com", "bangou": warui, "password": PW2})
            noko.append(r.get("nokori"))
        st, r = await post("/kai/naosu", {"mail": "other@example.com", "bangou": warui, "password": PW2})
        mite(noko == [4, 3, 2, 1] and r["err"] == "tsukurinaoshi", "番号を5回まちがえたら、その番号は使えない")
        st, r = await post("/kai/naosu", {"mail": "other@example.com", "bangou": ok_b, "password": PW2})
        mite(st == 401 and r["err"] == "bangou_nai", "5回まちがえた後は、正しい番号でも作り直せない")
        ok_b = await bangou_dasu("other@example.com")
        U.bangou[U.mail_h("other@example.com")]["exp"] = time.time() - 1
        st, r = await post("/kai/naosu", {"mail": "other@example.com", "bangou": ok_b, "password": PW2})
        mite(st == 401 and r["err"] == "kireta", "10分たった番号は使えない")
        # 待ちの間でも、番号で作り直せば入れる
        for _ in range(5):
            await hairu("matsu@example.com", "warui-pass-0")
        ok_b = await bangou_dasu("matsu@example.com")
        st, r = await post("/kai/naosu", {"mail": "matsu@example.com", "bangou": ok_b, "password": PW2})
        st2, _ = await hairu("matsu@example.com", PW2)
        mite(st == 200 and st2 == 200, "待ちの間でも、メールの番号で作り直せば入れる（待ちも消える）")

        # 10 わたし・承認
        st, r = await hairu("beta@example.com", PW2)
        tok1 = r["kai_fuda"]
        st, r, _ = await get("/kai/watashi")
        mite(st == 401, "札なしでは中身を見せない")
        bad = tok1[:-4] + ("AAAA" if not tok1.endswith("AAAA") else "BBBB")
        st, r, _ = await get("/kai/watashi", tok=bad)
        mite(st == 401, "書き換えた札では見せない")
        st, r, _ = await get("/kai/watashi", tok=tok1)
        mite(st == 200 and r["kai_id"] == kid1 and r["kotoba"] == "en" and "mail_h" not in r and "mail" not in r and "pw" not in r,
             "札があれば中身を返す（言葉はベータの登録から・メールとパスワードの印は出さない）")
        mite("kotodama" in r["hiraita"] and "enishi" in r["hiraita"], "開いたアプリが残る")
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
        st, r = await hairu("beta@example.com", PW2, app="enishi")
        mite(st == 200 and r["hajime_zumi"], "2つ目のアプリからは『初めての画面』が要らない（hajime_zumi）")
        U.d["hito"][kid2]["shounin"]["doui_v"] = 0
        st, r, _ = await get("/kai/watashi", tok=tok2)
        mite(not r["hajime_zumi"], "承認の文の版が上がったら、もう一度聞く")
        U.d["hito"][kid2]["shounin"]["doui_v"] = 1

        # 11 共通の画面 → 引換券 → アプリが札（短い札＋更新の札）に換える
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
        mite(st == 200 and r["kai_id"] == kid1 and r["kai_fuda"] and r["hajime_zumi"] and r["koushin"].startswith("kak1."),
             "引換券と合言葉で、短い札と更新の札に換えられる")
        st, r = await post("/kai/koushin", {"koushin": r["koushin"]})
        mite(st == 200 and r["kai_id"] == kid1, "引換券でもらった更新の札でも続けられる")
        st, r = await post("/kai/hajime/kari", {"kagi": kagi_h}, tok=tok1)
        k3 = r["kari"]
        U.kari[hashlib.sha256(k3.encode()).hexdigest()]["exp"] = time.time() - 1
        st, r = await post("/kai/kawasu", {"kari": k3, "himitsu": himitsu})
        mite(st == 401, "時間が過ぎた引換券は使えない")

        # 12 アプリの uid と結ぶ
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
        mite(r["apps"] == {"kotodama": "beta-abcd1234"}, "わたしの中身に、結んだアプリの uid が出る")

        # 13 各アプリのサーバーの部品で確かめる
        import kai_fuda
        kf = kai_fuda.KaiFuda(B + "/kai/kagi")
        mite(await asyncio.to_thread(kf.tashikameru, tok1) == kid1, "アプリのサーバー用の部品（buhin/python/kai_fuda.py）で札を確かめられる")
        try:
            await asyncio.to_thread(kf.tashikameru, bad)
            mite(False, "部品は書き換えた札を通さない")
        except kai_fuda.KaiFudaDame:
            mite(True, "部品は書き換えた札を通さない")
        try:
            await asyncio.to_thread(kf.tashikameru, old)
            mite(False, "部品は期限切れの札を通さない")
        except kai_fuda.KaiFudaDame as e:
            mite(str(e) == "kireta", "部品は期限切れの札を通さない（部品は更新の札で取り直す）")
        forged, _ = fuda.kai_fuda_tsukuru(secrets.token_bytes(32), kid1, 30)
        try:
            await asyncio.to_thread(kf.tashikameru, forged)
            mite(False, "部品は別の鍵で作った札を通さない")
        except kai_fuda.KaiFudaDame:
            mite(True, "部品は別の鍵で作った札を通さない")
        mite((KOKO / "ed25519_jun.py").read_bytes() == (KOKO / "buhin" / "python" / "ed25519_jun.py").read_bytes(), "部品に添えた ed25519_jun.py は本体と同じ中身")

        # 14 共通の画面
        kg = "a" * 64
        st, h, hd = await get(f"/kai/hajime?modori=jp.madbro.rokuon%3A%2Fkai&kotoba=vi&kagi={kg}&app=rokuon")
        mite(st == 200 and '"modori": "jp.madbro.rokuon:/kai"' in h and '"kotoba": "vi"' in h and f'"kagi": "{kg}"' in h and '"app": "rokuon"' in h
             and "frame-ancestors 'none'" in hd.get("Content-Security-Policy", ""),
             "共通の画面：決めた戻り先・言葉・kagi・アプリの名前が入る・よその枠に入れない")
        for bad_m in ("https://evil.example/", "https://kailab.co.jp.evil.example/", "javascript:alert(1)", "http://localhost.evil.example/"):
            st, h2, _ = await get("/kai/hajime?modori=" + bad_m)
            mite('"modori": ""' in h2, f"知らない戻り先は使わない（{bad_m}）")
        st, h2, _ = await get("/kai/hajime?modori=%22%3C/script%3E&kagi=%3Cx")
        mite("</script><" not in h2.replace("</script>\n</body>", "") and '"kagi": ""' in h2, "戻り先や kagi に字を混ぜても頁が壊れない")
        mite(all(f"{l}: {{" in h for l in ("ja", "en", "zh", "ko", "es", "vi")), "共通の画面は6か国語")
        bun = "協力を選んだ会話（声と文字）は、名前などを消したうえで、AI づくり・言葉の研究・音楽などの素材をはじめ、さまざまな用途で使える形でお預かりし、必要としている所へ届けます。その収益は協力した方へのお礼に回します。いつでも切れます"
        mite(bun in h, "承認の文は、決まった文のまま（版1）")
        mite(h.count('autocomplete="username"') == 4 and h.count('autocomplete="current-password"') == 1 and h.count('autocomplete="new-password"') == 2
             and 'autocomplete="one-time-code"' in h, "画面の欄：メール＝username・入る＝current-password・作る／作り直す＝new-password・番号＝one-time-code")
        mite(all(w not in h for w in ("appleid", "id_token", "accounts.google")), "画面に Google・Apple の入り方は無い")
        mite("koushin: false" in h and "localStorage" not in h, "画面は更新の札を持たない（アプリへは引換券で渡す）")

        # 15 しまってある物
        kb = (TMP / "kai_account" / "kouza.kai").read_bytes()
        mite(kb[:4] == b"KAI1" and b"hito" not in kb and b"scrypt" not in kb and not (TMP / "kai_account" / "kouza.json").exists(),
             "台帳（kouza.kai）は暗号化して置く（中の字が見えない・平文の kouza.json は無い）")
        raw_k = json.dumps(U.daichou.yomu(), ensure_ascii=False, indent=1)
        mite(U.daichou.yomu()["hito"][kid1]["mail"] == "beta@example.com" and U.d["mail"].get(U.mail_h("beta@example.com")) == kid1
             and "kai_fuda" not in raw_k and "eyJ" not in raw_k, "台帳（開いた中身）にはメールを元の字で持つ（探すのは HMAC の印）・札は残さない")
        mite(all(p_ not in raw_k for p_ in (PW1, PW2, PW3)) and '"k": "scrypt"' in raw_k, "台帳にパスワードは残さない（scrypt の印だけ）")
        mite("kak1." not in raw_k, "台帳に更新の札そのものは残さない（印だけ）")
        mite(all(b not in raw_k for b in (b1, ok_b)), "台帳に番号は残さない")
        s1 = U.d["hito"][kid1]["pw"]["s"]
        s2 = U.d["hito"][kid2]["pw"]["s"]
        mite(s1 != s2 and len(s1) == 32, "パスワードの印は人ごとに別の塩")
        mite(not any(len(v["h"]) != 64 or "bangou" in v for v in U.bangou.values()), "手元の番号も印（ハッシュ）だけで持つ")
        U2 = server.Uke()
        mite(U2.d["hito"][kid1]["yobina"] == "たろうb" and U2.seed == U.seed and U2.d["koushin"] == U.d["koushin"], "起こし直しても中身・署名の鍵・更新の札の台帳は同じ")
        lg = (TMP / "kai_account" / "kai_account.log").read_text(encoding="utf-8").lower()
        mite("@example.com" not in lg and b1 not in lg and PW1 not in lg and "kak1." not in lg, "ログにメール・番号・パスワード・更新の札を書かない")
        mite(server.KITEI["scrypt_n"] == 2 ** 15 and server.KITEI["machigai_kai"] == 5 and server.KITEI["machigai_byou"] == 900
             and server.KITEI["fuda_byou"] == 3600 and server.KITEI["koushin_hi"] == 730, "本物の既定：scrypt n=2**15・5回で15分・短い札1時間・更新の札2年")

        # 16 連打よけ・上限
        U.s["renda"] = 2
        U.kazoe.d.clear()
        codes = []
        for _ in range(3):
            st, r = await hairu("x@example.com", "12345678")
            codes.append(st)
        mite(codes[-1] == 429 and r["err"] == "renda", "同じ所からの連打は止める")
        U.s["renda"] = 1000
        U.s["tsukuru_ip_nichi"] = 1
        U.kazoe.d.clear()
        st1, _ = await post("/kai/tsukuru", {"mail": "ip1@example.com", "password": PW1})
        st2, r = await post("/kai/tsukuru", {"mail": "ip2@example.com", "password": PW1})
        mite(st1 == 200 and st2 == 429, "同じ所から1日に作れる数に上限がある")
        U.s["tsukuru_ip_nichi"] = 1000
        U.s["mail_jikan"] = 2
        U.kazoe.d.clear()
        cs2 = []
        for _ in range(3):
            mae_ni("other@example.com")
            st, r = await post("/kai/mail", {"mail": "other@example.com"})
            cs2.append(st)
        mite(cs2 == [200, 200, 429], "同じメールへの1時間の上限を超えたら送らない")
        U.s["mail_jikan"] = 1000
        U.s["mail_nichi"] = U.nichi[1]
        mae_ni("matsu@example.com")
        st, r = await post("/kai/mail", {"mail": "matsu@example.com"})
        mite(st == 429 and r["err"] == "kyou", "1日の上限を超えたら送らない")
        U.s["mail_nichi"] = 300

        # 17 メールが送れない時
        U.s["mail_shiken_fairu"] = str(TMP / "nai" / "mails.jsonl")   # 書けない所
        mae_ni("ip1@example.com")
        try:
            st, r = await post("/kai/mail", {"mail": "ip1@example.com"})
        except Exception:
            st, r = 0, {}
        U.s["mail_shiken_fairu"] = str(MAILS)
        mh = U.mail_h("ip1@example.com")
        mite(st == 503 and r.get("err") == "okurenai" and mh not in U.bangou and mh not in U.okutta, "メールが送れない時は番号を残さない（すぐ送り直せる）")

        # 19 退会
        st, r = await post("/kai/tsukuru", {"mail": "taikai@example.com", "password": PW1, "app": "kotodama"})
        kidT, tokT = r["kai_id"], r["kai_fuda"]
        st, r = await post("/kai/watashi", {"yobina": "やめるさん", "seibetsu": "onna", "shounin": {"kyouryoku": True}}, tok=tokT)
        st, r = await post("/kai/watashi/musubu", {"app": "kotodama", "uid": "taikai-uid-1"}, tok=tokT, hdr=H)
        mite(st == 200, "退会の試験：作って・呼び名を入れて・アプリと結ぶ")
        st, r = await hairu("taikai@example.com", PW1)
        koT = r["koushin"]
        st, r = await post("/kai/taikai", {"password": PW1})
        mite(st == 401 and r["err"] == "fuda_nai", "札なしでは退会できない")
        st, r = await post("/kai/taikai", {"password": "chigau-pass-0"}, tok=tokT)
        mite(st == 401 and r["err"] == "chigau" and kidT in U.d["hito"], "パスワードが違えば退会しない（本人の確かめ）")
        st, r = await post("/kai/taikai", {}, tok=tokT)
        mite(st == 401 and r["err"] == "chigau", "パスワード無しでは退会しない")
        U.machigai.clear()
        st, r = await post("/kai/taikai", {"password": PW1}, tok=tokT)
        mite(st == 200 and r["ok"], "札＋正しいパスワードで退会できる（/kai/taikai）")
        mite(kidT not in U.d["hito"] and U.mail_h("taikai@example.com") not in U.d["mail"]
             and "kotodama:taikai-uid-1" not in U.d["app_uid"] and not any(v["kai_id"] == kidT for v in U.d["koushin"].values()),
             "退会すると、台帳からその人・メールの印・アプリとの結び・更新の札が全部消える")
        st, r = await hairu("taikai@example.com", PW1)
        mite(st == 401, "退会した後は入れない")
        st, r = await post("/kai/koushin", {"koushin": koT})
        mite(st == 401, "退会した後は更新の札も効かない")
        st, r, _ = await get("/kai/watashi", tok=tokT)
        mite(st == 401 and r["err"] == "hito_nai", "退会した後は、残っていた短い札でも中身を見せない")
        st, r, _ = await get("/kai/watashi/dare?app=kotodama&uid=taikai-uid-1", hdr=H)
        mite(st == 200 and r["kai_id"] is None, "退会した後は、アプリの uid から引いても誰でもない")
        d_mae = json.loads(server.kakushi.hiraku(U.daichou.kagi(), (TMP / "kai_account" / "kouza.kai.1").read_bytes(), b":kouza"))
        mite(kidT not in d_mae["hito"], "1つ前の控え（kouza.kai.1）からも退会した人は消えている")
        st, r = await post("/kai/tsukuru", {"mail": "taikai@example.com", "password": PW2})
        mite(st == 200 and r["kai_id"] != kidT, "退会したメールで、新しく作り直せる（別の kai_id）")
        await post("/kai/taikai", {"password": PW2}, tok=r["kai_fuda"])

        # 19b 声の倉庫の読む口（127.0.0.1 だけ・門番には載せない）
        KK = "kura-kagi-shiken"
        U.s["kura"] = {"kagi_h": hashlib.sha256(KK.encode()).hexdigest()}
        KH = {"X-Kura-Kagi": KK}
        st, r, _ = await get("/kura/hito")
        mite(st == 403, "倉庫の鍵なしでは読めない")
        st, r, _ = await get("/kura/hito", hdr={"X-Kura-Kagi": "chigau"})
        mite(st == 403, "違う鍵では読めない")
        st, r, _ = await get("/kura/hito", hdr=dict(KH, **{"X-KAI-IP": "1.2.3.4"}))
        mite(st == 403, "門番を通って来た印があれば、鍵が合っても読めない")
        zen, t_, pages = [], "", 0
        st, r, _ = await get("/kura/hito?kazu=2&tsugi=dame!", hdr=KH)
        mite(st == 400, "tsugi の形が違えば断る")
        for _ in range(50):
            st, r, _ = await get("/kura/hito?kazu=2" + (f"&tsugi={t_}" if t_ else ""), hdr=KH)
            if st != 200:
                break
            zen += r["hito"]
            pages += 1
            t_ = r["tsugi"]
            if not t_:
                break
        ids = [x["kai_id"] for x in zen]
        tsu = [x["tsukutta"] for x in zen]
        mite(st == 200 and r["zen"] == len(U.d["hito"]) and sorted(ids) == sorted(U.d["hito"]) and len(set(ids)) == len(ids) and pages >= 3
             and tsu == sorted(tsu), f"全員：kazu 件ずつ tsugi で続けると、全員が作った日の順に1回ずつ出る（{len(ids)}人・{pages}回）")
        mite(kidT not in ids, "退会した人は出ない")
        x1 = next(x for x in zen if x["kai_id"] == kid1)
        mite(set(x1) == {"kai_id", "mail", "yobina", "seibetsu", "nendai", "kotoba", "apps", "shounin", "tsukutta", "saigo"}
             and x1["mail"] == "beta@example.com" and x1["yobina"] == "たろうb" and x1["shounin"]["kyouryoku"] is True and x1["shounin"]["doui_v"] == 1,
             "1人分は kai_id・メール（元の字）・呼び名・性別・年代・言葉・アプリ・承認・作った日・最後に入った日")
        ap = {a["app"]: a["musunda"] for a in x1["apps"]}
        mite("enishi" in ap and ap["enishi"] is None and ap.get("kotodama"), "アプリは名前と結んだ日（結んでいなければ null）")
        jj = json.dumps(zen, ensure_ascii=False)
        mite(all(w not in jj for w in ('"pw"', "scrypt", "mail_h", "kak1.", "koushin")), "パスワードの印・更新の札・HMAC の印は出さない")
        st, r, _ = await get(f"/kura/hito/{kid1}", hdr=KH)
        mite(st == 200 and r["hito"] == x1, "1人：/kura/hito/<kai_id>")
        st, r, _ = await get("/kura/hito/k_nainainainainainai", hdr=KH)
        st2, r2, _ = await get(f"/kura/hito/{kidT}", hdr=KH)
        mite(st == 404 and st2 == 404, "いない人・退会した人は 404")
        st, r, _ = await get("/kura/hito?kazu=501", hdr=KH)
        st2, r2, _ = await get("/kura/hito?kazu=500", hdr=KH)
        mite(st == 400 and st2 == 200, "kazu は500まで")
        lgk = (TMP / "kai_account" / "kai_account.log").read_text(encoding="utf-8")
        mite("倉庫が 2 件読んだ" in lgk and "倉庫が 1 件読んだ" in lgk, "記録には「倉庫が N 件読んだ」だけを書く")

        # 20 台帳の暗号化
        import kakushi
        c, t = kakushi._gcm(b"\0" * 32, b"\0" * 12, b"\0" * 16, b"", None)
        mite(c.hex() == "cea7403d4d606b6e074ec5d3baf39d18" and t.hex() == "d0d1c8a799996bf0265b98b5d48ab919",
             "暗号（AES-256-GCM）が決まりの答え（NIST の見本）と同じ")
        kg = U.daichou.kagi()
        try:
            kakushi.hiraku(kg, kb[:-1] + bytes([kb[-1] ^ 1]), b":kouza")
            mite(False, "1字でも書き換えた台帳は開かない")
        except kakushi.KakushiDame:
            mite(True, "1字でも書き換えた台帳は開かない")
        try:
            kakushi.hiraku(secrets.token_bytes(32), kb, b":kouza")
            mite(False, "違う鍵では台帳は開かない")
        except kakushi.KakushiDame:
            mite(True, "違う鍵では台帳は開かない")
        kp = TMP / "kai_account" / "secret" / "daichou_kagi.txt"
        mite(len(kg) == 32 and kp.read_text().strip() == kg.hex() and not hasattr(kakushi, "dpapi_tsutsumu"),
             "台帳の鍵は secret の鍵ファイルに別置き（PC に縛らない・DPAPI は使わない）")
        # 別の PC：台帳と鍵ファイルだけを、まっさらな所へ写して開ける
        bp = TMP / "betsu_pc"
        (bp / "secret").mkdir(parents=True)
        shutil.copy2(TMP / "kai_account" / "kouza.kai", bp / "kouza.kai")
        shutil.copy2(kp, bp / "secret" / "daichou_kagi.txt")
        mite(kakushi.Daichou(bp / "kouza.kai", bp / "secret" / "daichou_kagi.txt").yomu()["hito"].keys() == U.d["hito"].keys(),
             "台帳と鍵ファイルを別の所（別の PC と同じ）へ写せば、そのまま開ける")
        # 前の形（2213cd1・DPAPI で包んだ鍵）から鍵ファイルへ移す
        import ctypes
        from ctypes import wintypes

        class BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

        def tsutsumu(b, ent=b"kai_account:daichou_kagi:v1"):
            ib, eb = ctypes.create_string_buffer(b, len(b)), ctypes.create_string_buffer(ent, len(ent))
            o = BLOB()
            assert ctypes.WinDLL("crypt32").CryptProtectData(ctypes.byref(BLOB(len(b), ctypes.cast(ib, ctypes.POINTER(ctypes.c_ubyte)))), None,
                                                              ctypes.byref(BLOB(len(ent), ctypes.cast(eb, ctypes.POINTER(ctypes.c_ubyte)))),
                                                              None, None, 1, ctypes.byref(o))
            return ctypes.string_at(o.pbData, o.cbData)
        dp = TMP / "dpapi_mae"
        (dp / "secret").mkdir(parents=True)
        k0 = secrets.token_bytes(32)
        tsutsumu_mae = tsutsumu(k0)
        kouza_mae = kakushi.fuu(k0, json.dumps({"hito": {"k_mae": {"mail": "mae@example.com"}}}).encode(), b":kouza")
        (dp / "secret" / "daichou_kagi.dpapi").write_bytes(tsutsumu_mae)
        (dp / "kouza.kai").write_bytes(kouza_mae)
        dd0 = kakushi.Daichou(dp / "kouza.kai", dp / "secret" / "daichou_kagi.txt").yomu()
        mite(dd0["hito"]["k_mae"]["mail"] == "mae@example.com" and (dp / "secret" / "daichou_kagi.txt").read_text().strip() == k0.hex()
             and not (dp / "secret" / "daichou_kagi.dpapi").exists() and (dp / "secret" / "daichou_kagi.dpapi.moto").exists(),
             "本番の前の形（DPAPI の鍵）は、初めて開く時に鍵ファイルへ移る（前の物は .moto に退かす）")
        bk = list((dp / "_bak").glob("dpapi_*"))
        mite(len(bk) == 1 and (bk[0] / "daichou_kagi.dpapi").read_bytes() == tsutsumu_mae and (bk[0] / "kouza.kai").read_bytes() == kouza_mae,
             "① 移す前の台帳と daichou_kagi.dpapi は _bak に写して残す")
        # ② 新しい鍵で台帳が開けなければ、何も変えずに元の形のまま
        dq = TMP / "dpapi_dame"
        (dq / "secret").mkdir(parents=True)
        (dq / "secret" / "daichou_kagi.dpapi").write_bytes(tsutsumu(secrets.token_bytes(32)))
        (dq / "kouza.kai").write_bytes(kakushi.fuu(secrets.token_bytes(32), b"{}", b":kouza"))
        dcq = kakushi.Daichou(dq / "kouza.kai", dq / "secret" / "daichou_kagi.txt")
        try:
            dcq.yomu()
            ok_q = False
        except kakushi.KakushiDame:
            ok_q = True
        mite(ok_q and dcq.utsushi == "dame" and not (dq / "secret" / "daichou_kagi.txt").exists() and (dq / "secret" / "daichou_kagi.dpapi").exists(),
             "② 新しい鍵で台帳が読めなければ切り替えない（鍵ファイルを置かず、DPAPI の鍵のまま・台帳も触らない）")
        # ③ 受け口が起きた時に移したら、G: の鍵の控えを書き直して記録に1行
        ds = TMP / "dpapi_server" / "kai_account"
        (ds / "secret").mkdir(parents=True)
        k9 = secrets.token_bytes(32)
        (ds / "secret" / "daichou_kagi.dpapi").write_bytes(tsutsumu(k9))
        (ds / "kouza.kai").write_bytes(kakushi.fuu(k9, json.dumps({"hito": {}, "mail": {}, "app_uid": {}, "koushin": {}}).encode(), b":kouza"))
        (ds / "secret" / "kai_sign.json").write_text((TMP / "kai_account" / "secret" / "kai_sign.json").read_text())
        (ds / "settei.json").write_text(json.dumps({"hikae_basho": str(ds.parent / "G" / "KAIアカウント控え"), "kagi_hikae_basho": str(ds.parent / "G" / "_鍵控え_KAIアカウント")}))
        mae_k = {n_: getattr(server, n_) for n_ in ("OKIBA", "SETTEI", "KOUZA", "KOUZA_MOTO", "DAICHOU_KAGI", "HIMITSU", "LOG")}
        server.OKIBA, server.SETTEI, server.KOUZA, server.KOUZA_MOTO = ds, ds / "settei.json", ds / "kouza.kai", ds / "kouza.json"
        server.DAICHOU_KAGI, server.HIMITSU, server.LOG = ds / "secret" / "daichou_kagi.txt", ds / "secret" / "kai_sign.json", ds / "kai_account.log"
        try:
            server.Uke()
        finally:
            for n_, v_ in mae_k.items():
                setattr(server, n_, v_)
        lgs = (ds / "kai_account.log").read_text(encoding="utf-8")
        kj9 = json.loads((ds.parent / "G" / "_鍵控え_KAIアカウント" / "KAIアカウント鍵.json").read_text(encoding="utf-8"))
        mite("DPAPI の形から鍵ファイルの形へ移した" in lgs and "G: の鍵の控えを新しい形（鍵ファイル）に書き直した" in lgs
             and kj9["katachi"] == "kagi_fairu" and kj9["daichou_kagi"] == k9.hex() and (ds / "secret" / "daichou_kagi.txt").exists(),
             "③ 受け口が起きて移した時は、G: の鍵の控えを新しい形に書き直し、記録に残す")
        # 途中で落ちても前の台帳が残る
        mae = (TMP / "kai_account" / "kouza.kai").read_bytes()
        moto_replace = kakushi.os.replace

        def ochiru(*a):
            raise OSError("試験：ここで落ちた")
        kakushi.os.replace = ochiru
        U.d["hito"][kid1]["yobina"] = "おちる途中"
        try:
            U.hozon()
            ochita = False
        except OSError:
            ochita = True
        kakushi.os.replace = moto_replace
        tmpf = TMP / "kai_account" / "kouza.kai.tmp"
        tb = tmpf.read_bytes() if tmpf.exists() else b""
        mite(ochita and (TMP / "kai_account" / "kouza.kai").read_bytes() == mae, "書く途中で落ちても、前の台帳がそのまま残る（.tmp → os.replace）")
        mite(tb[:4] == b"KAI1" and "おちる途中".encode() not in tb and b"hito" not in tb, "書きかけの一時ファイルも暗号化したまま（平文はディスクに出ない）")
        mite(server.Uke().d["hito"][kid1]["yobina"] == "たろうb", "落ちた後に起こし直すと、前の台帳で動く")
        U.d["hito"][kid1]["yobina"] = "たろうb"
        U.hozon()
        mite(not tmpf.exists(), "次にうまく書けたら一時ファイルは残らない")
        # 開けない台帳では起きない（空で上書きしない）
        (TMP / "kai_account" / "kouza.kai").write_bytes(mae[:-1] + bytes([mae[-1] ^ 1]))
        try:
            server.Uke()
            mite(False, "壊れた台帳では受け口は起きない（空の台帳で上書きしない）")
        except Exception:
            mite(True, "壊れた台帳では受け口は起きない（空の台帳で上書きしない）")
        U.hozon()
        # 台帳があるのに鍵が無い時は、新しい鍵を作らない
        kp.rename(kp.with_suffix(".bak"))
        try:
            kakushi.Daichou(TMP / "kai_account" / "kouza.kai", kp).yomu()
            mite(False, "台帳があるのに鍵が無い時は、新しい鍵を作らずに止まる")
        except kakushi.KakushiDame:
            mite(not kp.exists(), "台帳があるのに鍵が無い時は、新しい鍵を作らずに止まる")
        kp.with_suffix(".bak").rename(kp)
        # 前の形（平文の kouza.json）から移す
        ut = TMP / "utsusu"
        ut.mkdir()
        (ut / "kouza.json").write_text(json.dumps({"hito": {"k_x": {"yobina": "まえのひと"}}}, ensure_ascii=False), encoding="utf-8")
        (ut / "kouza.json.1").write_text("{}", encoding="utf-8")
        dc = kakushi.Daichou(ut / "kouza.kai", ut / "secret" / "k.txt", ut / "kouza.json")
        dd = dc.yomu()
        dc.kaku(dd)
        mite(dd["hito"]["k_x"]["yobina"] == "まえのひと" and not (ut / "kouza.json").exists() and not (ut / "kouza.json.1").exists()
             and "まえのひと".encode() not in (ut / "kouza.kai").read_bytes() and dc.yomu() == dd,
             "前の平文の台帳は、次に書く時に暗号化へ移して平文を消す")

        # 21 しまってある物を全部調べる（台帳・1つ前・一時・記録・鍵）
        mitai = [m_.encode() for m_ in ("beta@example.com", "other@example.com", "taikai@example.com", "matsu@example.com", "mon@example.com",
                                        PW1, PW2, PW3, "たろう", "はな", "やめるさん", "kak1.", "eyJ")]
        mieta = []
        for f_ in (TMP / "kai_account").rglob("*"):
            if f_.is_file():
                b_ = f_.read_bytes()
                if f_.name == "settei.json":
                    continue
                for w_ in mitai:
                    if w_ in b_ or (f_.suffix in (".log", ".json") and w_.lower() in b_.lower()):
                        mieta.append((f_.name, w_.decode()))
        mite(not mieta, f"受け口の置き場のどのファイルにも、メール・パスワード・呼び名・札の字は無い（{mieta[:3]}）")

        # 22 毎日の控え
        import hikae as hk
        sj = json.loads((TMP / "kai_account" / "settei.json").read_text())
        sj.update({"hikae_basho": str(TMP / "G" / "KAIアカウント控え"), "kagi_hikae_basho": str(TMP / "G" / "KAIアカウント鍵")})
        (TMP / "kai_account" / "settei.json").write_text(json.dumps(sj))
        hk.OKIBA = TMP / "kai_account"
        hp = hk.basho()
        moto_ima = hk.ima
        for i in range(9):
            hk.ima = lambda i=i: server.dt.datetime(2026, 12, 1 + i, 4, 20, tzinfo=server.JST)
            kk = hk.hikae(hp)
        hk.ima = moto_ima
        l = sorted(p_.name for p_ in hp["hikae"].glob("kai_hikae_*.kai"))
        mite(l == [f"kai_hikae_202612{d:02d}.kai" for d in range(3, 10)] and kk["keshita"] == 1, f"控えは毎日1つ・新しい物から7つ残し、古い物は消す（{l[0]}〜{l[-1]}）")
        hb = (hp["hikae"] / l[-1]).read_bytes()
        mite(hb[:4] == b"KAI1" and not any(w_ in hb for w_ in mitai) and b"hito" not in hb, "控えも暗号化したまま（中の字が見えない）")
        m_ = json.loads(kakushi.hiraku(kg, hb, b":hikae"))
        mite(m_["kouza"]["hito"].keys() == U.daichou.yomu()["hito"].keys() and m_["settei"]["port"] == 0, "控えを開くと、台帳と設定がそろっている")
        kq = hp["kagi_hikae"] / "KAIアカウント鍵.json"
        kj = json.loads(kq.read_text(encoding="utf-8"))
        mite(kq.parent != hp["hikae"] and not list(hp["hikae"].glob("*鍵*")) and bytes.fromhex(kj["daichou_kagi"]) == kg
             and kj["kai_sign"]["seed"] == U.h["seed"], "鍵の控え（台帳の鍵・署名の鍵）は、台帳の控えとは別のフォルダに置く")
        mite(not kk["kagi_kaita"], "鍵の控えは変わった時だけ書き直す")
        lg2 = (TMP / "kai_account" / "kai_account.log").read_text(encoding="utf-8")
        mite("控えを置いた（" in lg2 and kj["daichou_kagi"] not in lg2, "控えを置いたことを記録に残す（鍵は書かない）")
        hp2 = dict(hp, kagi_hikae=hp["hikae"])
        try:
            hk.hikae(hp2)
            mite(False, "鍵と台帳の控えを同じ場所にしようとすると断る")
        except kakushi.KakushiDame:
            mite(True, "鍵と台帳の控えを同じ場所にしようとすると断る")
        # 新しいPCに戻す（別の置き場で）
        np_ = TMP / "atarashii_pc" / "kai_account"
        hn = dict(hp, okiba=np_, kouza=np_ / "kouza.kai", moto=np_ / "kouza.json", kagi=np_ / "secret" / "daichou_kagi.txt",
                  sign=np_ / "secret" / "kai_sign.json", settei=np_ / "settei.json", log=np_ / "kai_account.log")
        np_.mkdir(parents=True)
        hk.kagi_modosu(str(kq), hn)
        hk.modosu(str(hp["hikae"] / l[-1]), hn)
        U3 = kakushi.Daichou(hn["kouza"], hn["kagi"]).yomu()
        sg = json.loads(hn["sign"].read_text())
        mite(U3["hito"].keys() == U.daichou.yomu()["hito"].keys() and sg["shio"] == U.h["shio"],
             "新しいPCで、鍵の控え → 台帳の控えの順に戻すと、同じ台帳と署名の鍵になる")
        bp2 = TMP / "betsu_pc2"
        bp2.mkdir()
        shutil.copy2(hp["hikae"] / l[-1], bp2 / "hikae.kai")
        k2 = bytes.fromhex(json.loads(kq.read_text(encoding="utf-8"))["daichou_kagi"])
        m2 = json.loads(kakushi.hiraku(k2, (bp2 / "hikae.kai").read_bytes(), b":hikae"))
        mite(m2["kouza"]["hito"].keys() == U.daichou.yomu()["hito"].keys(), "控えのファイルと鍵の控えだけがあれば、どこでも開ける（PC に縛らない）")
        try:
            hk.modosu(str(hp["hikae"] / l[-1]), hn)
            mite(False, "台帳がもうある所へは戻さない（上書きしない）")
        except SystemExit:
            mite(True, "台帳がもうある所へは戻さない（上書きしない）")

        # 18 門番のアドオンを通す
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
        st, r = await post("/kai/tsukuru", {"mail": "mon@example.com", "password": PW1}, base=MB)
        mite(st == 200 and r["koushin"], "門番の道から作れる（/kai/tsukuru）")
        st, r = await hairu("mon@example.com", PW1, base=MB)
        mite(st == 200 and r["koushin"], "門番の道から入れる（/kai/hairu）")
        st, r = await post("/kai/koushin", {"koushin": r["koushin"]}, base=MB)
        mite(st == 200 and r["koushin"], "門番の道から続けられる（/kai/koushin）")
        b = await bangou_dasu("mon@example.com", base=MB)
        st, r = await post("/kai/naosu", {"mail": "mon@example.com", "bangou": b, "password": PW2}, base=MB)
        mite(st == 200, "門番の道から作り直せる（/kai/mail・/kai/naosu）")
        st, r = await post("/kai/deru", {"koushin": r["koushin"]}, base=MB)
        mite(st == 200, "門番の道から出られる（/kai/deru）")
        st, r = await post("/kai/tsukuru", {"mail": "mon-taikai@example.com", "password": PW1}, base=MB)
        st, r = await post("/kai/taikai", {"password": PW1}, tok=r["kai_fuda"], base=MB)
        mite(st == 200 and r["ok"], "門番の道から退会できる（/kai/taikai）")
        st, r, _ = await get("/kura/hito", hdr=KH, base=MB)
        st2, r2, _ = await get(f"/kura/hito/{kid1}", hdr=KH, base=MB)
        mite(st == 404 and st2 == 404, "声の倉庫の口は門番の道には無い（外からは 404）")
        st, r, _ = await get("/kai/watashi", tok=tok1, base=MB)
        mite(st == 200 and r["kai_id"] == kid1, "門番の道を通しても札で中身が見られる")
        st, r = await post("/kai/hajime/kari", {"kagi": kagi_h}, tok=tok1, base=MB)
        st, r = await post("/kai/kawasu", {"kari": r["kari"], "himitsu": himitsu}, base=MB)
        mite(st == 200 and r["kai_id"] == kid1, "門番の道から引換券を換えられる（/kai/kawasu）")
        async with cs.options(MB + "/kai/koushin", headers={"Origin": "https://kailab.co.jp", "Access-Control-Request-Method": "POST"}) as rr:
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

        # 23 記録（kai_account.log）に、作る・入る・まちがい・作り直し・出る・退会を一通り流した後でも、メール・呼び名・パスワード・札・番号が無い
        lg = (TMP / "kai_account" / "kai_account.log").read_text(encoding="utf-8")
        ban = [b_ for b_ in todoita_zenbu()]
        nai = [w_ for w_ in ("@example.com", "@", PW1, PW2, PW3, "たろう", "はな", "やめるさん", "kak1.", "eyJ", "Bearer") + tuple(ban) if w_.lower() in lg.lower()]
        aru = all(w_ in lg for w_ in ("を作った", "のパスワードを作り直した", "が出た", "が退会した", "まちがいが続いた"))
        mite(not nai and aru, f"記録に、作る・作り直し・出る・退会・まちがいは残るが、メール・呼び名・パスワード・札・番号の字は無い（{nai[:3]}）")
        # 本番の設定：試験用のファイルが空
        hon = Path(r"C:/cl/kai_shain_private") / "kai_account" / "settei.json"
        hs = dict(server.KITEI)
        if hon.exists():
            hs.update(json.loads(hon.read_text(encoding="utf-8")))
        mite(hs.get("mail_shiken_fairu") == "" and hs.get("beta_shiken_fairu") == "" and hs.get("scrypt_n") == 2 ** 15,
             "本番の設定：mail_shiken_fairu・beta_shiken_fairu が空（メールは本物で送り、ベータは本物の表を見る）・scrypt は本物の重さ")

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
