// Adds the "Review new videos" button to a channel site's front page.
(function () {
  var base = document.currentScript.src.replace(/badge\.js.*$/, '');
  fetch(base + 'status.json', { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (s) {
    var n = s.counts.waiting_review + s.counts.problem;
    var a = document.createElement('a');
    a.href = base + 'index.html';
    a.textContent = n ? 'Review ' + n + ' new video' + (n === 1 ? '' : 's') : 'Review page';
    a.style.cssText = 'position:fixed;right:16px;bottom:calc(16px + env(safe-area-inset-bottom,0px));z-index:999;' +
      'background:#fff;color:#14122b;font:700 15px/1.2 system-ui,sans-serif;padding:13px 18px;border-radius:12px;' +
      'text-decoration:none;box-shadow:0 4px 18px rgba(0,0,0,.35)';
    document.body.appendChild(a);
  }).catch(function () {});
})();
