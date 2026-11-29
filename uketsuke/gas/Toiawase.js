/**
 * 社員ページの「合言葉がわからない方はこちら」の問い合わせ（2026-11-30 社長「合言葉ページのところに合言葉がわからない方はっていう風に、
 * 問い合わせ窓口つけてあげて、その時僕に連絡ください。…私が OK って言ったら、すぐ教えてあげてください。」）
 *
 * 公開の口（社員ページの入口から呼ぶ）
 *   POST {a:"toiawase", namae, mail, id, hito, cid, hp, t}  … 表「合言葉の問い合わせ」に1行足すだけ（ここではメールを送らない）
 * 管理の口（鍵 BU_KANRI_KEY が要る・社長の PC の見張り atsume/toiawase_mihari.py が呼ぶ・2026-11-30 決裁ボタン廃止で総務部へ送る形）
 *   {cmd:"toi_list"}                         … まだ済んでいない行（状態＝受付・決裁待ち・総務部へ）
 *   {cmd:"toi_kaku", r, mail, joutai, kessai, memo} … 行の状態を書く
 *   {cmd:"toi_okuru", r, mail, kenmei, honbun} … その行のアドレスへメールを送り「送った」と書く（本文は表に残さない）
 * ID・合言葉の値は表に書かない（メールの本文にだけ入る）。
 */

var TA_HEAD = ['日時', '名前', 'メール', 'ID', '一言', '状態', '決裁', 'メモ', '送った'];
var TA_SHEET_NAME = '合言葉の問い合わせ';
var TA_HAYASUGI_MS = 2500;   // 欄を出してからこれより早い送信は機械とみなす
var TA_CID_MAX = 3;          // 同じブラウザから 1時間に何回まで
var TA_MAIL_MAX = 2;         // 同じアドレスから 1時間に何回まで
var TA_ZENTAI_MAX = 20;      // 全体で 10分に何回まで
var TA_NICHI_MAX = 30;       // 全体で 1日に何件まで
var TA_OKURU_NICHI_MAX = 20; // 合言葉のメールは 1日に何通まで

function bu_toiawase_(d) {
  if (String(d.hp || '') !== '') return { ok: true };                    // 見えない罠の欄に字がある＝機械（黙って捨てる）
  if (Number(d.t || 0) < TA_HAYASUGI_MS) return { ok: true };            // 早すぎる＝機械
  var namae = ta_moji_(d.namae, 40);
  var mail = String(d.mail || '').trim().toLowerCase();
  var id = ta_moji_(d.id, 40);
  var hito = ta_moji_(d.hito, 300);
  if (!namae) return { ok: false, err: 'namae' };
  if (!bu_mail_ok_(mail)) return { ok: false, err: 'mail' };
  var cid = String(d.cid || '').replace(/[^a-z0-9]/gi, '').slice(0, 40);
  if (!cid) return { ok: false, err: 'renda' };

  var c = CacheService.getScriptCache();
  if (!bu_kazoeru_(c, 'tz', TA_ZENTAI_MAX, 600)) return { ok: false, err: 'konzatsu' };
  if (!bu_kazoeru_(c, 'tc' + cid, TA_CID_MAX, 3600)) return { ok: false, err: 'renda' };
  if (!bu_kazoeru_(c, 'tm' + bu_hash_(mail), TA_MAIL_MAX, 3600)) return { ok: false, err: 'renda' };
  var p = PropertiesService.getScriptProperties();
  var kyou = Utilities.formatDate(new Date(), 'Asia/Tokyo', 'yyyyMMdd');
  var nk = 'toi_' + kyou;
  var n = Number(p.getProperty(nk) || 0);
  if (n >= TA_NICHI_MAX) return { ok: false, err: 'kyou' };

  var lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) return { ok: false, err: 'konzatsu' };
  try {
    p.setProperty(nk, String(n + 1));
    var sh = ta_sheet_();
    var at = sh.getLastRow() + 1;
    var now = new Date();
    sh.getRange(at, 1, 1, TA_HEAD.length).setNumberFormat('@')   // 日時は日本の時刻の字で置く（表の時刻の決まりに左右されない）
      .setValues([[ta_jikoku_(now), namae, mail, id, hito, '受付', '', '', ''].map(bu_moji_)]);
  } finally {
    lock.releaseLock();
  }
  return { ok: true };
}

function ta_kanri_(d) {
  var sh = ta_sheet_();
  if (d.cmd === 'toi_list') {
    var n = sh.getLastRow() - 1;
    if (n < 1) return { ok: true, gyou: [] };
    var v = sh.getRange(2, 1, n, TA_HEAD.length).getValues();
    var out = [];
    v.forEach(function (x, i) {
      var j = String(x[5]);
      if (j !== '受付' && j !== '決裁待ち' && j !== '総務部へ') return;   // 総務部へ＝社長の答え待ち（主任が --ok などで答える）
      out.push({ r: i + 2, nichiji: x[0] instanceof Date ? ta_jikoku_(x[0]) : String(x[0]),
                 namae: String(x[1]), mail: String(x[2]), id: String(x[3]), hito: String(x[4]), joutai: j, kessai: String(x[6]) });
    });
    return { ok: true, gyou: out };
  }
  var r = Number(d.r || 0);
  if (r < 2 || r > sh.getLastRow()) return { ok: false, err: 'r' };
  var row = sh.getRange(r, 1, 1, TA_HEAD.length).getValues()[0];
  if (String(row[2]).toLowerCase() !== String(d.mail || '').toLowerCase()) return { ok: false, err: 'mail' };   // 行の取り違え除け
  if (d.cmd === 'toi_kaku') {
    if (d.joutai) sh.getRange(r, 6).setValue(ta_moji_(d.joutai, 20));
    if (d.kessai !== undefined) sh.getRange(r, 7).setNumberFormat('@').setValue(ta_moji_(d.kessai, 40));
    if (d.memo !== undefined) sh.getRange(r, 8).setValue(bu_moji_(ta_moji_(d.memo, 300)));
    return { ok: true };
  }
  if (d.cmd === 'toi_okuru') {
    if (String(row[5]) === '送った') return { ok: true, mou: true };
    var p = PropertiesService.getScriptProperties();
    var kyou = Utilities.formatDate(new Date(), 'Asia/Tokyo', 'yyyyMMdd');
    var k = 'toiokuru_' + kyou;
    var n = Number(p.getProperty(k) || 0);
    if (n >= TA_OKURU_NICHI_MAX) return { ok: false, err: 'kyou' };
    if (MailApp.getRemainingDailyQuota() < 3) return { ok: false, err: 'google' };
    var kenmei = String(d.kenmei || '').slice(0, 120), honbun = String(d.honbun || '').slice(0, 4000);
    if (!kenmei || !honbun) return { ok: false, err: 'bun' };
    MailApp.sendEmail({ to: String(row[2]), subject: kenmei, body: honbun, name: BU_FROM_NAME, replyTo: BU_REPLY_TO });
    p.setProperty(k, String(n + 1));
    var now = new Date();
    sh.getRange(r, 6).setValue('送った');
    sh.getRange(r, 9).setNumberFormat('@').setValue(ta_jikoku_(now));
    return { ok: true };
  }
  return { ok: false, err: 'cmd' };
}

function ta_sheet_() {
  var ss = SpreadsheetApp.openById(BU_SHEET_ID);
  var sh = ss.getSheetByName(TA_SHEET_NAME);
  if (!sh) {
    sh = ss.insertSheet(TA_SHEET_NAME);
    sh.getRange(1, 1, 1, TA_HEAD.length).setValues([TA_HEAD]).setFontWeight('bold');
    sh.setFrozenRows(1);
  }
  return sh;
}

function ta_jikoku_(d) {
  return Utilities.formatDate(d, 'Asia/Tokyo', 'yyyy-MM-dd HH:mm:ss');
}

function ta_moji_(s, max) {
  return String(s || '').replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, max);
}
