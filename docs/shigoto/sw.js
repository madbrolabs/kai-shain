// 入れられるアプリにするための最小の係。画面は毎回ネットから取る（古い画面を残さない）。
self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (e) { e.waitUntil(self.clients.claim()); });
self.addEventListener('fetch', function () {});
