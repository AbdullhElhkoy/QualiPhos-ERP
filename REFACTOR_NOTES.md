# ملاحظات إعادة الهيكلة — QualiPhos ERP

الفرع: `refactor/architecture` · نقطة البداية: `bf0cab4` (زي ما المستخدم وافق: الشغل مثبّت على الكوميت ده، والتلات كوميتات اللي بعده في `dcp/static/dcp/dcp.css` برّه النطاق، والريبيس على `main` قبل أي دمج).

القاعدة الماشية: **نقل كود بالحرف**. أي بج يتلاقى بيتسجل هنا وبيتصلحش.

---

## 1. بجات موجودة في الكود الأصلي (اتسجلت، ما اتصلحتش)

### 1.1 ملف الترجمة الإنجليزي تالف — كل صفحة بالإنجليزي بترجع 500

- الملف: `locale/en/LC_MESSAGES/django.mo` (95,930 بايت، 993 مدخل).
- الأثر: أول ما اللغة تتحوّل لإنجليزي، `config/middleware.py` بينادي `translation.activate("en")`، وDjango بيقرا الـ`.mo`، وبيرمي:

  ```
  UnicodeDecodeError: 'ascii' codec can't decode byte 0xd9 in position 2: ordinal not in range(128)
  ```

  يعني أي صفحة (حتى `/login/`) بترجع 500 لما الكوكي `django_language=en`.
- السبب من القراءة: جدول المداخل في الـ`.mo` مش متظبط — المدخل الأول (الترويسة `msgid ""`) طوله بيغطي نصوص كتير متلزقة بـ`\x00`، فـgettext مش بيلاقي ترويسة `Content-Type` ويفترض ASCII، وأول نص عربي يكسّر القراءة. الملف نفسه باين إنه اتولّد بأداة مش `msgfmt`.
- اللي اتعمل: **متصلحش** (مجلد `locale/` ممنوع). اتسجل في الاختبارات: صفوف المصفوفة بالإنجليزي كلها متسجلة بـ500 زي ما هي، وقايمة `tests/golden/get/known_server_errors.json` فيها الـ617 حالة.
- الإصلاح المقترح (مش اتعمل): إعادة توليد الملف من `django.po` بـ`django-admin compilemessages` أو `msgfmt`، ومقارنة عدد المداخل.

### 1.2 `/records/loading/export.pdf` بترجع 500

- الرابط: `GET /records/loading/export.pdf` (والـ`.xlsx` شغال).
- الأثر: `ValueError: <Table ...> must have at least a row and column` من `dcp/pdf.py:129`، لأن `_records_rows` مش بتعرف القسم `loading` وبترجع `([], [], "القسم ده لسه بيتحدد.")`، و`_records_export` بتبني جدول فاضي.
- اللي اتعمل: **متصلحش**. متسجل في المصفوفة كـ500 (13 حالة: كل الأدوار اللي معاها دخول).
- ملاحظة: الصفحة اللي بتعرض القسم (`/records/loading/`) شغالة عادي؛ البج في تصدير الـPDF بس.

---

## 2. ملاحظات إعداد (مش بجات)

- `python manage.py migrate` على قاعدة فاضية بيعمل صفوف أساسية: `dcp.Cycle` رقم 12، وأسباب فيزيائية `IM/OVER/COLOR`، وصف `CNumberSettings`. الاختبارات بتقرا الصفوف دي وبتكمّل عليها مش بتعمل زيها.
- `runserver` بيطبع تحذير `No directory at: .../staticfiles/` لأن `STATIC_ROOT` مش موجود محليًا. طبيعي قبل `collectstatic`.
- إعدادات الاختبار في `tests/settings_test.py` (و`tests/settings_visual.py` للاسكرين شوتس) بتستورد `config/settings.py` زي ما هو وبتخفّض بس: إعادة التوجيه لـHTTPS، وكوكيز `Secure`، وهاش كلمة السر (MD5) للسرعة. `config/` ما اتلمسش.

## 3. قرارات في شبكة الأمان (لازم تفضل زي ما هي)

- الساعة متجمّدة على `2026-12-25 10:00` بتوقيت القاهرة = وردية **A-1** في دورة الورديات (البداية 2026-12-21 08:00). أي تغيير في الوقت ده بيغيّر كل الجولدنس.
- الـUUID بيتوحّد في تفريغ قاعدة البيانات (`<uuid>`) بدل ما نعمل باتش لـ`uuid4`، عشان الاختبارات ما تبقاش مربوطة بمكان الاستيراد لما `views.py` يتقسّم.
- توكن الـCSRF بيتشال من الـHTML قبل المقارنة، وبس.
- `tests/golden/get/known_server_errors.json` فيه الـ500 المعروفة (617 صف). أي 500 جديد بيكسر الاختبار.

## 4. مقترحات (متعملتش — مستنية موافقة)

- تصحيح 1.1 و1.2.
- تقصير الدوال الطويلة، وإدخال `services/`/`selectors/`، وتقسيم CSS والـtemplates — كلها برّه نطاق المرحلة دي زي ما الملف قال.
- `DEPLOY.md` فيه اسم ريبو وفرع قديم (اتسجل هنا زي ما القسم 5 طلب).

## 5. تغطية الاختبارات (خط الأساس، قبل أي نقل كود)

- إجمالي التغطية: **70%** (`coverage run --source=dcp,accounts manage.py test tests`).
- `dcp/views.py`: **74%** (3876 سطر، 1002 مش مغطّى).
- 218 دالة في `dcp/views.py`: **101 دالة 100%**، و**31 دالة تحت 50%**، ومفيش دالة واحدة صفر.
- أقل الدوال تغطية: `build_analysis` 1.3%، `report_detail` 2.0%، `build_phase2` 2.2%، `_update_group` 2.6%، `_demo_rows` 4.0%، `_delivery_edit_save` 4.5%، `test_data` 5.9%، `_rows_from_db` 7.1%، `_sales_move_prepared_ids` 7.7%، `_sales_move_prepared` 8.3%، `report_new` 8.3%، `analysis_xlsx` 10.0%.
- ملاحظة: `report_new` و`report_detail` مش مربوطين بأي رابط في `dcp/urls.py` (كود قديم باقي)، و`analysis`/`analysis_xlsx`/`analysis_print` برضه مش عليهم روابط — عشان كده تغطيتهم منخفضة.
