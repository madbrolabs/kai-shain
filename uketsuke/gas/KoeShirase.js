/**
 * 声と音楽の応募が届いた時の知らせ（2026-11-30 広報課「届いた時のメールの知らせを付けてください」）。
 * 応募の受け口（別の Apps Script・uketsuke/koe_gas）はメールを送る許可を持たない（足すと社長の許可の押し直しが要る）ので、
 * メールを送る許可を持つこのベータ受付に「知らせて」と頼む。合言葉 BU_KOE_SHIRASE_KEY は KoeHimitsu.js（公開の倉庫に入れない）。
 *   POST {a:"koe_shirase", key, shurui, namae, ban, dare, hyou, henshin}
 * 宛先はこの Apps Script を動かしているアカウント自身（partners は転送で同じ Gmail に戻るため、自分の送ったメールとして受信箱に入らない・2026-11-30 主任）。
 * アドレスは Session（取れなければ表の持ち主）から取り、公開の倉庫には書かない。取れない時は KoeHimitsu.js の BU_KOE_SHIRASE_TO、それも無ければ窓口。返信先は送った人のメール（henshin・無ければ窓口 BU_REPLY_TO）。同じ人（dare＝メールかブラウザの印）が 30分の内に続けて送った分は、最初の1通にまとめる（2通目からは送らない・表には全部載る）。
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
  var ate = ks_ate_();
  MailApp.sendEmail({ to: ate.to, subject: '【応募】' + shurui + '：' + namae, body: hon, name: BU_FROM_NAME, replyTo: ks_henshin_(d) });
  p.setProperty(nk, String(n + 1));
  p.getKeys().forEach(function (k) { if (k.indexOf('koeshirase_') === 0 && k < nk) p.deleteProperty(k); });
  dare.split(',').filter(String).forEach(function (x) { c.put('ks' + x, '1', KS_MATOME_BYOU); });
  return { ok: true, ate: ate.doko };
}

/** 知らせの宛先。戻り＝{to, doko:'jibun'|'jibun_hyou'|'kimeta'|'madoguchi'}（doko だけを返事に出し、アドレスは出さない） */
function ks_ate_() {
  var m = '';
  try { m = Session.getEffectiveUser().getEmail(); } catch (err) { m = ''; }
  if (m && m.indexOf('@') > 0) return { to: m, doko: 'jibun' };
  // 表の持ち主＝この受け口を動かしているアカウント（Session は userinfo.email の許可が無いと空になるため・許可を増やさずに取る）
  try { var o = SpreadsheetApp.openById(BU_SHEET_ID).getOwner(); m = o ? o.getEmail() : ''; } catch (err) { m = ''; }
  if (m && m.indexOf('@') > 0) return { to: m, doko: 'jibun_hyou' };
  if (typeof BU_KOE_SHIRASE_TO === 'string' && BU_KOE_SHIRASE_TO.indexOf('@') > 0) return { to: BU_KOE_SHIRASE_TO, doko: 'kimeta' };
  return { to: BU_REPLY_TO, doko: 'madoguchi' };
}

/** 不具合の報告が届いた知らせ（2026-11-30 主任「届いた時のメールの知らせは応募と同じ形（受信箱に入る宛先）で」）。
 *  POST {a:"fuguai_shirase", key（応募と同じ合言葉）, soft, nani（頭の200字まで）, ban, dare, hyou}。宛先・1日の数は応募と同じ・まとめは別に数える。 */
function bu_fuguai_shirase_(d) {
  if (typeof BU_KOE_SHIRASE_KEY !== 'string' || BU_KOE_SHIRASE_KEY.length < 20 || String(d.key || '') !== BU_KOE_SHIRASE_KEY) return { ok: false, err: 'kagi' };
  var dare = String(d.dare || '').replace(/[^a-z0-9_,-]/gi, '').slice(0, 100);
  var c = CacheService.getScriptCache();
  if (dare && dare.split(',').some(function (x) { return x && c.get('kf' + x); })) return { ok: true, matometa: true };
  var p = PropertiesService.getScriptProperties();
  var nk = 'koeshirase_' + Utilities.formatDate(new Date(), 'Asia/Tokyo', 'yyyyMMdd');
  var n = Number(p.getProperty(nk) || 0);
  if (n >= KS_NICHI_MAX) return { ok: true, kyou_owari: true };
  if (MailApp.getRemainingDailyQuota() < 10) return { ok: false, err: 'google' };
  var soft = ta_moji_(d.soft, 30), ban = ta_moji_(d.ban, 20), nani = String(d.nani || '').replace(/[\u0000-\u0009\u000b-\u001f]/g, ' ').slice(0, 200);
  var hyou = String(d.hyou || '');
  if (!/^https:\/\/docs\.google\.com\/spreadsheets\/d\/[a-zA-Z0-9_-]+/.test(hyou)) hyou = '';
  var hon = [
    'kailab.co.jp/fuguai（不具合の報告）に、新しい報告が届きました。',
    '',
    'ソフト：' + soft,
    '受付番号：' + ban,
    '中身の頭：' + nani,
    '',
    '全部（機種・写真・録画・連絡先）は、一覧の表で見られます：',
    hyou || '（会社のドライブのフォルダ「KAI 不具合の報告」の表「不具合の一覧」）',
    '',
    'そのソフトの主任の部屋へは、このPCの見張りが回します。',
    '※ 同じ方が 30分の内に続けて送った分は、このメールにまとめています（表には全部載っています）。'
  ].join('\n');
  var ate = ks_ate_();
  MailApp.sendEmail({ to: ate.to, subject: '【不具合】' + soft + '：' + ban, body: hon, name: BU_FROM_NAME, replyTo: ks_henshin_(d) });
  p.setProperty(nk, String(n + 1));
  dare.split(',').filter(String).forEach(function (x) { c.put('kf' + x, '1', KS_MATOME_BYOU); });
  return { ok: true, ate: ate.doko };
}

/** 返信先：送った人のメール（あれば・2026-11-30 主任「社長が「返信」を押すだけで、応募した人に返事が書けるように」）。無い・形が変な時は窓口。 */
function ks_henshin_(d) {
  var m = String(d.henshin || '').trim().toLowerCase();
  return (m.length <= 254 && /^[a-z0-9][a-z0-9._%+'-]*@[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*\.[a-z]{2,}$/.test(m)) ? m : BU_REPLY_TO;
}
