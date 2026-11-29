// 「はじめての方へ」のパソコン用の手順に出す QR（スマホ用の手順を開く）を作る。
// 使い方: node atsume/hajimete_qr.js   （QR の部品は docs/babel/qrcode.js を読むだけ・書き換えない）
const fs = require('fs'), path = require('path');
const root = path.resolve(__dirname, '..');
const src = fs.readFileSync(path.join(root, 'docs/babel/qrcode.js'), 'utf8');
const m = { exports: {} };
new Function('module', 'exports', src + ';module.exports=qrcode;')(m, m.exports);
const out = path.join(root, 'docs/img/beta/hajimete');
fs.mkdirSync(out, { recursive: true });
for (const [l, u] of [['ja', 'https://kailab.co.jp/beta/hajimete/?k=android'], ...['en', 'zh', 'ko', 'es', 'vi'].map(x => [x, `https://kailab.co.jp/${x}/beta/hajimete/?k=android`])]) {
  const q = m.exports(0, 'M'); q.addData(u); q.make();
  fs.writeFileSync(path.join(out, `qr_${l}.svg`), q.createSvgTag({ cellSize: 4, margin: 2, scalable: true }));
  console.log('書いた', `qr_${l}.svg`, u);
}
