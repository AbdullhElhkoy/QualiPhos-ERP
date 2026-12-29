"""reference: moved verbatim out of dcp/models.py."""

from decimal import Decimal
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _
from .choices import PROPERTIES, PROPERTY_CODES


class Cycle(models.Model):
    """دورة الترقيم: 1C و 2C ... كل 10 آلاف طن على المصنع كله."""

    number = models.PositiveIntegerField(unique=True)
    started_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["number"]

    def __str__(self):
        return self.code

    @property
    def code(self):
        """رقم الدورة رقم بس — من غير حرف C، زي ما بيتكتب في الشيت."""
        return str(self.number)

    @classmethod
    def get_or_create_number(cls, number):
        cycle, _created = cls.objects.get_or_create(number=number)
        return cycle

    @classmethod
    def default(cls):
        return cls.objects.order_by("number").first() or cls.get_or_create_number(1)



class CNumberSettings(models.Model):
    """إعداد ترقيم رقم C: رقم واحد لكل المصنع، ثابت لكل 10 آلاف طن، ويزيد واحد لوحده.

    الرقم بيتحفظ على البجزة وقت التسجيل (Bag.c_number)، فالبجزات القديمة
    بتفضل برقمها اللي اتسجلت بيه.
    """

    start_number = models.PositiveIntegerField(
        default=1, help_text="الرقم اللي الترقيم بدأ منه — بيتظبط وقت التشغيل"
    )
    current_number = models.PositiveIntegerField(default=12, help_text="الرقم الحالي")
    tons_per_step = models.PositiveIntegerField(
        default=10000, help_text="كل كام طن يزيد الرقم واحد"
    )
    tons_counted = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal("0"),
        help_text="الطنانة المتراكمة جوه الخطوة الحالية",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("إعداد ترقيم رقم C")

    def __str__(self):
        return f"{self.current_number}C"

    @property
    def code(self):
        return f"{self.current_number}C"

    @classmethod
    def load(cls):
        obj = cls.objects.order_by("pk").first()
        if obj is None:
            obj = cls.objects.create()
        return obj

    def add_tons(self, tons):
        """يضيف طنانة الإنتاج الجديد، ويقدّم الرقم لكل خطوة 10 آلاف طن.

        لو الرقم اتغيّر يدوي على شاشة الإدخال، بنمشي عليه هو وبنكمل منه.
        """
        from decimal import Decimal as _D

        tons = _D(str(tons or 0))
        step = self.tons_per_step or 10000
        self.tons_counted = (self.tons_counted or _D("0")) + tons
        while self.tons_counted >= step:
            self.tons_counted -= step
            self.current_number += 1
        self.save(update_fields=["tons_counted", "current_number", "updated_at"])
        return self.current_number



class SpecLimit(models.Model):
    """حدود المواصفة، بتاريخ سريان. القديم مايتكتبش فوقه.

    أي تحليل بيستخدم الحدود السارية على تاريخ العينة نفسها.
    """

    property = models.CharField(max_length=8, choices=[(c, l) for c, l, _u in PROPERTIES])
    min_value = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    max_value = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    effective_from = models.DateField()
    note = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_spec_limits",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-effective_from", "-pk")
        verbose_name = "قواعد التصنيف"
        verbose_name_plural = "قواعد التصنيف"

    def __str__(self):
        return f"قواعد {self.effective_from}"

    class Meta:
        ordering = ["property", "-effective_from"]
        unique_together = (("property", "effective_from"),)

    def __str__(self):
        return f"{self.property} من {self.effective_from}"

    @classmethod
    def for_date(cls, property_code, on_date):
        if on_date is None:
            return None
        return (
            cls.objects.filter(property=property_code, effective_from__lte=on_date)
            .order_by("-effective_from")
            .first()
        )

    @classmethod
    def limits_for_date(cls, on_date):
        limits = {}
        for code in PROPERTY_CODES:
            limit = cls.for_date(code, on_date)
            if limit is not None:
                limits[code] = limit
        return limits



class SpecSheet(models.Model):
    """صورة المواصفة اللي بتتعرض في أول صفحة المواصفة.

    محفوظة في قاعدة البيانات عشان تفضل موجودة بعد أي نشر، والمدير بس بيغيّرها.
    """

    image = models.BinaryField()
    content_type = models.CharField(max_length=80, default="image/png")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_spec_sheets",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    @classmethod
    def latest(cls):
        return cls.objects.order_by("-updated_at").first()



class Reason(models.Model):
    """أسباب R-C و W-C، والأسباب الفيزيائية (IM / OVER / COLOR).

    رئيس القسم هو اللي بيحدّث القايمة.
    """

    KIND_R = "R"
    KIND_W = "W"
    KIND_PHYS = "PHYS"
    KIND_CHOICES = [
        (KIND_R, _("سبب الأحمر (R-C)")),
        (KIND_W, _("سبب الأبيض (W-C)")),
        (KIND_PHYS, _("سبب فيزيائي")),
    ]

    kind = models.CharField(max_length=4, choices=KIND_CHOICES)
    code = models.CharField(max_length=40)
    label = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["kind", "code"]
        unique_together = (("kind", "code"),)

    def __str__(self):
        return self.code



class ClassRules(models.Model):
    """قواعد تصنيف البجزة: نسخة لكل تاريخ سريان.

    البجزة بتتحاكم على النسخة السارية في تاريخ إنتاجها، والنسخة الجديدة
    مابتغيّرش أي بجزة قديمة.
    """

    effective_from = models.DateField("تاريخ السريان")
    rows = models.JSONField()  # [[الخاصية, العلامة, القيمة, النتيجة], ...] بالترتيب
    height_limit = models.DecimalField(max_digits=6, decimal_places=1)
    ca_f_is_red = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
