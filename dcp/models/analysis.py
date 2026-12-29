"""عناصر التحليل اللي بتتضاف من البرنامج.

كل عنصر بيبقى عمود في شاشة التصنيف: الكيميائي خانة رقم على العينة الممثلة،
والفيزيائي اختيار فاضي / W / R على البجزة. العناصر الستة الأصلية (MC, P2O5,
F, Cl, BD, CA) مالهاش علاقة بالجداول دي وبتفضل زي ما هي.

مفيش مسح: «شغال = لا» بيخفي العمود من الإدخال، والقيم القديمة تفضل موجودة.
"""

from django.db import models


class AnalysisItem(models.Model):
    CHEM, PHYS = "CHEM", "PHYS"
    KIND_CHOICES = [(CHEM, "كيميائي"), (PHYS, "فيزيائي")]

    kind = models.CharField(max_length=4, choices=KIND_CHOICES)
    code = models.CharField(max_length=20, unique=True)  # ثابت بعد الإنشاء
    label = models.CharField("الاسم", max_length=60)
    unit = models.CharField("الوحدة", max_length=10, blank=True)
    position = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField("شغال", default=True)

    class Meta:
        ordering = ["kind", "position", "pk"]
        verbose_name = "عنصر تحليل"
        verbose_name_plural = "عناصر التحليل"

    def __str__(self):
        return self.label


class SampleResult(models.Model):
    """قيمة عنصر كيميائي على العينة الممثلة.

    البجزة بتاخد قيمة عينتها لو ملهاش قيمة خاصة بيها — نفس قاعدة العناصر
    الستة الأصلية.
    """

    sample = models.ForeignKey(
        "dcp.SampleGroup", on_delete=models.CASCADE, related_name="extra_results")
    item = models.ForeignKey(
        AnalysisItem, on_delete=models.PROTECT, related_name="sample_results")
    value = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["sample", "item"], name="one_sample_result_per_item"),
        ]

    def __str__(self):
        return f"{self.sample_id} · {self.item_id}"


class BagResult(models.Model):
    """قيمة أو علامة عنصر على بجزة: الفيزيائي W/R، والكيميائي قيمة لو اتحددت."""

    bag = models.ForeignKey("dcp.Bag", on_delete=models.CASCADE, related_name="extra_results")
    item = models.ForeignKey(
        AnalysisItem, on_delete=models.PROTECT, related_name="bag_results")
    value = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    level = models.CharField(max_length=1, blank=True, choices=[("W", "W"), ("R", "R")])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["bag", "item"], name="one_result_per_item"),
        ]

    def __str__(self):
        return f"{self.bag_id} · {self.item_id}"
