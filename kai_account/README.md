# KAIアカウントの受け口（コア）

1つ作れば、KAI の全部のアプリ（言霊・独壇場・縁ything・バベル・弁天・声の倉庫）で使えるアカウント。
パスワードは無く、Google か Apple のボタン1つで作れて、入れる。呼び名・性別・言葉と「AI 学習と還元の承認」は、最初の1回だけ聞く。

> ★原点（社長・2026-11-30）「…KAI のさ、アカウントを作ってさ、それを登録すれば、もうあと他のアプリに全部利用できるってやり方がいいんじゃないかな。」
> 「後ほどさ、お金とかでさ、還元するってなった時にさ、Google アカウント登録とかもさしといた方がいいのかな。」

## 流れ

```
アプリ ──Google/Apple のボタン──▶ 本人の印（ID トークン）
アプリ ──POST /kai/hairu {saki, id_token, nonce, app}──▶ 受け口：印を確かめる → kai_id → KAI の札（1年もつ・Ed25519 の署名つき）
       （初めての人だけ）/kai/hajime?modori=<アプリへ戻る口>#fuda=<札> を開く → 呼び名・性別・言葉・年代・承認を1回 → アプリへ戻る
アプリ ──札──▶ そのアプリのサーバー：/kai/kagi の公開の鍵で手元で確かめる（毎回受け口に聞かない）
       サーバー ──POST /kai/watashi/musubu {app, uid}（札＋アプリの鍵）──▶ 今の uid を kai_id に結ぶ（今まで溜めた物・点数はそのまま）
```

- **kai_id**：`k_` ＋16字。最初に入った Google か Apple の「その人だけの番号」から作る。同じ**確かめ済み**のメールで Apple（または Google）からも入ると、同じ1人に結ぶ。
- **ベータとのつなぎ**：初めて入った時、そのメールがベータの受付の表にあれば、初期テスターの印と参加したアプリを引き継ぐ（言葉も、まだ決めていなければ表の言葉に）。
- **持つ物**：呼び名・性別・言葉・年代・承認（AI 学習・還元・版・日時）・ベータの印・結んだアプリの uid。メールは字のままは持たない（結ぶための印だけ）。
- **お金の受け取り先は持たない**。還元を始める時に、1回だけ聞く欄を足す。

## 道（受け口の住所の下）

| 道 | 誰が | 中身 |
|---|---|---|
| `POST /kai/hairu` | アプリ | `{saki: "google"\|"apple", id_token, nonce?, app?}` → `{kai_fuda, kai_id, exp, hajime_zumi, beta}` |
| `GET /kai/kagi` | アプリのサーバー | KAI の札を確かめる公開の鍵（JWKS・Ed25519）。1時間覚えてよい |
| `GET /kai/watashi` | アプリ（札） | 呼び名・性別・言葉・年代・承認・ベータの印・結んだアプリ |
| `POST /kai/watashi` | アプリ（札） | `{yobina, seibetsu: otoko\|onna\|sonota\|kotaenai, kotoba: ja\|en\|zh\|ko\|es\|vi, nendai: ""\|10…70, shounin: {ai_gakushuu, kangen}}` |
| `POST /kai/watashi/musubu` | アプリのサーバー（札＋アプリの鍵） | `{app, uid}` 今の uid を kai_id に結ぶ。別の人がもう結んだ uid は 409 |
| `GET /kai/watashi/dare?app=&uid=` | アプリのサーバー（アプリの鍵） | その uid の kai_id |
| `GET /kai/hajime?modori=&kotoba=#fuda=` | アプリが開く | 初めての1画面（6か国語）。済んでいる人はすぐ modori へ戻る |

- 札は `Authorization: Bearer <KAI の札>` で送る。初めての画面へは `#fuda=` で渡す（# の後ろはサーバーの記録に残らない）。
- 戻り先（modori）は決めた所だけ：`https://kailab.co.jp/`・`https://shain.kailab.co.jp/`・`jp.madbro.`／`jp.madbrolab.` で始まるアプリの口。それ以外は戻らずに「アプリへ戻ってください」と出す。
- 札の中身：`{"iss":"kai-account","aud":"kai","sub":"k_…","iat","exp","v":1}`、頭 `{"alg":"EdDSA","kid":"kai-…"}`。

## 部品（buhin/）

| 置き場 | 使う所 |
|---|---|
| `buhin/android/KaiAccount.kt` | Android：Google のボタン（Credential Manager）→ 札 → 初めての画面（Custom Tab） |
| `buhin/ios/KaiAccount.swift` | iPhone：Apple のボタン・Google のボタン → 札 → 初めての画面（ASWebAuthenticationSession） |
| `buhin/web/kai_login.html` | ブラウザ：Google のボタン（GIS）・Apple のボタン（Apple JS） |
| `buhin/python/kai_fuda.py`（＋`ed25519_jun.py`） | 各アプリのサーバー：札を手元で確かめる。cryptography があればそれを、無ければ添えた ed25519_jun.py を使う |

アプリのサーバー（Python）の例：

```python
from kai_fuda import KaiFuda, KaiFudaDame
kf = KaiFuda(KAI_URL + "/kagi")                 # KAI_URL・APP_KAGI はアプリの内緒の設定から
kai_id = kf.tashikameru(fuda)                     # 通らなければ KaiFudaDame
# 初めて見る kai_id の時だけ、今の uid と結ぶ
urllib.request.urlopen(urllib.request.Request(KAI_URL + "/watashi/musubu",
    data=json.dumps({"app": "kotodama", "uid": uid}).encode(), method="POST",
    headers={"Authorization": "Bearer " + fuda, "X-KAI-App-Kagi": APP_KAGI, "Content-Type": "application/json"}))
```

アプリの鍵は受け口の PC で `python -I -X utf8 server.py app_kagi <アプリ>` で作る（値は内緒の場所の `secret/app_kagi_<アプリ>.txt` に置かれ、画面には出ない）。受け口を起こし直すと効く。

## 確かめ先の差し替え（設定）

設定＝内緒の場所 `kai_account/settei.json`（無ければ既定）。`saki` の中を書けば、作りを変えずに確かめ先を替えられる。

```json
{
  "port": 8811,
  "saki": {
    "google": {"aud": ["<Web 用の札>.apps.googleusercontent.com", "<iOS 用の札>.apps.googleusercontent.com"]},
    "apple":  {"aud": ["<Services ID>", "jp.madbro.rokuon", "<他のアプリの bundle ID>"]},
    "shiken": {"tsukau": false}
  }
}
```

- **aud（受け取り手）を書くまで、その入り方は開かない**（Google・Apple の札が出来るまでは 503 `junbi_mada`）。
- Android と Web は Google の **Web 用の札の番号**で受け取る（Android 用の札は Google Cloud に指紋を登録するだけ）。iPhone の Google は iOS 用の札の番号も aud に足す。
- Apple は Web＝Services ID、iPhone＝各アプリの bundle ID を aud に足す。
- `shiken`：試しの札。`{"tsukau": true, "jwks_fairu": "<公開の鍵の JSON>"}` の時だけ通る（本番では使わない）。
- 公開の鍵の置き場（`jwks`）と発行元（`iss`）も同じ所で替えられる（試験は作り物の置き場に向けて、本物と同じ道を通している）。

## 動かす・試す

- 受け口：`pythonw -I -X utf8 kai_account\server.py`（127.0.0.1:8811・窓なし）。門番（mon）の `kai_account_michi.py` が `/kai/hairu`・`/kai/kagi`・`/kai/watashi`・`/kai/hajime` を中継し、止まっていれば1回起こす。
- 内緒の場所 `kai_account/`：`kouza.json`（台帳・書くたびに1つ前を `.1` に残す）・`secret/kai_sign.json`（署名の鍵・初めて起きた時に作る）・`kai_account.log`。
- 試験：`python -I -X utf8 kai_account\shiken.py`（一時のフォルダで動き、終わったら消す。作り物の Google・Apple の鍵で 55 項目）。
