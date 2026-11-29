/**
 * 声と音楽の応募が届いた時の知らせ（2026-11-30 広報課「届いた時のメールの知らせを付けてください」）。
 * 応募の受け口（別の Apps Script・uketsuke/koe_gas）はメールを送る許可を持たない（足すと社長の許可の押し直しが要る）ので、
 * メールを送る許可を持つこのベータ受付に「知らせて」と頼む。合言葉 BU_KOE_SHIRASE_KEY は KoeHimitsu.js（公開の倉庫に入れない）。
 *   POST {a:"koe_shirase", key, shurui, namae, ban, dare, hyou}
 * 宛先は会社の窓口（BU_REPLY_TO）。同じ人（dare＝メールかブラウザの印）が 30分の内に続けて送った分は、最初の1通にまとめる（2通目からは送らない・表には全部載る）。
 * 1日に送るのは KS_NICHI_MAX 通まで（ほかの仕事のメールの分を残す）。
 */

var KS_MATOME_BYOU = 1800;
var KS_NICHI_MAX = 40;

function bu_koe_shirase_(d) {
  if (typeof BU_KOE_SHIRASE_KEY !== 'string' || BU_KOE_SHIRASE_KEY.length < 20 || String(d.key || '') !== BU_KOE_SHIRASE_KEY) return { ok: false, err: 'kagi' };
  var dare = String(d.dare || '').replace(/[^a-z0-9_,-]/gi, '').slice(0, 100);
  var c = CacheService.getScriptCache();
  var mae = dare ? dare.split(',').filter(function (x) { return x && c.get('ks' + x); }) : [];
  if (mae.length) return { ok: true, matometa: true };
  var p = PropertiesService.getScriptProperties();
  var kyou = Utilities.formatDate(new Date(), 'Asia/Tokyo', 'yyyyMMdd');
  var nk = 'koeshirase_' + kyou;
  var n = Number(p.getProperty(nk) || 0);
  if (n >= KS_NICHI_MAX) return { ok: true, kyou_owari: true };
  if (MailApp.getRemainingDailyQuota() < 10) return { ok: false, err: 'google' };
  var shurui = ta_moji_(d.shurui, 30), namae = ta_moji_(d.namae, 60), ban = ta_moji_(d.ban, 20);
  var hyou = String(d.hyou || '');
  if (!/^https:\/\/docs\.google\.com\/spreadsheets\/d\/[a-zA-Z0-9_-]+/.test(hyou)) hyou = '';
  var hon = [
    'kailab.co.jp/koe（CM づくりの応募）に、新しい応募が届きました。',
    '',
    '種類：' + shurui,
    '名前：' + namae,
    '受付番号：' + ban,
    '',
    '中身（メール・ひと言・リンク・音のファイル）は、一覧の表で見られます：',
    hyou || '（会社のドライブのフォルダ「KAI 声と音楽の応募」の表「応募の一覧」）',
    '',
    '※ 同じ方が 30分の内に続けて送った分は、このメールにまとめています（表には全部載っています）。'
  ].join('\n');
  MailApp.sendEmail({ to: BU_REPLY_TO, subject: '【応募】' + shurui + '：' + namae, body: hon, name: BU_FROM_NAME });
  p.setProperty(nk, String(n + 1));
  p.getKeys().forEach(function (k) { if (k.indexOf('koeshirase_') === 0 && k < nk) p.deleteProperty(k); });
  dare.split(',').filter(String).forEach(function (x) { c.put('ks' + x, '1', KS_MATOME_BYOU); });
  return { ok: true };
}
