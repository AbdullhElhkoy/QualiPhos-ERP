/* المسودة: بيحفظ اللي المستخدم كتبه في الشاشة، ويرجّعه لو رجع ليها.
   التخزين محلي على الجهاز (localStorage) — مفيش أي حاجة بتتبعت للسيرفر. */
(function () {
  var PENDING = 'qp-pending';

  // لو الحفظ نجح (رسالة نجاح ظاهرة)، امسح المسودة اللي كانت معلّقة.
  if (document.querySelector('.dcp-flash__item--success') && sessionStorage.getItem(PENDING)) {
    localStorage.removeItem(sessionStorage.getItem(PENDING));
    sessionStorage.removeItem(PENDING);
  }

  document.querySelectorAll('form[data-draft]').forEach(function (f) {
    var key = 'qp-draft:' + f.dataset.user + ':' + location.pathname + ':' + f.dataset.draft;

    function fields() {
      return Array.from(f.querySelectorAll('input[name],select[name],textarea[name]'))
        .filter(function (i) { return !/^(hidden|password|file|submit)$/.test(i.type) && !i.disabled; });
    }

    var saved = localStorage.getItem(key);
    if (saved) {
      var data = null;
      try { data = JSON.parse(saved); } catch (err) { data = null; }
      if (data && confirm('فيه مسودة محفوظة للشاشة دي. ترجّعها؟')) {
        var seen = {};
        fields().forEach(function (i) {
          var n = seen[i.name] = (seen[i.name] || 0) + 1;
          var v = data[i.name + '#' + n];
          if (v === undefined) return;
          if (i.type === 'checkbox' || i.type === 'radio') i.checked = v; else i.value = v;
          i.dispatchEvent(new Event('input', { bubbles: true }));
        });
      }
    }

    f.addEventListener('input', function () {
      var data = {}, seen = {};
      fields().forEach(function (i) {
        var n = seen[i.name] = (seen[i.name] || 0) + 1;
        data[i.name + '#' + n] = (i.type === 'checkbox' || i.type === 'radio') ? i.checked : i.value;
      });
      try { localStorage.setItem(key, JSON.stringify(data)); } catch (err) {}
    });

    f.addEventListener('submit', function (e) {
      if (!e.defaultPrevented) sessionStorage.setItem(PENDING, key);
    });
  });
})();
