/* 「よくわからない方はこちら」の相談の窓（2026-11-29）。頁の上に重なる。答えるのは AI（受け口の Apps Script → Gemini）。
   使い方：window.KAI_SOUDAN = {u: 受け口, l: 言葉, m: {文}} を先に置き、[data-soudan] のボタンで開く。 */
(function () {
  var S = window.KAI_SOUDAN;
  if (!S || !S.m) return;
  var M = S.m, t0 = Date.now(), hist = [], busy = false, cid = '';
  try { cid = localStorage.getItem('kai_beta_cid') || ''; if (!cid) { cid = Math.random().toString(36).slice(2) + Date.now().toString(36); localStorage.setItem('kai_beta_cid', cid); } } catch (e) { cid = Math.random().toString(36).slice(2); }

  var css = '.sd-mado{position:fixed;inset:0;z-index:1000;display:flex;align-items:flex-end;justify-content:flex-end;background:rgba(10,20,32,.45)}'
    + '.sd-mado[hidden]{display:none}'
    + '.sd-hako{background:var(--card,#fff);color:var(--ink,#14202e);width:100%;max-width:420px;height:min(640px,100%);display:flex;flex-direction:column;border-radius:18px 18px 0 0;box-shadow:0 10px 40px rgba(0,0,0,.25);overflow:hidden}'
    + '@media (min-width:700px){.sd-mado{padding:24px}.sd-hako{border-radius:18px;height:min(640px,calc(100vh - 48px))}}'
    + '.sd-atama{display:flex;align-items:center;gap:10px;padding:12px 14px;background:#0d2843;color:#fff}'
    + '.sd-atama b{flex:1;font-size:16px;line-height:1.4}'
    + '.sd-atama button{background:none;border:1px solid rgba(255,255,255,.55);color:#fff;border-radius:99px;width:36px;height:36px;font-size:20px;line-height:1;cursor:pointer;flex:none}'
    + '.sd-naka{flex:1;overflow-y:auto;padding:14px;display:flex;flex-direction:column;gap:10px;background:var(--bg,#f5f6f8)}'
    + '.sd-f{max-width:88%;padding:10px 13px;border-radius:14px;font-size:15px;line-height:1.7;white-space:pre-wrap;overflow-wrap:anywhere}'
    + '.sd-f.a{background:var(--card,#fff);border:1px solid var(--line,#dfe3ea);align-self:flex-start;border-bottom-left-radius:4px}'
    + '.sd-f.u{background:var(--acc,#1b6f78);color:#fff;align-self:flex-end;border-bottom-right-radius:4px}'
    + '.sd-f.ng{border-color:#b3261e}'
    + '.sd-f a{color:inherit;text-decoration:underline}'
    + '.sd-chips{display:flex;flex-wrap:wrap;gap:6px}'
    + '.sd-chips button{font:inherit;font-size:14px;border:1px solid var(--acc,#1b6f78);color:var(--acc,#1b6f78);background:var(--card,#fff);border-radius:99px;padding:6px 12px;cursor:pointer;text-align:left}'
    + '.sd-shita{border-top:1px solid var(--line,#dfe3ea);padding:10px;display:flex;gap:8px;align-items:flex-end;background:var(--card,#fff)}'
    + '.sd-shita textarea{flex:1;resize:none;font:inherit;font-size:16px;line-height:1.5;padding:9px 12px;border:1px solid var(--line,#dfe3ea);border-radius:12px;background:var(--bg,#f5f6f8);color:inherit;max-height:120px;min-height:44px;box-sizing:border-box}'
    + '.sd-shita button{flex:none;font:inherit;font-weight:700;font-size:15px;border:0;border-radius:12px;padding:0 16px;height:44px;background:var(--acc,#1b6f78);color:#fff;cursor:pointer}'
    + '.sd-shita button[disabled]{opacity:.55;cursor:wait}'
    + '.sd-note{font-size:12px;color:var(--sub,#5a6573);padding:0 12px 10px;background:var(--card,#fff);margin:0}'
    + '@media (prefers-color-scheme:dark){.sd-f.u,.sd-shita button{color:#0b1520}}';
  var st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);

  var mado = document.createElement('div');
  mado.className = 'sd-mado'; mado.hidden = true;
  mado.innerHTML = '<div class="sd-hako" role="dialog" aria-modal="true" aria-labelledby="sd-h">'
    + '<div class="sd-atama"><b id="sd-h"></b><button type="button" class="sd-x"></button></div>'
    + '<div class="sd-naka" aria-live="polite"></div>'
    + '<form class="sd-shita"><textarea rows="1" maxlength="400"></textarea><button type="submit"></button></form>'
    + '<p class="sd-note"></p></div>';
  document.body.appendChild(mado);
  var $ = function (s) { return mado.querySelector(s); };
  var naka = $('.sd-naka'), ta = $('textarea'), okuru = $('.sd-shita button'), x = $('.sd-x');
  $('#sd-h').textContent = M.title; x.textContent = '×'; x.setAttribute('aria-label', M.close); x.title = M.close;
  ta.placeholder = M.ph; ta.setAttribute('aria-label', M.ph); okuru.textContent = M.send; $('.sd-note').textContent = M.note;

  function fukidashi(t, k) {
    var d = document.createElement('div');
    d.className = 'sd-f ' + k;
    // 住所だけリンクにする（他は字のまま）
    String(t).split(/(https?:\/\/[^\s)）」』、。]+|[A-Za-z0-9._%+-]+@kai-lab\.jp)/).forEach(function (p, i) {
      if (i % 2) {
        var a = document.createElement('a');
        a.href = p.indexOf('@') > 0 && p.indexOf('http') !== 0 ? 'mailto:' + p : p;
        a.textContent = p; a.target = '_blank'; a.rel = 'noopener';
        d.appendChild(a);
      } else if (p) d.appendChild(document.createTextNode(p));
    });
    naka.appendChild(d); naka.scrollTop = naka.scrollHeight;
    return d;
  }
  var chips = null;
  function hajime() {
    if (naka.childNodes.length) return;
    fukidashi(M.hello, 'a');
    chips = document.createElement('div'); chips.className = 'sd-chips';
    (M.chips || []).forEach(function (c) {
      var b = document.createElement('button'); b.type = 'button'; b.textContent = c;
      b.onclick = function () { kiku(c); };
      chips.appendChild(b);
    });
    naka.appendChild(chips);
  }
  function hiraku() { mado.hidden = false; hajime(); document.documentElement.style.overflow = 'hidden'; setTimeout(function () { ta.focus(); }, 50); }
  function tojiru() { mado.hidden = true; document.documentElement.style.overflow = ''; }
  x.onclick = tojiru;
  mado.addEventListener('click', function (e) { if (e.target === mado) tojiru(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !mado.hidden) tojiru(); });
  Array.prototype.forEach.call(document.querySelectorAll('[data-soudan]'), function (b) { b.addEventListener('click', function (e) { e.preventDefault(); hiraku(); }); });

  function kiku(q) {
    q = String(q || '').trim().slice(0, 400);
    if (!q || busy) return;
    if (chips) { chips.remove(); chips = null; }
    fukidashi(q, 'u');
    busy = true; okuru.disabled = true;
    var matsu = fukidashi(M.wait, 'a');
    fetch(S.u, { method: 'POST', body: JSON.stringify({ a: 'soudan', l: S.l, q: q, hist: hist.slice(-6), cid: cid, hp: '', t: Date.now() - t0 }) })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        matsu.remove();
        if (j && j.ok && j.a) {
          fukidashi(j.a, 'a');
          hist.push({ r: 'u', t: q }, { r: 'a', t: j.a });
        } else {
          var k = j && j.err;
          fukidashi(k === 'renda' || k === 'konzatsu' ? M.many : k === 'kyou' ? M.kyou : (k === 'junbi' || k === 'shiranai') ? M.junbi : M.err, 'a ng');
        }
      })
      .catch(function () { matsu.remove(); fukidashi(M.err, 'a ng'); })
      .then(function () { busy = false; okuru.disabled = false; });
  }
  $('.sd-shita').addEventListener('submit', function (e) { e.preventDefault(); var q = ta.value; ta.value = ''; ta.style.height = ''; kiku(q); });
  ta.addEventListener('keydown', function (e) {
    // パソコンは Enter で送る（Shift+Enter で改行）。字を変換している間は送らない
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229 && window.matchMedia('(pointer:fine)').matches) { e.preventDefault(); $('.sd-shita').requestSubmit(); }
  });
  ta.addEventListener('input', function () { ta.style.height = ''; ta.style.height = Math.min(ta.scrollHeight, 120) + 'px'; });
  if (location.hash === '#soudan') hiraku();
})();
