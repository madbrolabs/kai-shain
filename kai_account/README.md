# KAIアカウントの受け口（コア）

1つ作れば、KAI の全部のアプリ（言霊・独壇場・縁ything・バベル・弁天・声の倉庫）で使えるアカウント。
**ID＝メール＋パスワード（8字以上）。ブラウザ・スマホにパスワードを覚えさせて、次からはほぼ自動で入る。1回入ったら、出るまで入りっぱなし。**
パスワードを忘れた時だけ、メールに届く6桁の番号で作り直す。呼び名・性別・言葉と「会話の協力の承認」は、最初の1回だけ聞く。

> ★原点（社長・2026-11-30）「…KAI のさ、アカウントを作ってさ、それを登録すれば、もうあと他のアプリに全部利用できるってやり方がいいんじゃないかな。」
> 「じゃあ、あれかな、とりあえずさ、その会員アカウントで、登録させて、お金を受け取るときに Google アカウントで登録してもらう感じにするかね。」

## 入り方

- **作る**：`POST /kai/tsukuru {mail, password}`。同じメールで2つ目は作れない（`aru`）。パスワードは8字以上（`password_mijikai`）。
- **入る**：`POST /kai/hairu {mail, password}`。違えば `chigau`（メールが無い時も同じ答え）。**5回まちがえたら15分待ち**（`matsu`・`ato` 秒）。
- **パスワードは字のままは残さない**：scrypt（n=2**15・r=8・p=1・人ごとの塩16バイト）の印だけ。
- **忘れた時**：`POST /kai/mail {mail, kotoba}` → そのメールに6桁の番号（アカウントがある時だけ届く・答えはいつも同じ）→ `POST /kai/naosu {mail, bangou, password}` で新しいパスワード。番号は10分・5回まちがえたら作り直し・1回きり・同じメールへの送りは1分に1回（ほかに同じメール 1時間5通・同じ所 1時間10通・全体 1日300通）。作り直すと待ちは消え、**その人の更新の札は全部止まる**。
- 番号のメールは会社の Google の Apps Script（ベータ受付と同じ所・`kai_bangou`）から、送り主「KAI Lab」、6言葉（ja・en・zh・ko・es・vi）。

## 入りっぱなし（2つの札）

| 札 | 長さ | 持つ所 | 使い方 |
|---|---|---|---|
| 短い札（`kai_fuda`・Ed25519 の署名つき） | 1時間（`fuda_byou`） | アプリの中 | 自分のサーバーへ `Authorization: Bearer`。サーバーは `/kai/kagi` の公開の鍵で手元で確かめる |
| 更新の札（`koushin`・`kak1.…`） | 最後に使ってから2年（`koushin_hi`・使うたびに延びる） | **その端末だけ**（Android の SharedPreferences／iPhone のキーチェーン／ブラウザの localStorage） | 短い札が切れかけたら、部品が裏で `POST /kai/koushin {koushin}` → 新しい短い札と**新しい更新の札** |

- 更新の札は**使うたびに新しい物に替わり、古い物は効かない**。古い物がもう一度来たら（盗まれた印）、**その人の更新の札を全部止める**（`tometa`）。
- 部品は更新の札を1回ずつ使う（Android は Mutex、iPhone は actor、ブラウザは Web Locks）。同時に2回使うと「使い回し」と見なされて止まるため。
- **出る**：`POST /kai/deru {koushin}`（か短い札）→ その人の更新の札を全部止める（どの端末も、次はパスワードから。覚えたパスワードを選ぶだけ）。
- パスワードを打つのは、初めてと、新しいスマホに替えた時だけ（パスワード マネージャーが引き継げば選ぶだけ）。
- 受け口の台帳には更新の札の印（sha256）だけ。使い終えた札の印は、使い回しを見つけるために1週間残す。

## 画面（Android・iPhone・ブラウザ）

- **アプリの自分の画面で入る**（言霊などのアプリ）：欄に印を付けると、端末のパスワード マネージャーが入れてくれて、入った後に「保存しますか」を出す。
  - Android：`autofillHints="username"`／`"password"`（作る時 `"newPassword"`）。入れたら Credential Manager の `CreatePasswordRequest`、次からは `GetPasswordOption` で黙って入る（部品の `jidou()`）。
  - iPhone：`textContentType(.username)`／`.password`（作る・作り直す時 `.newPassword`）。サイトと同じパスワードを出させるには Associated Domains の `webcredentials:<住所>`。
- **共通の画面** `GET /kai/hajime?modori=&kagi=&app=&kotoba=`（6か国語）：入る・作る・忘れた・初めての人だけの1画面が1つの頁。ブラウザの入口と、パスワードを忘れた時に使う。
  - 欄：メール `autocomplete="username"`、入るパスワード `"current-password"`、作る／作り直すパスワード `"new-password"`、番号 `"one-time-code"`。どれも `<form>` の中（ブラウザが覚えて、次から自分で入れる）。
  - 済むと `modori#kari=<1回きりの引換券（3分）>` へ戻り、アプリが `POST /kai/kawasu {kari, himitsu}` で短い札と更新の札に換える（`himitsu` はアプリが作って端末だけに置く。画面へは `kagi=sha256(himitsu)` だけ）。
  - 画面そのものは更新の札を持たない（`koushin:false` で呼ぶ）。
  - `#fuda=<短い札>` を付けて開くと、入った後の「初めての人だけの1画面」だけを出し、済むと `modori#kai=ok` へ戻る（アプリの自分の画面で入った人用）。

```
アプリの自分の画面 ──POST /kai/hairu {mail, password}──▶ 短い札＋更新の札（端末のパスワード マネージャーに覚えさせる）
  初めての人だけ ──開く──▶ /kai/hajime?modori=…#fuda=<短い札> ── 呼び名・承認 ──▶ modori#kai=ok
共通の画面（ブラウザ・忘れた時）──開く──▶ /kai/hajime?modori=&kagi=sha256(himitsu)&app=
  入る／作る／忘れた（番号＋新しいパスワード）→ 初めての人だけ1画面 → modori#kari=<引換券>
  アプリ ──POST /kai/kawasu {kari, himitsu}──▶ 短い札＋更新の札
そのあと ──短い札──▶ そのアプリのサーバー（/kai/kagi の公開の鍵で手元で確かめる）
        ──切れかけたら POST /kai/koushin──▶ 新しい短い札＋新しい更新の札（人には何も見せない）
```

## 持つ物・承認

- **kai_id**：`k_` ＋16字。受け口が作る中身の無い番号。メール1つに kai_id 1つ。どのアプリから入っても同じ kai_id。
- **ベータとのつなぎ**：作った時（見られなければ次に入った時）、そのメールがベータの受付の表にあれば、初期テスターの印と参加したアプリを引き継ぐ（言葉も、まだ決めていなければ表の言葉に・Apps Script の `kai_sagasu`）。
- **持つ物**：呼び名・性別・言葉・年代・承認（協力する／しない・版・日時）・ベータの印・結んだアプリの uid・開いたアプリ。メール・パスワード・番号・更新の札は字のままは持たない（印だけ）。
- **承認の文（版1・doui_v=1）**：「協力を選んだ会話（声と文字）は、名前などを消したうえで、AI づくり・言葉の研究・音楽などの素材をはじめ、さまざまな用途で使える形でお預かりし、必要としている所へ届けます。その収益は協力した方へのお礼に回します。いつでも切れます」。文を変えたら `server.py` の `DOUI_V` を上げる（上がると、次に入った時にもう一度聞く）。
- **お金の受け取り先は持たない**。還元を始める時に、Google アカウントを1回だけ結ぶ欄を足す。
- 作る時にメールが本人の物かは確かめない（確かめるのは、パスワードを忘れた時の番号）。

## 道（受け口の住所の下）

| 道 | 誰が | 中身 |
|---|---|---|
| `POST /kai/tsukuru` | アプリ・共通の画面 | `{mail, password, app?, kotoba?}` → `{kai_fuda, koushin, kai_id, exp, atarashii, hajime_zumi, beta}`。断る時 `aru`・`password_mijikai`・`mail`・`renda` |
| `POST /kai/hairu` | アプリ・共通の画面 | `{mail, password, app?}` → 同じ。断る時 `chigau`・`matsu`（`ato` 秒）・`renda` |
| `POST /kai/koushin` | 部品（裏で） | `{koushin, app?}` → 新しい `kai_fuda` と新しい `koushin`。断る時 `koushin`（知らない・切れた・止めた）・`tometa`（使い回しを見つけて全部止めた） |
| `POST /kai/deru` | アプリ | `{koushin}` か短い札 → その人の更新の札を全部止める |
| `POST /kai/mail` | 忘れた時 | `{mail, kotoba}` → 番号をメールで送る。断る時 `mada`（`ato` 秒）・`renda`・`kyou`・`mail`・`okurenai` |
| `POST /kai/naosu` | 忘れた時 | `{mail, bangou, password, app?}` → 新しいパスワードで札。断る時 `chigau`（`nokori` 回）・`kireta`・`tsukurinaoshi`・`bangou_nai`・`password_mijikai` |
| `GET /kai/hajime?modori=&kagi=&app=&kotoba=` | アプリ・ブラウザが開く | 共通の画面（6か国語）。済むと `modori#kari=`（`#fuda=` で開いた時は `modori#kai=ok`）へ |
| `POST /kai/kawasu` | アプリ | `{kari, himitsu}` → 短い札＋更新の札 |
| `GET /kai/kagi` | アプリのサーバー | KAI の札を確かめる公開の鍵（JWKS・Ed25519）。1時間覚えてよい |
| `GET /kai/watashi` | アプリ（短い札） | 呼び名・性別・言葉・年代・承認・ベータの印・結んだアプリ |
| `POST /kai/watashi` | アプリ（短い札） | `{yobina, seibetsu: otoko\|onna\|sonota\|kotaenai, kotoba: ja\|en\|zh\|ko\|es\|vi, nendai: ""\|10…70, shounin: {kyouryoku: true\|false}}` |
| `POST /kai/watashi/musubu` | アプリのサーバー（短い札＋アプリの鍵） | `{app, uid}` 今の uid を kai_id に結ぶ。別の人がもう結んだ uid は 409 |
| `GET /kai/watashi/dare?app=&uid=` | アプリのサーバー（アプリの鍵） | その uid の kai_id |

- `/kai/tsukuru`・`/kai/hairu`・`/kai/naosu` に `koushin:false` を付けると更新の札を出さない（共通の画面の中で使う時）。
- 戻り先（modori）は決めた所だけ：`https://kailab.co.jp/`・`https://shain.kailab.co.jp/`・`jp.madbro.`／`jp.madbrolab.` で始まるアプリの口。それ以外は戻らずに「アプリへ戻ってください」と出す。
- 短い札の中身：`{"iss":"kai-account","aud":"kai","sub":"k_…","iat","exp","v":1}`、頭 `{"alg":"EdDSA","kid":"kai-…"}`。
- 共通の画面は `/kai/hajime/kari` を中で使う（アプリからは呼ばない）。

## 部品（buhin/）

| 置き場 | 使う所 |
|---|---|
| `buhin/android/KaiAccount.kt` | Android：`hairu`／`tsukuru`（Credential Manager に覚えさせる）・`jidou()`（覚えた札 → 更新の札 → 覚えたパスワードの順に、黙って入る）・`fuda()`（裏で取り直す）・`hajimeNoGamen()`・`hiraku()`／`modotta()`（忘れた時）・`deru()` |
| `buhin/ios/KaiAccount.swift` | iPhone：同じ形（actor）。更新の札はキーチェーン（この端末だけ）。共通の画面は ASWebAuthenticationSession。外の部品なし |
| `buhin/web/kai_login.html` | ブラウザ：［KAI で入る］→ 共通の画面 → 引換券で札に換える。`kaiFuda()` が裏で取り直す（Web Locks で1回ずつ）。［出る］ |
| `buhin/python/kai_fuda.py`（＋`ed25519_jun.py`） | 各アプリのサーバー：短い札を手元で確かめる。cryptography があればそれを、無ければ添えた ed25519_jun.py を使う |

アプリのサーバー（Python）の例：

```python
from kai_fuda import KaiFuda, KaiFudaDame
kf = KaiFuda(KAI_URL + "/kagi")                 # KAI_URL・APP_KAGI はアプリの内緒の設定から
kai_id = kf.tashikameru(fuda)                     # 通らなければ KaiFudaDame（kireta ならアプリは fuda() で取り直して送り直す）
# 初めて見る kai_id の時だけ、今の uid と結ぶ
urllib.request.urlopen(urllib.request.Request(KAI_URL + "/watashi/musubu",
    data=json.dumps({"app": "kotodama", "uid": uid}).encode(), method="POST",
    headers={"Authorization": "Bearer " + fuda, "X-KAI-App-Kagi": APP_KAGI, "Content-Type": "application/json"}))
```

アプリの鍵は受け口の PC で `python -I -X utf8 server.py app_kagi <アプリ>` で作る（値は内緒の場所の `secret/app_kagi_<アプリ>.txt` に置かれ、画面には出ない）。受け口を起こし直すと効く。

## 設定

内緒の場所 `kai_account/settei.json`（無ければ既定）：`port`（8811）・`fuda_byou`（短い札の秒 3600）・`koushin_hi`（更新の札の日数 730）・`machigai_kai`（5）・`machigai_byou`（900）・`scrypt_n`（2**15）・`modori_ok`・`renda`・`tsukuru_ip_nichi`・`mail_jikan`・`mail_ip_jikan`・`mail_nichi`・`apps`。
試験だけ：`mail_shiken_fairu`（メールを送らずファイルへ書く）・`beta_shiken_fairu`（ベータの表の代わり）・軽い `scrypt_n`。

## 動かす・試す

- 受け口：`pythonw -I -X utf8 kai_account\server.py`（127.0.0.1:8811・窓なし）。門番（mon）の `kai_account_michi.py` が `/kai/tsukuru`・`/kai/hairu`・`/kai/koushin`・`/kai/deru`・`/kai/mail`・`/kai/naosu`・`/kai/kawasu`・`/kai/kagi`・`/kai/watashi`・`/kai/hajime` を中継し、止まっていれば1回起こす。
- 番号のメールは Apps Script の `kai_bangou`（`uketsuke/gas/KaiAccount.js`）。受け口は内緒の場所 `beta_uketsuke/` の鍵で呼ぶ。
- 内緒の場所 `kai_account/`：`kouza.json`（台帳・書くたびに1つ前を `.1` に残す）・`secret/kai_sign.json`（署名の鍵と印の塩・初めて起きた時に作る）・`kai_account.log`。
- 試験：`python -I -X utf8 kai_account\shiken.py`（一時のフォルダで動き、終わったら消す。メールは送らない。116 項目）。
- 画面の autocomplete とブラウザの見本は、頭なし Chrome（音なし）で入る・作る・忘れた・見本の裏の取り直し・出るを通して確かめた（2026-11-30）。
