"""church: moved verbatim out of dcp/models.py."""

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from .production import DcpReport


class ChurchBagProduction(models.Model):
    """إنتاج بجزات الكنسه: بالكمية مش بأرقام الطن والـ C.

    منفصل تمامًا عن بجزات المصنع — مالوش علاقة بـ Bag ولا بدورة الأرقام،
    وبيتسجل بالكمية على وردية وتاريخ.
    """

    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="church_bag_productions", verbose_name=_("الوردية"),
    )
    shift_no = models.PositiveSmallIntegerField(_("رقم الوردية"), default=1)
    shift_group = models.CharField(_("مجموعة الوردية"), max_length=10, blank=True)
    quantity = models.PositiveIntegerField(_("الكمية"))
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_church_bag_productions",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("إنتاج بجزات الكنسه")
        verbose_name_plural = _("إنتاج بجزات الكنسه")

    def __str__(self):
        return f"{self.quantity} — {self.date:%d/%m/%Y}"

    @property
    def shift_label(self):
        """«C-3» من رقم الوردية ومجموعتها."""
        return f"{self.shift_group or '—'}-{self.shift_no}"



CHURCH_ACID_SOURCES = [
    ("store_waste", _("هادر المخزن")),
    ("broom", _("رصيد الكنسة")),
    ("industrial", _("رصيد الصناعى")),
    # بجزات اتعملت ولسه ما اتسلّمتش ولا اتعبّت شكاير. الصرف منها بيتسجل برقم C
    # وأرقام البجزات، عشان «1» لوحدها مش بتفرّق بين 12C و13C.
    ("floor", _("أرضية الإنتاج")),
]



CHURCH_ACID_LEGACY_SOURCES = {
    "floor": _("بجزات أرضية الإنتاج"),
}



class ChurchIndustrialConversion(models.Model):
    """تدوير بجزات الكنسه لصناعى: الكنسه الداخلة والصناعى الناتج.

    زي إنتاج بجزات الكنسه: بالكمية على وردية وتاريخ، منفصل تمامًا عن بجزات
    المصنع ودورة الأرقام. الحقلين مع بعض عشان لو النسبة مش 1:1 تتحفظ زي ما هي.
    """

    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="church_conversions", verbose_name=_("الوردية"),
    )
    shift_no = models.PositiveSmallIntegerField(_("رقم الوردية"), default=1)
    shift_group = models.CharField(_("مجموعة الوردية"), max_length=10, blank=True)
    broom_quantity = models.PositiveIntegerField(_("بجزات الكنسه الداخلة"))
    industrial_quantity = models.PositiveIntegerField(_("بجزات الصناعى الناتجة"))
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_church_conversions",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("تدوير بجزات الكنسه فى صناعى")
        verbose_name_plural = _("تدوير بجزات الكنسه فى صناعى")

    def __str__(self):
        return f"{self.broom_quantity} → {self.industrial_quantity} — {self.date:%d/%m/%Y}"

    @property
    def shift_label(self):
        return f"{self.shift_group or '—'}-{self.shift_no}"



class ChurchIndustrialIssue(models.Model):
    """تسليم البجزات الصناعى للمخزن: كمية بجزات صناعى بتتسلّم للمخزن على وردية."""

    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="church_issues", verbose_name=_("الوردية"),
    )
    shift_no = models.PositiveSmallIntegerField(_("رقم الوردية"), default=1)
    shift_group = models.CharField(_("مجموعة الوردية"), max_length=10, blank=True)
    quantity = models.PositiveIntegerField(_("الكمية"))
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_church_issues",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("تسليم البجزات الصناعى للمخزن")
        verbose_name_plural = _("تسليم البجزات الصناعى للمخزن")

    def __str__(self):
        return f"{self.quantity} — {self.date:%d/%m/%Y}"

    @property
    def shift_label(self):
        return f"{self.shift_group or '—'}-{self.shift_no}"



class ChurchAcidIssue(models.Model):
    """صرف البجزات لمصنع حمض الفسفوريك: كمية مع المصدر اللي بتتخصم منه.

    المصدر بيتحدد في كل تسجيل: هادر المخزن، رصيد الكنسة، رصيد الصناعى، أو
    بجزات أرضية الإنتاج — عشان ما نحددش بالنيابة عن المستخدم أي رصيد بيتخصم.
    """

    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="church_acid_issues", verbose_name=_("الوردية"),
    )
    shift_no = models.PositiveSmallIntegerField(_("رقم الوردية"), default=1)
    shift_group = models.CharField(_("مجموعة الوردية"), max_length=10, blank=True)
    source = models.CharField(
        _("المصدر"), max_length=14, choices=CHURCH_ACID_SOURCES, default="industrial",
    )
    quantity = models.PositiveIntegerField(_("الكمية"))
    # بيتسجلوا لما المصدر يكون أرضية الإنتاج: رقم الـC وأرقام البجزات المصروفة
    # (بأرقامها، مفصولة بفاصلة)، عشان البجزة تتعرّف برقمها مع رقم الـC.
    c_number = models.CharField(_("رقم C"), max_length=8, blank=True)
    bag_numbers = models.CharField(_("أرقام البجزات"), max_length=400, blank=True)
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_church_acid_issues",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("صرف البجزات لمصنع حمض الفسفوريك")
        verbose_name_plural = _("صرف البجزات لمصنع حمض الفسفوريك")

    def __str__(self):
        return f"{self.quantity} — {self.source_label} — {self.date:%d/%m/%Y}"

    @property
    def source_label(self):
        """اسم المصدر — وبيشتغل للصفوف القديمة اللي مصدرها اتشال من القايمة."""
        labels = dict(CHURCH_ACID_SOURCES)
        labels.update(CHURCH_ACID_LEGACY_SOURCES)
        return labels.get(self.source, self.source)

    @property
    def shift_label(self):
        return f"{self.shift_group or '—'}-{self.shift_no}"

