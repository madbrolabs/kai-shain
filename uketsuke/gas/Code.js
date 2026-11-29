/**
 * KAI Lab ベータの案内メール受付（2026-11-29 社長「ベータテスター登録メールアドレスはこちら　みたいなのでいいじゃね」）
 * 置き場：KAI Lab の Google アカウントの表「KAI ベータ受付」に紐づく Apps Script（Webアプリ・だれでも呼べる・自分として実行）。
 * 社長の PC が消えていても Google の上で動く。
 *
 * 公開の口（ベータの頁から呼ぶ）
 *   POST {a:"touroku", mail, apps[], kikai[], l, basho, hp, t, cid}  … 登録（同じアドレスは1行にまとめ、選んだ物を足す）
 *   POST {a:"tomeru", t:札}                                           … 止める（確かめのメールのリンクから）
 *   POST {a:"soudan", l, q, hist[], cid, hp, t}                       … 相談の窓口（AI が答える・Soudan.js）
 *   POST {a:"toiawase", namae, mail, id, hito, cid, hp, t}            … 社員ページの合言葉の問い合わせ（Toiawase.js）
 * 管理の口（鍵 BU_KANRI_KEY が要る。鍵は Himitsu.js＝公開の倉庫に入れない）
 *   POST {a:"kanri", key, cmd:"joutai"|"erabu"|"okuru"|"tameshi"|"kesu_tameshi", ...}
 *
 * 外から呼ばせない関数は名前を _ で終える（ノウハウ帳 GAS.md）。
 */

var BU_HEAD = ['登録日時', '更新日時', 'メール', 'アプリ', '機械', '言葉', '状態', '回数', '確かめメール', '止める札', '最初の場所', '試し', '案内済み', 'メモ'];
var BU_APPS = ['babel', 'enishi', 'kotodama', 'dokudan'];
var BU_KIKAI = ['android', 'iphone'];
var BU_LANGS = ['ja', 'en', 'zh', 'ko', 'es', 'vi'];
var BU_SITE = 'https://kailab.co.jp/';
var BU_REPLY_TO = 'partners@kai-lab.jp';
var BU_FROM_NAME = 'KAI Lab';
var BU_SHEET_NAME = '登録';

// いたずら対策の数
var BU_HAYASUGI_MS = 1500;          // 欄を出してからこれより早い送信は機械とみなす（黙って捨てる）
var BU_CID_MAX = 6;                 // 同じブラウザから 10分に何回まで
var BU_MAIL_MAX = 4;                // 同じアドレスへ 1時間に何回まで（登録の試み）
var BU_ZENTAI_MAX = 40;             // 全体で 10分に何回まで
var BU_KAKUNIN_NICHI_MAX = 50;      // 確かめのメールは 1日に何通まで（同じアカウントの他の仕事の分を残す）
var BU_KAKUNIN_KANKAKU_MS = 24 * 3600 * 1000;  // 同じアドレスへの確かめのメールは 24時間に1通まで

function doPost(e) {
  var d = {};
  try { d = JSON.parse((e && e.postData && e.postData.contents) || '{}'); } catch (err) { return bu_json_({ ok: false, err: 'yomenai' }); }
  try {
    if (d.a === 'touroku') return bu_json_(bu_touroku_(d));
    if (d.a === 'tomeru') return bu_json_(bu_tomeru_(d));
    if (d.a === 'soudan') return bu_json_(bu_soudan_(d));   // 相談の窓口（Soudan.js）
    if (d.a === 'toiawase') return bu_json_(bu_toiawase_(d));   // 合言葉の問い合わせ（Toiawase.js）
    if (d.a === 'koe_shirase') return bu_json_(bu_koe_shirase_(d));   // 声と音楽の応募が届いた知らせ（KoeShirase.js）
    if (d.a === 'fuguai_shirase') return bu_json_(bu_fuguai_shirase_(d));   // 不具合の報告が届いた知らせ（KoeShirase.js）
    if (d.a === 'kanri') return bu_json_(bu_kanri_(d));
  } catch (err) {
    console.error(err && err.stack || err);
    return bu_json_({ ok: false, err: 'naibu' });
  }
  return bu_json_({ ok: false, err: 'shiranai' });
}

function doGet(e) {
  return bu_json_({ ok: true, name: 'KAI Lab beta uketsuke' });
}

/** 表のメニュー（最初の許可はここから押す） */
function onOpen() {
  SpreadsheetApp.getUi().createMenu('KAI ベータ受付')
    .addItem('最初の許可・準備', 'bu_hajimeru')
    .addToUi();
}

/** 最初に1回、表のメニューから押す（Google の許可の窓が出る）。見出しを整える。 */
function bu_hajimeru() {
  var sh = bu_sheet_();
  var ui = null;
  try { ui = SpreadsheetApp.getUi(); } catch (err) {}
  var msg = '準備できました。シート「' + BU_SHEET_NAME + '」に登録が貯まります。今日あと ' + MailApp.getRemainingDailyQuota() + ' 通送れます。';
  if (ui) ui.alert(msg);
  return msg;
}

// ───────── 登録 ─────────

function bu_touroku_(d) {
  if (String(d.hp || '') !== '') return { ok: true, shin: true };                 // 見えない罠の欄に字がある＝機械
  if (Number(d.t || 0) < BU_HAYASUGI_MS) return { ok: true, shin: true };         // 早すぎる＝機械
  var mail = String(d.mail || '').trim().toLowerCase();
  if (!bu_mail_ok_(mail)) return { ok: false, err: 'mail' };
  var apps = bu_erabu_(d.apps, BU_APPS);
  if (!apps.length) return { ok: false, err: 'app' };
  var kikai = bu_erabu_(d.kikai, BU_KIKAI);
  if (!kikai.length) return { ok: false, err: 'kikai' };
  var l = BU_LANGS.indexOf(String(d.l)) >= 0 ? String(d.l) : 'en';
  var basho = String(d.basho || '').replace(/[^a-z0-9_-]/gi, '').slice(0, 20);
  var cid = String(d.cid || '').replace(/[^a-z0-9]/gi, '').slice(0, 40);

  var c = CacheService.getScriptCache();
  if (!bu_kazoeru_(c, 'z', BU_ZENTAI_MAX, 600)) return { ok: false, err: 'konzatsu' };
  if (cid && !bu_kazoeru_(c, 'c' + cid, BU_CID_MAX, 600)) return { ok: false, err: 'renda' };
  if (!bu_kazoeru_(c, 'm' + bu_hash_(mail), BU_MAIL_MAX, 3600)) return { ok: false, err: 'renda' };

  var lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) return { ok: false, err: 'konzatsu' };
  var kekka, okuru = null;
  try {
    var sh = bu_sheet_();
    var col = bu_cols_(sh);
    var now = new Date();
    var r = bu_sagasu_(sh, col['メール'], mail);
    if (r < 0) {
      var fuda = Utilities.getUuid().replace(/-/g, '');
      var row = [];
      row[col['登録日時']] = now; row[col['更新日時']] = now; row[col['メール']] = mail;
      row[col['アプリ']] = apps.join(','); row[col['機械']] = kikai.join(','); row[col['言葉']] = l;
      row[col['状態']] = '受付中'; row[col['回数']] = 1; row[col['確かめメール']] = '';
      row[col['止める札']] = fuda; row[col['最初の場所']] = basho; row[col['試し']] = ''; row[col['案内済み']] = ''; row[col['メモ']] = '';
      for (var i = 0; i < BU_HEAD.length; i++) if (row[i] === undefined) row[i] = '';
      var at = sh.getLastRow() + 1;
      if (at > sh.getMaxRows()) sh.insertRowsAfter(sh.getMaxRows(), 50);
      sh.getRange(at, 1, 1, BU_HEAD.length).setNumberFormat('@').setValues([row.map(bu_moji_)]);
      sh.getRange(at, col['登録日時'] + 1, 1, 2).setNumberFormat('yyyy-mm-dd hh:mm:ss').setValues([[now, now]]);
      okuru = { r: at, mail: mail, apps: apps, kikai: kikai, l: l, fuda: fuda };
      kekka = { ok: true, shin: true };
    } else {
      var v = sh.getRange(r, 1, 1, BU_HEAD.length).getValues()[0];
      var apps2 = bu_awaseru_(String(v[col['アプリ']]), apps);
      var kikai2 = bu_awaseru_(String(v[col['機械']]), kikai);
      var tomatteta = String(v[col['状態']]) === '停止';
      sh.getRange(r, col['アプリ'] + 1).setValue(apps2.join(','));
      sh.getRange(r, col['機械'] + 1).setValue(kikai2.join(','));
      sh.getRange(r, col['言葉'] + 1).setValue(l);
      sh.getRange(r, col['状態'] + 1).setValue('受付中');
      sh.getRange(r, col['回数'] + 1).setValue((Number(v[col['回数']]) || 1) + 1);
      sh.getRange(r, col['更新日時'] + 1).setValue(now);
      // 止めていた人が登録し直した時だけ、24時間空いていればもう一度確かめのメールを送る
      var mae = v[col['確かめメール']];
      var maeT = (mae instanceof Date) ? mae.getTime() : (Date.parse(String(mae)) || 0);
      if (tomatteta && now.getTime() - maeT > BU_KAKUNIN_KANKAKU_MS) {
        okuru = { r: r, mail: mail, apps: apps2, kikai: kikai2, l: l, fuda: String(v[col['止める札']]) };
      }
      kekka = { ok: true, shin: false };
    }
    if (okuru) {
      var kiroku = bu_kakunin_okuru_(okuru);
      sh.getRange(okuru.r, col['確かめメール'] + 1).setValue(kiroku);
      kekka.mail_okutta = kiroku instanceof Date;
    }
  } finally {
    lock.releaseLock();
  }
  return kekka;
}

/** 確かめのメールを送る。送れたら時刻、送らなかったら理由の字を返す。 */
function bu_kakunin_okuru_(o) {
  var p = PropertiesService.getScriptProperties();
  var kyou = Utilities.formatDate(new Date(), 'Asia/Tokyo', 'yyyyMMdd');
  var k = 'kakunin_' + kyou;
  var n = Number(p.getProperty(k) || 0);
  if (n >= BU_KAKUNIN_NICHI_MAX) return '今日の上限で送らず';
  if (MailApp.getRemainingDailyQuota() < 5) return 'Googleの上限で送らず';
  var T = BU_KOTOBA[o.l] || BU_KOTOBA.en;
  var tomeru = BU_SITE + 'beta/teishi/?t=' + o.fuda + '&l=' + o.l;
  var apps = o.apps.map(function (a) { return T.app[a] || a; }).join(T.sep);
  var kikai = o.kikai.map(function (a) { return T.kikai[a] || a; }).join(T.sep);
  var hon = T.m_body.join('\n')
    .replace('{apps}', apps).replace('{kikai}', kikai)
    .replace('{tomeru}', tomeru).replace('{page}', BU_SITE + (o.l === 'ja' ? 'beta/' : o.l + '/beta/'));
  MailApp.sendEmail({ to: o.mail, subject: T.m_subject, body: hon, name: BU_FROM_NAME, replyTo: BU_REPLY_TO });
  p.setProperty(k, String(n + 1));
  bu_furui_kesu_(p, kyou);
  return new Date();
}

// ───────── 止める ─────────

function bu_tomeru_(d) {
  var fuda = String(d.t || '').replace(/[^a-f0-9]/gi, '').toLowerCase();
  if (fuda.length !== 32) return { ok: false, err: 'fuda' };
  var c = CacheService.getScriptCache();
  if (!bu_kazoeru_(c, 'z', BU_ZENTAI_MAX, 600)) return { ok: false, err: 'konzatsu' };
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) return { ok: false, err: 'konzatsu' };
  try {
    var sh = bu_sheet_();
    var col = bu_cols_(sh);
    var r = bu_sagasu_(sh, col['止める札'], fuda);
    if (r < 0) return { ok: false, err: 'fuda' };
    sh.getRange(r, col['状態'] + 1).setValue('停止');
    sh.getRange(r, col['更新日時'] + 1).setValue(new Date());
    return { ok: true };
  } finally {
    lock.releaseLock();
  }
}

// ───────── 管理の口（鍵が要る） ─────────

function bu_kanri_(d) {
  if (typeof BU_KANRI_KEY !== 'string' || BU_KANRI_KEY.length < 24 || String(d.key || '') !== BU_KANRI_KEY) {
    Utilities.sleep(800);
    return { ok: false, err: 'kagi' };
  }
  if (String(d.cmd || '').indexOf('toi_') === 0) return ta_kanri_(d);   // 合言葉の問い合わせ（Toiawase.js）
  if (d.cmd === 'kai_bangou') return ka_bangou_(d);                      // KAIアカウントの確かめの番号のメール（KaiAccount.js）
  var sh = bu_sheet_();
  var col = bu_cols_(sh);
  var rows = bu_zenbu_(sh, col);
  if (d.cmd === 'joutai') {
    var kazu = { zenbu: 0, ukezuke: 0, teishi: 0, tameshi: 0, app: {}, kotoba: {}, kikai: {} };
    rows.forEach(function (x) {
      kazu.zenbu++;
      if (x.tameshi) kazu.tameshi++;
      if (x.joutai === '停止') { kazu.teishi++; return; }
      kazu.ukezuke++;
      x.apps.forEach(function (a) { kazu.app[a] = (kazu.app[a] || 0) + 1; });
      x.kikai.forEach(function (a) { kazu.kikai[a] = (kazu.kikai[a] || 0) + 1; });
      kazu.kotoba[x.l] = (kazu.kotoba[x.l] || 0) + 1;
    });
    var kyou = Utilities.formatDate(new Date(), 'Asia/Tokyo', 'yyyyMMdd');
    kazu.kakunin_kyou = Number(PropertiesService.getScriptProperties().getProperty('kakunin_' + kyou) || 0);
    kazu.google_nokori = MailApp.getRemainingDailyQuota();
    kazu.hyou = SpreadsheetApp.openById(BU_SHEET_ID).getUrl();
    return { ok: true, kazu: kazu };
  }
  if (d.cmd === 'erabu') {
    var e1 = bu_shibori_(rows, d);
    return { ok: true, kazu: e1.length, hito: e1.map(function (x) { return { mail: x.mail, l: x.l, apps: x.apps, kikai: x.kikai, tameshi: x.tameshi }; }) };
  }
  if (d.cmd === 'kai_sagasu') {   // {mail} KAIアカウントの受け口（kai_account/server.py）が、初めて入った人のベータの印を引き継ぐ時だけ呼ぶ。1人分だけ返す
    var km = String(d.mail || '').trim().toLowerCase();
    var kx = null;
    rows.forEach(function (x) { if (x.mail.toLowerCase() === km) kx = x; });
    if (!kx || kx.joutai === '停止') return { ok: true, aru: false };
    return { ok: true, aru: true, apps: kx.apps, kikai: kx.kikai, l: kx.l, tameshi: kx.tameshi };
  }
  if (d.cmd === 'tameshi') {   // {mail, fuda:true|false} 試しの札を付ける・外す
    var m = String(d.mail || '').trim().toLowerCase();
    var r = bu_sagasu_(sh, col['メール'], m);
    if (r < 0) return { ok: false, err: 'nai' };
    sh.getRange(r, col['試し'] + 1).setValue(d.fuda === false ? '' : '試し');
    return { ok: true };
  }
  if (d.cmd === 'kesu_tameshi') {   // 試しの札の行を消す
    var n = 0;
    for (var i = rows.length - 1; i >= 0; i--) if (rows[i].tameshi) { sh.deleteRow(rows[i].r); n++; }
    return { ok: true, keshita: n };
  }
  if (d.cmd === 'okuru') return bu_annai_(sh, col, rows, d);
  return { ok: false, err: 'cmd' };
}

/**
 * まとめて案内を送る（社長の一言の後だけ。honban:true が無ければ数えるだけ）。
 * d = {apps[], langs[], kikai[], fuda:"案内の名前", kenmei:{l:件名}, honbun:{l:本文（{tomeru} が止めるリンクになる）}, honban:true, tameshi_dake:true}
 * 同じ fuda で送った人には二度送らない。Google の残りが少なくなったら止まる（もう一度呼べば続きから）。
 */
function bu_annai_(sh, col, rows, d) {
  var fuda = String(d.fuda || '').replace(/[,\s]/g, '').slice(0, 30);
  if (!fuda) return { ok: false, err: 'fuda' };
  var hito = bu_shibori_(rows, d).filter(function (x) {
    if (d.tameshi_dake && !x.tameshi) return false;
    if (!d.tameshi_dake && x.tameshi) return false;
    return x.annai.indexOf(fuda) < 0;
  });
  var nai = [];
  hito.forEach(function (x) { if (!(d.kenmei || {})[x.l] || !(d.honbun || {})[x.l]) nai.push(x.l); });
  if (!d.honban) return { ok: true, kazoeta: hito.length, bun_ga_nai_kotoba: bu_uniq_(nai), google_nokori: MailApp.getRemainingDailyQuota() };
  if (nai.length) return { ok: false, err: 'bun', bun_ga_nai_kotoba: bu_uniq_(nai) };
  var okutta = 0;
  for (var i = 0; i < hito.length; i++) {
    if (MailApp.getRemainingDailyQuota() < 5) break;
    var x = hito[i];
    var hon = String(d.honbun[x.l]).replace('{tomeru}', BU_SITE + 'beta/teishi/?t=' + x.fuda + '&l=' + x.l);
    MailApp.sendEmail({ to: x.mail, subject: String(d.kenmei[x.l]), body: hon, name: BU_FROM_NAME, replyTo: BU_REPLY_TO });
    sh.getRange(x.r, col['案内済み'] + 1).setValue(x.annai.concat([fuda]).join(','));
    okutta++;
  }
  return { ok: true, okutta: okutta, nokori: hito.length - okutta };
}

// ───────── 下回り ─────────

function bu_sheet_() {
  var ss = SpreadsheetApp.openById(BU_SHEET_ID);
  var sh = ss.getSheetByName(BU_SHEET_NAME);
  if (!sh) {
    sh = ss.getSheets()[0];
    sh.setName(BU_SHEET_NAME);
  }
  var h = sh.getRange(1, 1, 1, BU_HEAD.length).getValues()[0];
  if (String(h[0]) !== BU_HEAD[0]) {
    sh.getRange(1, 1, 1, BU_HEAD.length).setValues([BU_HEAD]).setFontWeight('bold');
    sh.setFrozenRows(1);
  }
  return sh;
}

function bu_cols_(sh) {
  var h = sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0];
  var col = {};
  BU_HEAD.forEach(function (name) {
    var i = h.indexOf(name);
    if (i < 0) throw new Error('見出しが無い: ' + name);
    col[name] = i;
  });
  return col;
}

function bu_sagasu_(sh, c, v) {
  var n = sh.getLastRow() - 1;
  if (n < 1) return -1;
  var vals = sh.getRange(2, c + 1, n, 1).getValues();
  for (var i = 0; i < vals.length; i++) if (String(vals[i][0]).toLowerCase() === v) return i + 2;
  return -1;
}

function bu_zenbu_(sh, col) {
  var n = sh.getLastRow() - 1;
  if (n < 1) return [];
  return sh.getRange(2, 1, n, BU_HEAD.length).getValues().map(function (v, i) {
    var sp = function (s) { return String(s || '').split(',').filter(String); };
    return {
      r: i + 2, mail: String(v[col['メール']]), apps: sp(v[col['アプリ']]), kikai: sp(v[col['機械']]),
      l: String(v[col['言葉']]), joutai: String(v[col['状態']]), fuda: String(v[col['止める札']]),
      tameshi: String(v[col['試し']]) !== '', annai: sp(v[col['案内済み']])
    };
  });
}

function bu_shibori_(rows, d) {
  var apps = bu_erabu_(d.apps, BU_APPS), langs = bu_erabu_(d.langs, BU_LANGS), kikai = bu_erabu_(d.kikai, BU_KIKAI);
  return rows.filter(function (x) {
    if (x.joutai === '停止') return false;
    if (apps.length && !x.apps.some(function (a) { return apps.indexOf(a) >= 0; })) return false;
    if (langs.length && langs.indexOf(x.l) < 0) return false;
    if (kikai.length && !x.kikai.some(function (a) { return kikai.indexOf(a) >= 0; })) return false;
    return true;
  });
}

function bu_mail_ok_(m) {
  return m.length >= 6 && m.length <= 254 && /^[a-z0-9][a-z0-9._%+'-]*@[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*\.[a-z]{2,}$/.test(m);
}

function bu_erabu_(x, yoi) {
  var a = Array.isArray(x) ? x : [];
  var out = [];
  a.forEach(function (v) { v = String(v); if (yoi.indexOf(v) >= 0 && out.indexOf(v) < 0) out.push(v); });
  return out;
}

function bu_awaseru_(mae, tasu) {
  var out = String(mae || '').split(',').filter(String);
  tasu.forEach(function (v) { if (out.indexOf(v) < 0) out.push(v); });
  return out;
}

function bu_uniq_(a) { return a.filter(function (v, i) { return a.indexOf(v) === i; }); }

function bu_kazoeru_(c, k, max, byou) {
  var n = Number(c.get(k) || 0);
  if (n >= max) return false;
  c.put(k, String(n + 1), byou);
  return true;
}

function bu_hash_(s) {
  return Utilities.base64EncodeWebSafe(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, s)).slice(0, 22);
}

/** 表で化けないように（= + - @ で始まる字は ' を付ける） */
function bu_moji_(v) {
  if (typeof v !== 'string') return v;
  return /^[=+\-@]/.test(v) ? "'" + v : v;
}

function bu_furui_kesu_(p, kyou) {
  var keys = p.getKeys();
  keys.forEach(function (k) { if (k.indexOf('kakunin_') === 0 && k !== 'kakunin_' + kyou && k < 'kakunin_' + kyou) p.deleteProperty(k); });
}

function bu_json_(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}
