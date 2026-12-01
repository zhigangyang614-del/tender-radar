(function () {
  'use strict';
  var input = document.getElementById('globalKeyword');
  if (input) {
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') {
        var form = input.closest('form');
        if (form) { form.submit(); }
      }
    });
  }
  document.querySelectorAll('a[target="_blank"]').forEach(function (a) {
    if (!a.href.startsWith('http')) { a.rel = 'nofollow'; }
  });
})();
