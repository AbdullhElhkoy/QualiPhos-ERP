"""نماذج مصنع حمض الفسفوريك (PA).

كل سطر = عينة واحدة: عربية، أو مكعب، أو جركن — بتركيز 61.5% أو 43%.
التحليل أربع قيم: Ca% و SO4% و P2O5% و Density.
العربية ليها عينات بمواضع (بداية/وسط/نهاية) وكل موضع ممكن يكون فيه لحد
عينتين استثنائيتين — عشان كده التحليل بتاع العربية في جدول لوحده.
"""

from django.conf import settings
from django.db import models


class PaSample(models.Model):
    KIND_CAR = "car"
    KIND_CUBE = "cube"
    KIND_JERRY = "jerry"
    KIND_CHOICES = [
        (KIND_CAR, "عربية"),
        (KIND_CUBE, "مكعبات"),
        (KIND_JERRY, "جراكن"),
    ]

    GRADE_615 = "61.5"
    GRADE_43 = "43"
    GRADE_CHOICES = [
        (GRADE_615, "61.5%"),
        (GRADE_43, "43%"),
    ]

    DECISION_OK = "ok"
    DECISION_NO = "no"
    DECISION_CHOICES = [
        (DECISION_OK, "مطابق"),
        (DECISION_NO, "غير مطابق"),
    ]

    kind = models.CharField("النوع", max_length=8, choices=KIND_CHOICES)
    grade = models.CharField("التركيز", max_length=8, choices=GRADE_CHOICES)
    number = models.CharField("الرقم", max_length=40)
    qty = models.PositiveIntegerField("العدد", null=True, blank=True)
    unit_weight = models.DecimalField("وزن الجركن", max_digits=12, decimal_places=3, null=True, blank=True)
    ca = models.DecimalField("Ca%", max_digits=12, decimal_places=4, null=True, blank=True)
    so4 = models.DecimalField("SO4%", max_digits=12, decimal_places=4, null=True, blank=True)
    p2o5 = models.DecimalField("P2O5%", max_digits=12, decimal_places=4, null=True, blank=True)
    density = models.DecimalField("Density", max_digits=12, decimal_places=4, null=True, blank=True)
    not_analyzed = models.BooleanField("غير مطابق ولم يتم التحليل", default=False)
    decision = models.CharField("المطابقة", max_length=4, choices=DECISION_CHOICES, blank=True)
    decided_by = models.CharField("صاحب القرار", max_length=120, blank=True)
    decided_at = models.DateTimeField("وقت القرار", null=True, blank=True)
    loaded_qty = models.PositiveIntegerField("المحمّل", default=0)
    saved = models.BooleanField("محفوظ", default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="أنشأه", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="pa_samples",
    )
    created_at = models.DateTimeField("اتعمل", auto_now_add=True)

    class Meta:
        verbose_name = "عينة PA"
        verbose_name_plural = "عينات PA"
        ordering = ["id"]

    def __str__(self):
        return f"{self.get_kind_display()} {self.number} ({self.get_grade_display()})"

    # --- القواعد اللي جاية من البروتوتايب بالحرف ---
    @property
    def total_weight(self):
        if self.kind != self.KIND_JERRY:
            return None
        return (self.qty or 0) * (self.unit_weight or 0)

    @property
    def remaining(self):
        return (self.qty or 0) - (self.loaded_qty or 0)

    def missing(self):
        """أول حاجة ناقصة، بنفس أسماء البروتوتايب."""
        if not self.number:
            return "الرقم"
        if self.kind == self.KIND_CAR:
            start = self.samples.filter(position=PaCarSample.POS_START, slot=0).first()
            if start is None or not start.complete():
                return "تحليل عينة البداية"
            if self.decision == self.DECISION_OK and not (self.unit_weight and self.unit_weight > 0):
                return "الوزن"
        else:
            if not (self.qty and self.qty > 0):
                return "العدد"
            if self.kind == self.KIND_JERRY and not (self.unit_weight and self.unit_weight > 0):
                return "وزن الجركن"
            if not self.analysis_complete():
                return "التحليل"
        if not self.decided_by:
            return "صاحب القرار"
        return ""

    def analysis_complete(self):
        return all(v is not None for v in (self.ca, self.so4, self.p2o5, self.density))

    @property
    def okay(self):
        """مطابق وجاهز: محفوظ، مش «لم تحلل»، قراره مطابق، ومفيش حاجة ناقصة."""
        return bool(self.saved and not self.not_analyzed
                    and self.decision == self.DECISION_OK and not self.missing())

    @property
    def status(self):
        if self.not_analyzed:
            return "⛔ لم تحلل"
        if not self.decision:
            return "انتظار"
        missing = self.missing()
        if missing:
            return "ناقص: " + missing
        if self.decision == self.DECISION_OK:
            return "✅ " + ("تم التحميل" if self.kind == self.KIND_CAR else "مطابق")
        return "⛔ غير مطابق"


class PaCarSample(models.Model):
    POS_START = "start"
    POS_MIDDLE = "middle"
    POS_END = "end"
    POS_CHOICES = [
        (POS_START, "بداية"),
        (POS_MIDDLE, "وسط"),
        (POS_END, "نهاية"),
    ]

    record = models.ForeignKey(PaSample, verbose_name="العربية", on_delete=models.CASCADE, related_name="samples")
    position = models.CharField("الموضع", max_length=8, choices=POS_CHOICES)
    slot = models.PositiveSmallIntegerField("الترتيب", default=0)  # 0 = العينة الأساسية، 1-2 استثنائية
    ca = models.DecimalField("Ca%", max_digits=12, decimal_places=4, null=True, blank=True)
    so4 = models.DecimalField("SO4%", max_digits=12, decimal_places=4, null=True, blank=True)
    p2o5 = models.DecimalField("P2O5%", max_digits=12, decimal_places=4, null=True, blank=True)
    density = models.DecimalField("Density", max_digits=12, decimal_places=4, null=True, blank=True)

    class Meta:
        verbose_name = "عينة عربية"
        verbose_name_plural = "عينات العربيات"
        ordering = ["position", "slot"]
        unique_together = [("record", "position", "slot")]

    def complete(self):
        return all(v is not None for v in (self.ca, self.so4, self.p2o5, self.density))

    def __str__(self):
        return f"{self.record.number} · {self.get_position_display()} #{self.slot}"
