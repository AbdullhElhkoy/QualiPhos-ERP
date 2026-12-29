/* ملخص قبل الحفظ: بيعدّ الأطنان المكتوبة والاختيارات المعلّمة والعربية،
   ويسأل المستخدم قبل ما الفورم يتبعت. بيشتغل بس على الفورم اللي عليه data-confirm. */
document.addEventListener('submit', function (e) {
  var f = e.target, title = f.dataset && f.dataset.confirm;
  if (!title) return;

  var tons = [];
  f.querySelectorAll('input[name]').forEach(function (i) {
    var v = (i.value || '').trim();
    if (!v) return;
    if (/^row(\d+_bag|_ton)$/.test(i.name)) tons.push(v);
    else if (i.name === 'numbers') tons = tons.concat(v.split(/[\s,،]+/).filter(Boolean));
  });

  var lines = [title];
  if (tons.length) lines.push('عدد الأطنان المكتوبة: ' + tons.length, 'الأرقام: ' + tons.join('، '));
  var picked = f.querySelectorAll('input[type=checkbox]:checked').length;
  if (picked) lines.push('عدد الاختيارات المعلّمة: ' + picked);
  var car = f.querySelector('[name=car_number]');
  if (car && car.value.trim()) lines.push('العربية: ' + car.value.trim());
  lines.push('تأكيد؟');
  if (!window.confirm(lines.join('\n'))) e.preventDefault();
});
