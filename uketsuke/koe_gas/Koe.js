/**
 * 声と音楽の応募の受け口（2026-11-30 社長「声の会社なんだからさ、お問い合わせのところにさ、音声投稿フォームみたいなの作ってさ、
 * 応募はもうご気軽にこちらからみたいな感じで、プロアマ問わず…門戸広くしようよ、門戸。」）
 * 頁：https://kailab.co.jp/koe/（docs/koe/index.html）
 * 置き場：KAI Lab の Google アカウントの Apps Script（Webアプリ・だれでも呼べる・自分として実行）。ベータ受付とは別の物
 * （ドライブの許可を足すため。ベータ受付・相談・問い合わせを、許可の押し直しで止めないように分けた）。
 * 届いた物：ドライブのフォルダ「KAI 声と音楽の応募」（初めて届いた時に作る・人には共有しない）と、その中の表「応募の一覧」に1行。
 *
 * 公開の口（頁から呼ぶ・本文は text/plain の JSON）
 *   {a:"oubo", shurui:"kantoku"|"ongaku"|"koe"|"amb", namae, mail, hito, serifu, link（改行で複数・監督は過去の作品）, l, cid, hp, t,
 *    fairu:{na, kata, b64}?}                       … 1回で送る（ファイルは 20MB まで）
 *   {a:"hajime", …上と同じ…, fairu:{na, kata, ookisa}} → {ok, id}   … 分けて送る時の始め（ドライブに置き場を取る）
 *   {a:"kakera", id, i, b64}                        … 分けた1つ（4MB ずつ・順番に）
 *   {a:"owari", id}                                 … 分けて送り終わった（表に1行）
 * 管理の口（鍵 KOE_KANRI_KEY が要る・Himitsu.js＝公開の倉庫に入れない）
 *   {a:"kanri", key, cmd:"joutai"|"kesu", ban}      … 数を見る／受付番号の行とファイルを消す（試しの行を消す用）
 * 不具合の報告（a が fu_ で始まる物）は Fuguai.js（同じ許可のまま同居）。
 * 外から呼ばせない関数は名前を _ で終える。
 */

var KO_HEAD = ['日時', '受付番号', '種類', '名前', 'メール', 'ひと言', '台詞', 'ファイル', '聞ける所のリンク', '言葉', '状態'];
var KO_FOLDER = 'KAI 声と音楽の応募';
var KO_SHEET = '応募の一覧';
var KO_SHURUI = { kantoku: '監督', ongaku: '音楽', koe: '声優', amb: '縁ything 公式アンバサダー' };   // 2026-11-30 社長の決め：募集は監督・音楽・声優（＋アンバサダー）
var KO_SERIFU = ['', 'free', 'en_kataribe', 'en_otoko', 'en_onesan', 'babel_kataribe'];
var KO_MAX = 20 * 1024 * 1024 + 512 * 1024;   // 20MB（少しの余り）
var KO_DRIVE_ERR = '';
var KO_KAKERA = 4 * 1024 * 1024;              // 分けて送る時の1つの大きさ（256KB の倍数）
var KO_HAYASUGI_MS = 3000;
var KO_CID_MAX = 6;        // 同じブラウザから 1時間に何回まで
var KO_MAIL_MAX = 4;       // 同じアドレスから 1時間に何回まで
var KO_ZENTAI_MAX = 30;    // 全体で 10分に何回まで
var KO_NICHI_MAX = 120;    // 全体で 1日に何件まで
var KO_KATA = {            // 受ける音の種類 → 拡張子
  'audio/mpeg': 'mp3', 'audio/mp3': 'mp3', 'audio/mp4': 'm4a', 'audio/x-m4a': 'm4a', 'audio/m4a': 'm4a', 'audio/aac': 'm4a',
  'video/mp4': 'mp4', 'video/quicktime': 'mov', 'audio/wav': 'wav', 'audio/x-wav': 'wav', 'audio/wave': 'wav', 'audio/vnd.wave': 'wav',
  'audio/webm': 'webm', 'video/webm': 'webm', 'audio/ogg': 'ogg'
};

function doPost(e) {
  var d = {};
  try { d = JSON.parse((e && e.postData && e.postData.contents) || '{}'); } catch (err) { return ko_json_({ ok: false, err: 'yomenai' }); }
  try {
    if (d.a === 'oubo') return ko_json_(ko_oubo_(d));
    if (d.a === 'hajime') return ko_json_(ko_hajime_(d));
    if (d.a === 'kakera') return ko_json_(ko_kakera_(d));
    if (d.a === 'owari') return ko_json_(ko_owari_(d));
    if (d.a === 'kanri') return ko_json_(ko_kanri_(d));
    if (String(d.a || '').indexOf('fu_') === 0) return ko_json_(fu_post_(d));   // 不具合の報告（Fuguai.js）
  } catch (err) {
    console.error(err && err.stack || err);
    return ko_json_({ ok: false, err: 'naibu' });
  }
  return ko_json_({ ok: false, err: 'shiranai' });
}

function doGet() {
  return ko_json_({ ok: true, name: 'KAI Lab koe uketsuke' });
}

/** 最初に1回、エディタでこれを選んで「実行」→ Google の許可の画面が出る（社長が押す）。置き場を作って数を返す。 */
function kyoka() {
  var o = ko_okiba_();
  var msg = '準備できました。フォルダ「' + KO_FOLDER + '」と表「' + KO_SHEET + '」に応募が貯まります。今の行の数：' + (o.sh.getLastRow() - 1);
  console.log(msg);
  return msg;
}

// ───────── 受ける ─────────

/** 欄を確かめ、連打を止める。戻り＝{err} か {kakunin:{…}} */
function ko_kakunin_(d) {
  if (String(d.hp || '') !== '') return { damari: true };                 // 見えない罠の欄に字がある＝機械（黙って捨てる）
  if (Number(d.t || 0) < KO_HAYASUGI_MS) return { damari: true };         // 早すぎる＝機械
  var shurui = KO_SHURUI[String(d.shurui)] ? String(d.shurui) : '';
  if (!shurui) return { err: 'shurui' };
  var namae = ko_moji_(d.namae, 60);
  if (!namae) return { err: 'namae' };
  var mail = String(d.mail || '').trim().toLowerCase();
  if (!ko_mail_ok_(mail)) return { err: 'mail' };
  var hito = ko_moji_(d.hito, 1000);
  var serifu = KO_SERIFU.indexOf(String(d.serifu || '')) >= 0 ? String(d.serifu || '') : '';
  var links = String(d.link || '').split(/\s+/).filter(String);
  if (links.length > 8) return { err: 'link' };
  for (var li = 0; li < links.length; li++) if (links[li].length > 400 || !/^https:\/\/[^\s"<>]+$/i.test(links[li])) return { err: 'link' };
  var link = links.join('\n');
  var l = String(d.l) === 'en' ? 'en' : 'ja';
  var cid = String(d.cid || '').replace(/[^a-z0-9]/gi, '').slice(0, 40);
  if (!cid) return { err: 'renda' };
  var f = d.fairu || null;
  if (shurui === 'koe' && !f) return { err: 'fairu' };
  if (shurui === 'ongaku' && !f && !link) return { err: 'fairu' };
  if (shurui === 'kantoku' && !link) return { err: 'link' };   // 監督は過去の作品のリンクが要る（ファイルは任意）
  if (f) {
    var kata = String(f.kata || '').toLowerCase().split(';')[0].trim();
    var ext = KO_KATA[kata] || ko_ext_na_(f.na);
    if (!ext) return { err: 'kata' };
    f = { na: ko_moji_(f.na, 120), kata: kata, ext: ext, b64: f.b64, ookisa: Number(f.ookisa || 0) };
  }

  var c = CacheService.getScriptCache();
  if (!ko_kazoeru_(c, 'kz', KO_ZENTAI_MAX, 600)) return { err: 'konzatsu' };
  if (!ko_kazoeru_(c, 'kc' + cid, KO_CID_MAX, 3600)) return { err: 'renda' };
  if (!ko_kazoeru_(c, 'km' + ko_hash_(mail), KO_MAIL_MAX, 3600)) return { err: 'renda' };
  var p = PropertiesService.getScriptProperties();
  var kyou = Utilities.formatDate(new Date(), 'Asia/Tokyo', 'yyyyMMdd');
  var nk = 'oubo_' + kyou;
  var n = Number(p.getProperty(nk) || 0);
  if (n >= KO_NICHI_MAX) return { err: 'kyou' };
  p.setProperty(nk, String(n + 1));
  p.getKeys().forEach(function (k) { if (k.indexOf('oubo_') === 0 && k < nk) p.deleteProperty(k); });
  return { kakunin: { shurui: shurui, namae: namae, mail: mail, hito: hito, serifu: serifu, link: link, l: l, f: f, dare: ko_hash_(mail) + ',' + ko_hash_('c' + cid) } };
}

function ko_oubo_(d) {
  var k = ko_kakunin_(d);
  if (k.damari) return { ok: true };
  if (k.err) return { ok: false, err: k.err };
  var v = k.kakunin, now = new Date(), ban = ko_ban_(now), url = '';
  if (v.f) {
    var bytes;
    try { bytes = Utilities.base64Decode(String(v.f.b64 || '')); } catch (err) { return { ok: false, err: 'fairu' }; }
    if (!bytes.length || bytes.length > KO_MAX) return { ok: false, err: 'ookii' };
    if (!ko_oto_ka_(bytes, v.f.ext)) return { ok: false, err: 'kata' };
    var basho = ko_drive_hajime_(ko_fairu_na_(now, ban, v), v.f.ext, bytes.length);
    if (!basho) return { ok: false, err: 'drive' };
    var r1 = UrlFetchApp.fetch(basho, { method: 'put', muteHttpExceptions: true, contentType: ko_mime_(v.f.ext), payload: bytes });
    if (r1.getResponseCode() !== 200 && r1.getResponseCode() !== 201) { console.warn('oubo ' + r1.getResponseCode() + ' ' + String(r1.getContentText()).slice(0, 200)); return { ok: false, err: 'drive' }; }
    url = JSON.parse(r1.getContentText()).webViewLink || '';
  }
  ko_gyou_(now, ban, v, url, '受付');
  ko_shirase_(v, ban);
  return { ok: true, ban: ban };
}

/** 分けて送る：始め。ドライブに「途中」の置き場（resumable upload）を取る。 */
function ko_hajime_(d) {
  var k = ko_kakunin_(d);
  if (k.damari) return { ok: true, damari: true };
  if (k.err) return { ok: false, err: k.err };
  var v = k.kakunin;
  if (!v.f || !(v.f.ookisa > 0) || v.f.ookisa > KO_MAX) return { ok: false, err: 'ookii' };
  var now = new Date(), ban = ko_ban_(now);
  var basho = ko_drive_hajime_(ko_fairu_na_(now, ban, v), v.f.ext, v.f.ookisa);
  if (!basho) return { ok: false, err: 'drive' };
  var id = Utilities.getUuid().replace(/-/g, '');
  delete v.f.b64;
  CacheService.getScriptCache().put('ku' + id, JSON.stringify({ basho: basho, v: v, ban: ban, at: now.getTime(), tsugi: 0, okuru: 0 }), 3600);
  return { ok: true, id: id, kakera: KO_KAKERA };
}

function ko_kakera_(d) {
  var c = CacheService.getScriptCache();
  var id = String(d.id || '').replace(/[^a-z0-9]/gi, '');
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(30000)) return { ok: false, err: 'konzatsu' };
  try {
    var s = c.get('ku' + id);
    if (!s) return { ok: false, err: 'id' };
    var u = JSON.parse(s);
    var i = Number(d.i);
    if (i !== u.tsugi) return { ok: false, err: 'jun', tsugi: u.tsugi };
    var bytes = Utilities.base64Decode(String(d.b64 || ''));
    var owari = u.okuru + bytes.length >= u.v.f.ookisa;
    if (!bytes.length || u.okuru + bytes.length > u.v.f.ookisa || (!owari && bytes.length % (256 * 1024) !== 0)) return { ok: false, err: 'ookisa' };
    if (i === 0 && !ko_oto_ka_(bytes, u.v.f.ext)) return { ok: false, err: 'kata' };
    var r = UrlFetchApp.fetch(u.basho, {
      method: 'put', muteHttpExceptions: true, contentType: ko_mime_(u.v.f.ext), payload: bytes,
      headers: { 'Content-Range': 'bytes ' + u.okuru + '-' + (u.okuru + bytes.length - 1) + '/' + u.v.f.ookisa }
    });
    var code = r.getResponseCode();
    if (owari ? (code !== 200 && code !== 201) : code !== 308) { console.warn('kakera ' + code + ' ' + String(r.getContentText()).slice(0, 200)); return { ok: false, err: 'drive' }; }
    u.okuru += bytes.length;
    u.tsugi = i + 1;
    if (owari) u.url = JSON.parse(r.getContentText()).webViewLink || '';
    c.put('ku' + id, JSON.stringify(u), 3600);
    return { ok: true, okutta: u.okuru };
  } finally {
    lock.releaseLock();
  }
}

function ko_owari_(d) {
  var c = CacheService.getScriptCache();
  var id = String(d.id || '').replace(/[^a-z0-9]/gi, '');
  var s = c.get('ku' + id);
  if (!s) return { ok: false, err: 'id' };
  var u = JSON.parse(s);
  if (!u.url || u.okuru !== u.v.f.ookisa) return { ok: false, err: 'mada' };
  c.remove('ku' + id);
  ko_gyou_(new Date(u.at), u.ban, u.v, u.url, '受付');
  ko_shirase_(u.v, u.ban);
  return { ok: true, ban: u.ban };
}

/** 届いた知らせ：メールを送る許可を持つベータ受付の Apps Script に「知らせて」と頼む（ここに送る許可を足すと社長の押し直しが要るため）。
 *  宛先・まとめ方（同じ人が 30分の内に続けた分は1通）はあちら（uketsuke/gas/KoeShirase.js）。だめでも応募は受けたままにする。 */
function ko_shirase_(v, ban) {
  if (typeof KOE_SHIRASE_URL !== 'string' || typeof KOE_SHIRASE_KEY !== 'string') return;
  try {
    var sid = PropertiesService.getScriptProperties().getProperty('SHEET_ID');
    var r = UrlFetchApp.fetch(KOE_SHIRASE_URL, {
      method: 'post', contentType: 'text/plain', muteHttpExceptions: true, followRedirects: true,
      payload: JSON.stringify({ a: 'koe_shirase', key: KOE_SHIRASE_KEY, shurui: KO_SHURUI[v.shurui], namae: v.namae, ban: ban, dare: v.dare || '', henshin: v.mail || '',
                                hyou: sid ? 'https://docs.google.com/spreadsheets/d/' + sid + '/edit' : '' })
    });
    if (r.getResponseCode() !== 200) console.warn('shirase ' + r.getResponseCode());
  } catch (err) {
    console.warn('shirase ' + err);
  }
}

// ───────── 管理 ─────────

function ko_kanri_(d) {
  if (typeof KOE_KANRI_KEY !== 'string' || KOE_KANRI_KEY.length < 20 || String(d.key || '') !== KOE_KANRI_KEY) return { ok: false, err: 'kagi' };
  var o;
  try { o = ko_okiba_(); } catch (err) { return { ok: false, err: 'okiba', m: String(err && err.message || err).slice(0, 300) }; }   // 鍵のある管理の口にだけ、つまずきの中身を返す
  if (d.cmd === 'joutai') {
    return { ok: true, gyou: o.sh.getLastRow() - 1, kyou: Number(PropertiesService.getScriptProperties().getProperty('oubo_' + Utilities.formatDate(new Date(), 'Asia/Tokyo', 'yyyyMMdd')) || 0) };
  }
  if (d.cmd === 'saigo') {   // 最後の数行（受付番号・種類・ファイルの大きさ）＝届いたかを確かめる用。名前やメールは返さない
    var m0 = o.sh.getLastRow() - 1, k0 = Math.min(Math.max(1, Number(d.kazu) || 3), 10);
    if (m0 < 1) return { ok: true, gyou: [] };
    var w = o.sh.getRange(Math.max(2, m0 + 2 - k0), 1, Math.min(k0, m0), KO_HEAD.length).getValues();
    return { ok: true, gyou: w.map(function (x) {
      var mm = String(x[7]).match(/\/d\/([a-zA-Z0-9_-]+)/), size = null, folder = false;
      if (mm) { var fl = ko_drive_('get', mm[1] + '?fields=size,parents,trashed'); if (fl) { size = Number(fl.size); folder = (fl.parents || []).indexOf(o.folder) >= 0 && !fl.trashed; } }
      return { ban: String(x[1]), shurui: String(x[2]), serifu: String(x[6]), ookisa: size, folder_ni: folder, joutai: String(x[10]) };
    }) };
  }
  if (d.cmd === 'kesu') {
    var ban = String(d.ban || '');
    var n = o.sh.getLastRow() - 1;
    if (!ban || n < 1) return { ok: false, err: 'nai' };
    var v = o.sh.getRange(2, 1, n, KO_HEAD.length).getValues();
    for (var i = v.length - 1; i >= 0; i--) {
      if (String(v[i][1]) !== ban) continue;
      var m = String(v[i][7]).match(/\/d\/([a-zA-Z0-9_-]+)/);
      if (m) ko_drive_('patch', m[1], { trashed: true });
      o.sh.deleteRow(i + 2);
      return { ok: true, keshita: ban, fairu: !!m };
    }
    return { ok: false, err: 'nai' };
  }
  return { ok: false, err: 'cmd' };
}

// ───────── 置き場 ─────────

function ko_okiba_() {
  // ドライブはこのアプリが作った物だけを触る許可（drive.file）なので、DriveApp ではなくドライブの API を直に呼ぶ
  var p = PropertiesService.getScriptProperties();
  var fid = p.getProperty('FOLDER_ID'), sid = p.getProperty('SHEET_ID'), ss = null;
  try { if (sid) ss = SpreadsheetApp.openById(sid); } catch (err) { ss = null; }
  if (!fid || !ss) {
    var lock = LockService.getScriptLock();
    lock.waitLock(30000);
    try {
      fid = p.getProperty('FOLDER_ID'); sid = p.getProperty('SHEET_ID');
      var f0 = fid ? ko_drive_('get', fid + '?fields=id,trashed') : null;
      if (!f0 || f0.trashed) {
        f0 = ko_drive_('post', '?fields=id', { name: KO_FOLDER, mimeType: 'application/vnd.google-apps.folder' });
        if (!f0) throw new Error('folder を作れない ' + KO_DRIVE_ERR);
        fid = f0.id; p.setProperty('FOLDER_ID', fid);
      }
      try { ss = sid ? SpreadsheetApp.openById(sid) : null; } catch (err) { ss = null; }
      if (!ss) {
        ss = SpreadsheetApp.create(KO_SHEET);
        ko_drive_('patch', ss.getId() + '?addParents=' + fid + '&removeParents=root', {});   // フォルダの中へ（だめでも表は使える）
        var sh0 = ss.getSheets()[0];
        sh0.setName(KO_SHEET);
        sh0.getRange(1, 1, 1, KO_HEAD.length).setValues([KO_HEAD]).setFontWeight('bold');
        sh0.setFrozenRows(1);
        p.setProperty('SHEET_ID', ss.getId());
      }
    } finally {
      lock.releaseLock();
    }
  }
  return { folder: fid, ss: ss, sh: ss.getSheetByName(KO_SHEET) || ss.getSheets()[0] };
}

/** ドライブの API（v3）を呼ぶ。戻り＝JSON か null */
function ko_drive_(how, path, body) {
  var o = { method: how, muteHttpExceptions: true, headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() } };
  if (body) { o.contentType = 'application/json; charset=UTF-8'; o.payload = JSON.stringify(body); }
  var r = UrlFetchApp.fetch('https://www.googleapis.com/drive/v3/files' + (path.charAt(0) === '?' ? path : '/' + path), o);
  if (r.getResponseCode() >= 300) { KO_DRIVE_ERR = how + ' ' + r.getResponseCode() + ' ' + String(r.getContentText()).replace(/\s+/g, ' ').slice(0, 240); console.warn('drive ' + KO_DRIVE_ERR); return null; }
  return JSON.parse(r.getContentText() || '{}');
}

/** ドライブのフォルダに、音のファイルの置き場（resumable upload）を取る。戻り＝送り先 か '' */
function ko_drive_hajime_(na, ext, ookisa) {
  var o = ko_okiba_();
  var r = UrlFetchApp.fetch('https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&fields=id,webViewLink', {
    method: 'post', contentType: 'application/json; charset=UTF-8', muteHttpExceptions: true,
    headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken(), 'X-Upload-Content-Type': ko_mime_(ext), 'X-Upload-Content-Length': String(ookisa) },
    payload: JSON.stringify({ name: na, parents: [o.folder] })
  });
  var basho = r.getHeaders()['Location'] || r.getHeaders()['location'];
  if (r.getResponseCode() !== 200 || !basho) { console.warn('hajime ' + r.getResponseCode() + ' ' + String(r.getContentText()).slice(0, 200)); return ''; }
  return basho;
}

function ko_gyou_(now, ban, v, url, joutai) {
  var o = ko_okiba_();
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    var at = o.sh.getLastRow() + 1;
    o.sh.getRange(at, 1, 1, KO_HEAD.length).setNumberFormat('@').setValues([[
      ko_jikoku_(now), ban, KO_SHURUI[v.shurui], v.namae, v.mail, v.hito, v.serifu, url, v.link, v.l, joutai
    ].map(ko_hyou_moji_)]);
  } finally {
    lock.releaseLock();
  }
}

// ───────── 小物 ─────────

/** 中身の頭を見て、音のファイルかを確かめる（名前や種類の札だけを信じない） */
function ko_oto_ka_(b, ext) {
  function s(i, n) { var o = ''; for (var j = 0; j < n; j++) o += String.fromCharCode(b[i + j] & 255); return o; }
  if (b.length < 12) return false;
  var x0 = b[0] & 255, x1 = b[1] & 255;
  if (ext === 'mp3') return s(0, 3) === 'ID3' || (x0 === 0xff && (x1 & 0xe0) === 0xe0);
  if (ext === 'm4a') return s(4, 4) === 'ftyp' || (x0 === 0xff && (x1 & 0xf6) === 0xf0);   // mp4 の箱か、ADTS の AAC
  if (ext === 'mp4' || ext === 'mov') return s(4, 4) === 'ftyp' || s(4, 4) === 'moov' || s(4, 4) === 'wide';   // 監督の作品（動画）
  if (ext === 'wav') return s(0, 4) === 'RIFF' && s(8, 4) === 'WAVE';
  if (ext === 'webm') return x0 === 0x1a && x1 === 0x45 && (b[2] & 255) === 0xdf && (b[3] & 255) === 0xa3;
  if (ext === 'ogg') return s(0, 4) === 'OggS';
  return false;
}

function ko_ext_na_(na) {
  var m = String(na || '').toLowerCase().match(/\.(mp3|m4a|mp4|mov|aac|wav|webm|ogg)$/);
  if (!m) return '';
  return { aac: 'm4a' }[m[1]] || m[1];
}

function ko_mime_(ext) {
  return { mp3: 'audio/mpeg', m4a: 'audio/mp4', mp4: 'video/mp4', mov: 'video/quicktime', wav: 'audio/wav', webm: 'audio/webm', ogg: 'audio/ogg' }[ext] || 'application/octet-stream';
}

function ko_fairu_na_(now, ban, v) {
  var na = String(v.namae).replace(/[\\\/:*?"<>|\u0000-\u001f]/g, '').slice(0, 30);
  return Utilities.formatDate(now, 'Asia/Tokyo', 'yyyyMMdd_HHmm') + '_' + v.shurui + (v.serifu ? '_' + v.serifu : '') + '_' + ban + '_' + na + '.' + v.f.ext;
}

function ko_ban_(now) {
  return 'K' + Utilities.formatDate(now, 'Asia/Tokyo', 'MMdd') + '-' + Utilities.getUuid().replace(/-/g, '').slice(0, 5).toUpperCase();
}

function ko_kazoeru_(c, k, max, byou) {
  var n = Number(c.get(k) || 0);
  if (n >= max) return false;
  c.put(k, String(n + 1), byou);
  return true;
}

function ko_hash_(s) {
  return Utilities.base64EncodeWebSafe(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, s)).slice(0, 22);
}

function ko_mail_ok_(m) {
  return m.length >= 6 && m.length <= 254 && /^[a-z0-9][a-z0-9._%+'-]*@[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*\.[a-z]{2,}$/.test(m);
}

function ko_moji_(s, max) {
  return String(s || '').replace(/[\u0000-\u0009\u000b-\u001f\u007f]/g, ' ').replace(/[ \t]+/g, ' ').trim().slice(0, max);
}

/** 表で化けないように（= + - @ で始まる字は ' を付ける） */
function ko_hyou_moji_(v) {
  if (typeof v !== 'string') return v;
  return /^[=+\-@]/.test(v) ? "'" + v : v;
}

function ko_jikoku_(d) {
  return Utilities.formatDate(d, 'Asia/Tokyo', 'yyyy-MM-dd HH:mm:ss');
}

function ko_json_(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}
