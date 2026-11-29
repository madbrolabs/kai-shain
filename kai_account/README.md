# KAIアカウントの受け口（コア）

1つ作れば、KAI の全部のアプリ（言霊・独壇場・縁ything・バベル・弁天・声の倉庫）で使えるアカウント。
**メールを書く → そのメールに6桁の番号が届く → 番号を入れると入れる。パスワードは無い。**
呼び名・性別・言葉と「会話の協力の承認」は、最初の1回だけ聞く。

> ★原点（社長・2026-11-30）「…KAI のさ、アカウントを作ってさ、それを登録すれば、もうあと他のアプリに全部利用できるってやり方がいいんじゃないかな。」
> 「じゃあ、あれかな、とりあえずさ、その会員アカウントで、登録させて、お金を受け取るときに Google アカウントで登録してもらう感じにするかね。」

## 流れ（Android・iPhone・ブラウザ、どれも同じ画面）

```
アプリ ──合言葉 himitsu を端末で作る（画面へは sha256 だけ渡す）
アプリ ──開く──▶ /kai/hajime?modori=<アプリへ戻る口>&kagi=<sha256(himitsu)>&app=<アプリ>&kotoba=
       共通の画面：メール → 6桁の番号（10分・5回まで）→ 初めての人だけ 呼び名・性別・言葉・年代・承認
       済むと modori#kari=<1回きりの引換券（3分）> へ戻る
アプリ ──POST /kai/kawasu {kari, himitsu}──▶ KAI の札（1年もつ・Ed25519 の署名つき）
アプリ ──札──▶ そのアプリのサーバー：/kai/kagi の公開の鍵で手元で確かめる（毎回受け口に聞かない）
       サーバー ──POST /kai/watashi/musubu {app, uid}（札＋アプリの鍵）──▶ 今の uid を kai_id に結ぶ（今まで溜めた物・点数はそのまま）
```

- 引換券を横取りされても、合言葉（端末の中だけ）が無ければ札に換えられない。
- **番号の決まり**：10分で切れる・5回まちがえたらその番号は使えない（送り直し）・1回きり・同じメールへの送りは1分に1回まで（ほかに同じメール 1時間5通・同じ所 1時間10通・全体 1日300通）。
- **番号のメール**：会社の Google の Apps Script（ベータ受付と同じ所・`kai_bangou`）から、送り主「KAI Lab」、6言葉（ja・en・zh・ko・es・vi）。番号は表にもログにも残さない。
- **kai_id**：`k_` ＋16字。受け口が作る中身の無い番号。確かめたメール1つに kai_id 1つ。
- **ベータとのつなぎ**：初めて入った時、そのメールがベータの受付の表にあれば、初期テスターの印と参加したアプリを引き継ぐ（言葉も、まだ決めていなければ表の言葉に）。
- **持つ物**：呼び名・性別・言葉・年代・承認（協力する／しない・版・日時）・ベータの印・結んだアプリの uid。メールは字のままは持たない（塩つきの印だけ）。
- **承認の文（版1・doui_v=1）**：「協力を選んだ会話（声と文字）は、名前などを消したうえで、AI づくり・言葉の研究・音楽などの素材をはじめ、さまざまな用途で使える形でお預かりし、必要としている所へ届けます。その収益は協力した方へのお礼に回します。いつでも切れます」。文を変えたら `server.py` の `DOUI_V` を上げる（上がると、次に入った時にもう一度聞く）。
- **お金の受け取り先は持たない**。還元を始める時に、Google アカウントを1回だけ結ぶ欄を足す。

## 道（受け口の住所の下）

| 道 | 誰が | 中身 |
|---|---|---|
| `GET /kai/hajime?modori=&kagi=&app=&kotoba=` | アプリが開く | 共通の画面（6か国語）。済むと `modori#kari=` へ戻る |
| `POST /kai/kawasu` | アプリ | `{kari, himitsu}` → `{kai_fuda, kai_id, exp, hajime_zumi, beta}` |
| `POST /kai/mail` | 自分の画面で入るアプリ | `{mail, kotoba}` → 番号をメールで送る。断る時 `mada`（`ato` 秒）・`renda`・`kyou`・`mail` |
| `POST /kai/hairu` | 自分の画面で入るアプリ | `{mail, bangou, app?}` → 札。断る時 `chigau`（`nokori` 回）・`kireta`・`tsukurinaoshi`・`bangou_nai` |
| `GET /kai/kagi` | アプリのサーバー | KAI の札を確かめる公開の鍵（JWKS・Ed25519）。1時間覚えてよい |
| `GET /kai/watashi` | アプリ（札） | 呼び名・性別・言葉・年代・承認・ベータの印・結んだアプリ |
| `POST /kai/watashi` | アプリ（札） | `{yobina, seibetsu: otoko\|onna\|sonota\|kotaenai, kotoba: ja\|en\|zh\|ko\|es\|vi, nendai: ""\|10…70, shounin: {kyouryoku: true\|false}}` |
| `POST /kai/watashi/musubu` | アプリのサーバー（札＋アプリの鍵） | `{app, uid}` 今の uid を kai_id に結ぶ。別の人がもう結んだ uid は 409 |
| `GET /kai/watashi/dare?app=&uid=` | アプリのサーバー（アプリの鍵） | その uid の kai_id |

- 札は `Authorization: Bearer <KAI の札>` で送る。
- 戻り先（modori）は決めた所だけ：`https://kailab.co.jp/`・`https://shain.kailab.co.jp/`・`jp.madbro.`／`jp.madbrolab.` で始まるアプリの口。それ以外は戻らずに「アプリへ戻ってください」と出す。
- 札の中身：`{"iss":"kai-account","aud":"kai","sub":"k_…","iat","exp","v":1}`、頭 `{"alg":"EdDSA","kid":"kai-…"}`。
- 共通の画面は `/kai/hajime/hairu`・`/kai/hajime/kari` を中で使う（アプリからは呼ばない）。

## 部品（buhin/）

| 置き場 | 使う所 |
|---|---|
| `buhin/android/KaiAccount.kt` | Android：共通の画面を Custom Tab で開く → 戻る口で引換券を札に換える |
| `buhin/ios/KaiAccount.swift` | iPhone：共通の画面を ASWebAuthenticationSession で開く → 引換券を札に換える（外の部品なし） |
| `buhin/web/kai_login.html` | ブラウザ：［KAI で入る］→ 共通の画面 → この頁へ戻って札に換える |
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

## 設定

内緒の場所 `kai_account/settei.json`（無ければ既定）：`port`（8811）・`fuda_hi`（札の日数 365）・`modori_ok`・`renda`・`mail_jikan`・`mail_ip_jikan`・`mail_nichi`・`apps`。
試験だけ：`mail_shiken_fairu`（メールを送らずファイルへ書く）・`beta_shiken_fairu`（ベータの表の代わり）。

## 動かす・試す

- 受け口：`pythonw -I -X utf8 kai_account\server.py`（127.0.0.1:8811・窓なし）。門番（mon）の `kai_account_michi.py` が `/kai/mail`・`/kai/hairu`・`/kai/kawasu`・`/kai/kagi`・`/kai/watashi`・`/kai/hajime` を中継し、止まっていれば1回起こす。
- 番号のメールは Apps Script の `kai_bangou`（`uketsuke/gas/KaiAccount.js`）。受け口は内緒の場所 `beta_uketsuke/` の鍵で呼ぶ。
- 内緒の場所 `kai_account/`：`kouza.json`（台帳・書くたびに1つ前を `.1` に残す）・`secret/kai_sign.json`（署名の鍵と印の塩・初めて起きた時に作る）・`kai_account.log`。
- 試験：`python -I -X utf8 kai_account\shiken.py`（一時のフォルダで動き、終わったら消す。メールは送らない。75 項目）。
