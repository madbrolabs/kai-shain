/**
 * 不具合の報告の受け口（2026-11-30 社長「これホームページ化だよな。ベータテストしてもらうやんか。バグ報告窓口ってあるんか？」）
 * 頁：https://kailab.co.jp/fuguai/（docs/fuguai/index.html・?soft= で初めからソフトを選ぶ・?lang=en で英語）
 * 置き場：声と音楽の応募の受け口と同じ Apps Script（許可がそろっている＝ドライブの drive.file・表・外へ呼ぶ。社長の許可の押し直しを増やさないため同居）。
 * 届いた物：ドライブのフォルダ「KAI 不具合の報告」（初めて届いた時に作る・人には共有しない）と、その中の表「不具合の一覧」に1行。
 * ソフトごとの主任の部屋へ回すのは、このPCの見張り atsume/fuguai_mihari.py（fu_kanri の list で「受付」の行を拾い、回したら kaku で「主任へ」）。
 *
 * 公開の口（頁から呼ぶ・本文は text/plain の JSON）
 *   {a:"fu_hajime", soft, ver, nani, itsu, kishu:{os, browser, gamen, kotoba, ua}, mail?, l, cid, hp, t, fairu:[{na, kata, ookisa}]（3つまで）}
 *        → {ok, ban}（ファイルなし＝もう表に1行）／{ok, id, ban, kakera}（ファイルあり＝続けて送る）
 *   {a:"fu_kakera", id, j（何番目のファイル）, i（何番目の切れ端）, b64}   … 4MB ずつ・順番に（最後の1つは小さくてよい）
 *   {a:"fu_owari", id} → {ok, ban}                                            … 送り終わった（表に1行・知らせ）
 * 管理の口（鍵 KOE_KANRI_KEY）
 *   {a:"fu_kanri", key, cmd:"joutai"|"list"|"kaku"|"kesu", ban, joutai, saki}
 */

var FU_HEAD = ['日時', '受付番号', 'ソフト', 'アプリの版', '何をしたら何が起きたか', 'いつ頃', '機種・OS', 'ブラウザ', '画面の大きさ', '言葉', '写真・録画', '連絡先のメール', '状態', '回した先'];
var FU_FOLDER = 'KAI 不具合の報告';
var FU_SHEET = '不具合の一覧';
var FU_SOFT = { enything: '縁ything', babel: 'バベル', kotodama: '言霊', dokudan: '独壇場', benten: '弁天', gijiroku: '超議事録', kai_account: 'KAIアカウント', site: 'このサイト', sonota: 'その他' };
var FU_MAX = 20 * 1024 * 1024 + 512 * 1024;
var FU_FAIRU_MAX = 3;
var FU_KATA = { 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'image/heic': 'heic', 'image/heif': 'heic', 'image/gif': 'gif',
                'video/mp4': 'mp4', 'video/quicktime': 'mov', 'video/webm': 'webm' };
var FU_CID_MAX = 6, FU_MAIL_MAX = 4, FU_ZENTAI_MAX = 30, FU_NICHI_MAX = 120;

function fu_post_(d) {
  if (d.a === 'fu_hajime') return fu_hajime_(d);
  if (d.a === 'fu_kakera') return fu_kakera_(d);
  if (d.a === 'fu_owari') return fu_owari_(d);
  if (d.a === 'fu_kanri') return fu_kanri_(d);
  return { ok: false, err: 'shiranai' };
}

function fu_hajime_(d) {
  if (String(d.hp || '') !== '') return { ok: true, damari: true };
  if (Number(d.t || 0) < KO_HAYASUGI_MS) return { ok: true, damari: true };
  var soft = FU_SOFT[String(d.soft)] ? String(d.soft) : '';
  if (!soft) return { ok: false, err: 'soft' };
  var nani = ko_moji_(String(d.nani || '').replace(/\r/g, ''), 3000);
  if (nani.length < 2) return { ok: false, err: 'nani' };
  var mail = String(d.mail || '').trim().toLowerCase();
  if (mail && !ko_mail_ok_(mail)) return { ok: false, err: 'mail' };
  var k = d.kishu || {};
  var v = {
    soft: soft, ver: ko_moji_(d.ver, 40), nani: nani, itsu: ko_moji_(d.itsu, 60), mail: mail,
    os: ko_moji_(k.os, 80), browser: ko_moji_(k.browser, 80), gamen: ko_moji_(k.gamen, 40), kotoba: ko_moji_(k.kotoba, 40), ua: ko_moji_(k.ua, 300),
    l: String(d.l) === 'en' ? 'en' : 'ja'
  };
  var cid = String(d.cid || '').replace(/[^a-z0-9]/gi, '').slice(0, 40);
  if (!cid) return { ok: false, err: 'renda' };
  var fl = Array.isArray(d.fairu) ? d.fairu : [];
  if (fl.length > FU_FAIRU_MAX) return { ok: false, err: 'kazu' };
  var fs = [];
  for (var j = 0; j < fl.length; j++) {
    var kata = String(fl[j].kata || '').toLowerCase().split(';')[0].trim();
    var ext = FU_KATA[kata] || fu_ext_na_(fl[j].na);
    var ookisa = Number(fl[j].ookisa || 0);
    if (!ext) return { ok: false, err: 'kata' };
    if (!(ookisa > 0) || ookisa > FU_MAX) return { ok: false, err: 'ookii' };
    fs.push({ na: ko_moji_(fl[j].na, 120), ext: ext, ookisa: ookisa });
  }
  var c = CacheService.getScriptCache();
  if (!ko_kazoeru_(c, 'fz', FU_ZENTAI_MAX, 600)) return { ok: false, err: 'konzatsu' };
  if (!ko_kazoeru_(c, 'fc' + cid, FU_CID_MAX, 3600)) return { ok: false, err: 'renda' };
  if (mail && !ko_kazoeru_(c, 'fm' + ko_hash_(mail), FU_MAIL_MAX, 3600)) return { ok: false, err: 'renda' };
  var p = PropertiesService.getScriptProperties();
  var nk = 'fuguai_' + Utilities.formatDate(new Date(), 'Asia/Tokyo', 'yyyyMMdd');
  var n = Number(p.getProperty(nk) || 0);
  if (n >= FU_NICHI_MAX) return { ok: false, err: 'kyou' };
  p.setProperty(nk, String(n + 1));
  p.getKeys().forEach(function (x) { if (x.indexOf('fuguai_') === 0 && x < nk) p.deleteProperty(x); });
  v.dare = (mail ? ko_hash_(mail) + ',' : '') + ko_hash_('c' + cid);

  var now = new Date(), ban = 'B' + Utilities.formatDate(now, 'Asia/Tokyo', 'MMdd') + '-' + Utilities.getUuid().replace(/-/g, '').slice(0, 5).toUpperCase();
  if (!fs.length) {
    fu_gyou_(now, ban, v, []);
    fu_shirase_(v, ban);
    return { ok: true, ban: ban };
  }
  var u = { v: v, ban: ban, at: now.getTime(), fs: [] };
  for (var q = 0; q < fs.length; q++) {
    var basho = fu_drive_hajime_(Utilities.formatDate(now, 'Asia/Tokyo', 'yyyyMMdd_HHmm') + '_' + soft + '_' + ban + '_' + (q + 1) + '.' + fs[q].ext, fs[q].ext, fs[q].ookisa);
    if (!basho) return { ok: false, err: 'drive' };
    u.fs.push({ basho: basho, ext: fs[q].ext, ookisa: fs[q].ookisa, okuru: 0, tsugi: 0, url: '' });
  }
  var id = Utilities.getUuid().replace(/-/g, '');
  c.put('fu' + id, JSON.stringify(u), 3600);
  return { ok: true, id: id, ban: ban, kakera: KO_KAKERA };
}

function fu_kakera_(d) {
  var c = CacheService.getScriptCache();
  var id = String(d.id || '').replace(/[^a-z0-9]/gi, '');
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(30000)) return { ok: false, err: 'konzatsu' };
  try {
    var s = c.get('fu' + id);
    if (!s) return { ok: false, err: 'id' };
    var u = JSON.parse(s), f = u.fs[Number(d.j)];
    if (!f) return { ok: false, err: 'j' };
    var i = Number(d.i);
    if (i !== f.tsugi) return { ok: false, err: 'jun', tsugi: f.tsugi };
    var bytes = Utilities.base64Decode(String(d.b64 || ''));
    var owari = f.okuru + bytes.length >= f.ookisa;
    if (!bytes.length || f.okuru + bytes.length > f.ookisa || (!owari && bytes.length % (256 * 1024) !== 0)) return { ok: false, err: 'ookisa' };
    if (i === 0 && !fu_e_ka_(bytes, f.ext)) return { ok: false, err: 'kata' };
    var r = UrlFetchApp.fetch(f.basho, {
      method: 'put', muteHttpExceptions: true, contentType: fu_mime_(f.ext), payload: bytes,
      headers: { 'Content-Range': 'bytes ' + f.okuru + '-' + (f.okuru + bytes.length - 1) + '/' + f.ookisa }
    });
    var code = r.getResponseCode();
    if (owari ? (code !== 200 && code !== 201) : code !== 308) { console.warn('fu_kakera ' + code + ' ' + String(r.getContentText()).slice(0, 200)); return { ok: false, err: 'drive' }; }
    f.okuru += bytes.length;
    f.tsugi = i + 1;
    if (owari) f.url = JSON.parse(r.getContentText()).webViewLink || '';
    c.put('fu' + id, JSON.stringify(u), 3600);
    return { ok: true, okutta: f.okuru };
  } finally {
    lock.releaseLock();
  }
}

function fu_owari_(d) {
  var c = CacheService.getScriptCache();
  var id = String(d.id || '').replace(/[^a-z0-9]/gi, '');
  var s = c.get('fu' + id);
  if (!s) return { ok: false, err: 'id' };
  var u = JSON.parse(s);
  for (var j = 0; j < u.fs.length; j++) if (!u.fs[j].url || u.fs[j].okuru !== u.fs[j].ookisa) return { ok: false, err: 'mada' };
  c.remove('fu' + id);
  fu_gyou_(new Date(u.at), u.ban, u.v, u.fs.map(function (f) { return f.url; }));
  fu_shirase_(u.v, u.ban);
  return { ok: true, ban: u.ban };
}

/** 届いた知らせ（応募と同じく、メールを送る許可を持つベータ受付に頼む・宛先とまとめ方はあちら）。だめでも報告は受けたまま。 */
function fu_shirase_(v, ban) {
  if (typeof KOE_SHIRASE_URL !== 'string' || typeof KOE_SHIRASE_KEY !== 'string') return;
  try {
    var sid = PropertiesService.getScriptProperties().getProperty('FU_SHEET_ID');
    var r = UrlFetchApp.fetch(KOE_SHIRASE_URL, {
      method: 'post', contentType: 'text/plain', muteHttpExceptions: true, followRedirects: true,
      payload: JSON.stringify({ a: 'fuguai_shirase', key: KOE_SHIRASE_KEY, soft: FU_SOFT[v.soft], nani: v.nani.slice(0, 200), ban: ban, dare: v.dare || '', henshin: v.mail || '',
                                hyou: sid ? 'https://docs.google.com/spreadsheets/d/' + sid + '/edit' : '' })
    });
    if (r.getResponseCode() !== 200) console.warn('fu_shirase ' + r.getResponseCode());
  } catch (err) {
    console.warn('fu_shirase ' + err);
  }
}

// ───────── 管理（見張りと試しの後片付け） ─────────

function fu_kanri_(d) {
  if (typeof KOE_KANRI_KEY !== 'string' || KOE_KANRI_KEY.length < 20 || String(d.key || '') !== KOE_KANRI_KEY) return { ok: false, err: 'kagi' };
  var o;
  try { o = fu_okiba_(); } catch (err) { return { ok: false, err: 'okiba', m: String(err && err.message || err).slice(0, 300) }; }
  var n = o.sh.getLastRow() - 1;
  var v = n > 0 ? o.sh.getRange(2, 1, n, FU_HEAD.length).getValues() : [];
  if (d.cmd === 'joutai') return { ok: true, gyou: n };
  if (d.cmd === 'list') {   // 見張りが回す分（状態＝受付）。中身は見張りが主任の部屋へ回すためだけに使う
    var out = [];
    v.forEach(function (x) {
      if (String(x[12]) !== '受付' && !d.zenbu) return;
      var fl = String(x[10]).split('\n').filter(String), sizes = [];
      if (d.ookisa) fl.forEach(function (u) { var m = u.match(/\/d\/([a-zA-Z0-9_-]+)/); var f = m ? ko_drive_('get', m[1] + '?fields=size,parents,trashed') : null; sizes.push(f ? { ookisa: Number(f.size), folder_ni: (f.parents || []).indexOf(o.folder) >= 0 && !f.trashed } : null); });
      var soft = '';
      for (var s in FU_SOFT) if (FU_SOFT[s] === String(x[2])) soft = s;
      out.push({ nichiji: String(x[0]), ban: String(x[1]), soft: soft, soft_na: String(x[2]), ver: String(x[3]), nani: String(x[4]), itsu: String(x[5]),
                 os: String(x[6]), browser: String(x[7]), gamen: String(x[8]), kotoba: String(x[9]), fairu: fl, ookisa: sizes, mail_ari: !!String(x[11]), joutai: String(x[12]) });
    });
    return { ok: true, gyou: out, hyou: o.ss.getUrl() };
  }
  var ban = String(d.ban || '');
  for (var i = v.length - 1; i >= 0 && ban; i--) {
    if (String(v[i][1]) !== ban) continue;
    if (d.cmd === 'kaku') {
      o.sh.getRange(i + 2, 13, 1, 2).setNumberFormat('@').setValues([[ko_moji_(d.joutai, 20) || '主任へ', ko_moji_(d.saki, 60)].map(ko_hyou_moji_)]);
      return { ok: true };
    }
    if (d.cmd === 'kesu') {
      var k = 0;
      String(v[i][10]).split('\n').forEach(function (u) { var m = u.match(/\/d\/([a-zA-Z0-9_-]+)/); if (m && ko_drive_('patch', m[1], { trashed: true })) k++; });
      o.sh.deleteRow(i + 2);
      return { ok: true, keshita: ban, fairu: k };
    }
  }
  return { ok: false, err: ban ? 'nai' : 'cmd' };
}

// ───────── 置き場 ─────────

function fu_okiba_() {
  var p = PropertiesService.getScriptProperties();
  var fid = p.getProperty('FU_FOLDER_ID'), sid = p.getProperty('FU_SHEET_ID'), ss = null;
  try { if (sid) ss = SpreadsheetApp.openById(sid); } catch (err) { ss = null; }
  if (!fid || !ss) {
    var lock = LockService.getScriptLock();
    lock.waitLock(30000);
    try {
      fid = p.getProperty('FU_FOLDER_ID'); sid = p.getProperty('FU_SHEET_ID');
      var f0 = fid ? ko_drive_('get', fid + '?fields=id,trashed') : null;
      if (!f0 || f0.trashed) {
        f0 = ko_drive_('post', '?fields=id', { name: FU_FOLDER, mimeType: 'application/vnd.google-apps.folder' });
        if (!f0) throw new Error('folder を作れない ' + KO_DRIVE_ERR);
        fid = f0.id; p.setProperty('FU_FOLDER_ID', fid);
      }
      try { ss = sid ? SpreadsheetApp.openById(sid) : null; } catch (err) { ss = null; }
      if (!ss) {
        ss = SpreadsheetApp.create(FU_SHEET);
        ko_drive_('patch', ss.getId() + '?addParents=' + fid + '&removeParents=root', {});
        var sh0 = ss.getSheets()[0];
        sh0.setName(FU_SHEET);
        sh0.getRange(1, 1, 1, FU_HEAD.length).setValues([FU_HEAD]).setFontWeight('bold');
        sh0.setFrozenRows(1);
        p.setProperty('FU_SHEET_ID', ss.getId());
      }
    } finally {
      lock.releaseLock();
    }
  }
  return { folder: fid, ss: ss, sh: ss.getSheetByName(FU_SHEET) || ss.getSheets()[0] };
}

function fu_drive_hajime_(na, ext, ookisa) {
  var o = fu_okiba_();
  var r = UrlFetchApp.fetch('https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&fields=id,webViewLink', {
    method: 'post', contentType: 'application/json; charset=UTF-8', muteHttpExceptions: true,
    headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken(), 'X-Upload-Content-Type': fu_mime_(ext), 'X-Upload-Content-Length': String(ookisa) },
    payload: JSON.stringify({ name: na, parents: [o.folder] })
  });
  var basho = r.getHeaders()['Location'] || r.getHeaders()['location'];
  if (r.getResponseCode() !== 200 || !basho) { console.warn('fu_hajime ' + r.getResponseCode() + ' ' + String(r.getContentText()).slice(0, 200)); return ''; }
  return basho;
}

function fu_gyou_(now, ban, v, urls) {
  var o = fu_okiba_();
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    var at = o.sh.getLastRow() + 1;
    o.sh.getRange(at, 1, 1, FU_HEAD.length).setNumberFormat('@').setValues([[
      ko_jikoku_(now), ban, FU_SOFT[v.soft], v.ver, v.nani, v.itsu, v.os, v.browser + (v.ua ? '\n' + v.ua : ''), v.gamen, v.kotoba + ' / ' + v.l, urls.join('\n'), v.mail, '受付', ''
    ].map(ko_hyou_moji_)]);
  } finally {
    lock.releaseLock();
  }
}

// ───────── 小物 ─────────

/** 中身の頭を見て、写真か動画かを確かめる */
function fu_e_ka_(b, ext) {
  function s(i, n) { var o = ''; for (var j = 0; j < n; j++) o += String.fromCharCode(b[i + j] & 255); return o; }
  if (b.length < 12) return false;
  var x0 = b[0] & 255, x1 = b[1] & 255, x2 = b[2] & 255;
  if (ext === 'jpg') return x0 === 0xff && x1 === 0xd8 && x2 === 0xff;
  if (ext === 'png') return x0 === 0x89 && s(1, 3) === 'PNG';
  if (ext === 'gif') return s(0, 4) === 'GIF8';
  if (ext === 'webp') return s(0, 4) === 'RIFF' && s(8, 4) === 'WEBP';
  if (ext === 'heic' || ext === 'mp4' || ext === 'mov') return s(4, 4) === 'ftyp' || s(4, 4) === 'moov' || s(4, 4) === 'wide' || s(4, 4) === 'mdat';
  if (ext === 'webm') return x0 === 0x1a && x1 === 0x45 && x2 === 0xdf && (b[3] & 255) === 0xa3;
  return false;
}

function fu_ext_na_(na) {
  var m = String(na || '').toLowerCase().match(/\.(jpe?g|png|webp|heic|heif|gif|mp4|mov|webm)$/);
  if (!m) return '';
  return { jpeg: 'jpg', heif: 'heic' }[m[1]] || m[1];
}

function fu_mime_(ext) {
  return { jpg: 'image/jpeg', png: 'image/png', webp: 'image/webp', heic: 'image/heic', gif: 'image/gif', mp4: 'video/mp4', mov: 'video/quicktime', webm: 'video/webm' }[ext] || 'application/octet-stream';
}
