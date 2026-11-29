/**
 * KAIアカウントの確かめの番号のメール（2026-11-30 社長の決め「とりあえずさ、その会員アカウントで、登録させて、
 * お金を受け取るときに Google アカウントで登録してもらう感じにするかね。」）
 *
 * 管理の口（鍵 BU_KANRI_KEY が要る・KAIアカウントの受け口 kai_account/server.py だけが呼ぶ）
 *   {cmd:"kai_bangou", mail, bangou, kotoba} … そのメールへ6桁の番号を送る（送り主 KAI Lab・本文は6言葉）
 * 番号は表にもログにも残さない（メールの本文にだけ入る）。番号を作るのも確かめるのも受け口の側。
 */

var KA_NICHI_MAX = 300;       // 1日に何通まで（同じアカウントの他の仕事の分を残す）
var KA_MAIL_NICHI_MAX = 10;   // 同じアドレスへ 1日に何通まで（受け口の決まりとは別の二重の止め）

var KA_BUN = {
  ja: { kenmei: 'KAI の確かめの番号', hon: 'KAI に入るための番号です。\n\n　{b}\n\nこの番号を画面に入れてください。10分で使えなくなります。\n心当たりが無い時は、このメールは捨ててください。' },
  en: { kenmei: 'Your KAI verification code', hon: 'Here is your code to sign in to KAI.\n\n    {b}\n\nEnter this code on the screen. It expires in 10 minutes.\nIf you did not ask for this, please ignore this email.' },
  zh: { kenmei: 'KAI 验证码', hon: '这是您登录 KAI 的验证码。\n\n　{b}\n\n请在页面中输入此验证码。10 分钟后失效。\n如果这不是您本人的操作，请忽略此邮件。' },
  ko: { kenmei: 'KAI 인증 번호', hon: 'KAI에 들어가기 위한 번호입니다.\n\n　{b}\n\n화면에 이 번호를 입력해 주세요. 10분이 지나면 쓸 수 없습니다.\n본인이 요청하지 않았다면 이 메일은 무시해 주세요.' },
  es: { kenmei: 'Tu código de verificación de KAI', hon: 'Este es tu código para entrar en KAI.\n\n    {b}\n\nEscríbelo en la pantalla. Caduca en 10 minutos.\nSi no lo has pedido tú, ignora este correo.' },
  vi: { kenmei: 'Mã xác nhận KAI của bạn', hon: 'Đây là mã để đăng nhập KAI.\n\n    {b}\n\nHãy nhập mã này trên màn hình. Mã hết hạn sau 10 phút.\nNếu bạn không yêu cầu, vui lòng bỏ qua email này.' }
};

function ka_bangou_(d) {
  var mail = String(d.mail || '').trim().toLowerCase();
  var b = String(d.bangou || '');
  if (!bu_mail_ok_(mail)) return { ok: false, err: 'mail' };
  if (!/^[0-9]{6}$/.test(b)) return { ok: false, err: 'bangou' };
  var t = KA_BUN[String(d.kotoba || '')] || KA_BUN.ja;
  var p = PropertiesService.getScriptProperties();
  var kyou = Utilities.formatDate(new Date(), 'Asia/Tokyo', 'yyyyMMdd');
  var nk = 'kaib_' + kyou;
  var n = Number(p.getProperty(nk) || 0);
  if (n >= KA_NICHI_MAX) return { ok: false, err: 'kyou' };
  var c = CacheService.getScriptCache();
  if (!bu_kazoeru_(c, 'kam' + bu_hash_(mail), KA_MAIL_NICHI_MAX, 21600)) return { ok: false, err: 'renda' };
  if (MailApp.getRemainingDailyQuota() < 5) return { ok: false, err: 'google' };
  MailApp.sendEmail({ to: mail, subject: t.kenmei, body: t.hon.replace('{b}', b) + '\n\nKAI Lab\n', name: BU_FROM_NAME, replyTo: BU_REPLY_TO });
  p.setProperty(nk, String(n + 1));
  return { ok: true };
}
