"""هادر المخزن: تحويل كمية من المخزن لهادر، ومرتجع الهادر للكنسة أو للإنتاج."""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from .production import DcpReport


class WarehouseWaste(models.Model):
    """كمية اتحوّلت من المخزن لهادر.

    الهادر بيفضل ضمن رصيد المخزن باسم «هادر شكاير» أو «هادر بجزات»، ومش بينفع
    يتجهّز ولا يتحمّل تاني — بيتحرك بس بمرتجع.
    """

    KINDS = [("sacks", _("شكاير")), ("bags", _("بجزات"))]

    CATEGORIES = [
        ("sacks_local_raw", _("هادر شكاير محلي (غير مجهزة)")),
        ("sacks_export_raw", _("هادر شكاير تصدير (غير مجهزة)")),
        ("sacks_export_prepared", _("هادر شكاير تصدير (تم تجهيزها)")),
        ("sacks_local_prepared", _("هادر شكاير محلي (تم تجهيزها)")),
        ("bags_export_prepared", _("هادر بجزات تصدير (تم تجهيزها)")),
        ("bags_raw", _("هادر بجزات (لم يتم تجهيزها)")),
    ]

    CATEGORY_KINDS = {
        "sacks_local_raw": "sacks",
        "sacks_export_raw": "sacks",
        "sacks_export_prepared": "sacks",
        "sacks_local_prepared": "sacks",
        "bags_export_prepared": "bags",
        "bags_raw": "bags",
    }

    category = models.CharField(_("المربع"), max_length=24, choices=CATEGORIES)
    kind = models.CharField(_("النوع"), max_length=8, choices=KINDS)
    quantity = models.DecimalField(_("الكمية (طن)"), max_digits=12, decimal_places=3, default=Decimal("0"))
    sacks_count = models.PositiveIntegerField(_("عدد الشكاير"), default=0)
    numbers = models.CharField(_("الأرقام"), max_length=240, blank=True)
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="warehouse_wastes", verbose_name=_("الوردية"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_warehouse_wastes",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("هادر المخزن")
        verbose_name_plural = _("هادر المخزن")

    def __str__(self):
        return f"{self.get_category_display()} — {self.quantity}"

    def save(self, *args, **kwargs):
        if not self.kind:
            self.kind = self.CATEGORY_KINDS.get(self.category, "sacks")
        super().save(*args, **kwargs)

    @property
    def returned_quantity(self):
        total = self.returns.aggregate(total=models.Sum("quantity"))["total"]
        return total or Decimal("0")

    @property
    def remaining(self):
        return (self.quantity or Decimal("0")) - self.returned_quantity


class WarehouseWasteReturn(models.Model):
    """مرتجع من الهادر: يروح للكنسة (رصيد الكنسة بس) أو للإنتاج والتعبئة."""

    DESTINATIONS = [
        ("kansa", _("إلى الكنسة")),
        ("production", _("إلى الإنتاج والتعبئة")),
    ]

    waste = models.ForeignKey(
        WarehouseWaste, on_delete=models.CASCADE, related_name="returns",
        verbose_name=_("الهادر"),
    )
    destination = models.CharField(_("إلى"), max_length=12, choices=DESTINATIONS)
    quantity = models.DecimalField(_("الكمية (طن)"), max_digits=12, decimal_places=3, default=Decimal("0"))
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="warehouse_waste_returns", verbose_name=_("الوردية"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_warehouse_waste_returns",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("مرتجع هادر")
        verbose_name_plural = _("مرتجع هادر")

    def __str__(self):
        return f"{self.get_destination_display()} — {self.quantity}"


RAW_SACK_CATEGORIES = ("sacks_local_raw", "sacks_export_raw")
PREPARED_SACK_CATEGORIES = ("sacks_local_prepared", "sacks_export_prepared")
BAG_CATEGORIES = ("bags_export_prepared", "bags_raw")


def wasted_numbers(categories=RAW_SACK_CATEGORIES):
    """أرقام البالات/الأطنان اللي اتحوّلت هادر — بتتشال من قوايم المخزن.

    اللي رجع منها بمرتجع مش بيتشال تاني (بيبقى رجع للإنتاج أو الكنسة).
    """
    numbers = set()
    for row in WarehouseWaste.objects.filter(category__in=categories).exclude(numbers=""):
        if row.remaining <= 0:
            continue
        for part in (row.numbers or "").replace("،", ",").split(","):
            part = part.strip()
            if part.isdigit():
                numbers.add(int(part))
    return numbers


def wasted_tons(categories=PREPARED_SACK_CATEGORIES):
    """إجمالي الهادر المتبقي (بعد المرتجعات) في تصنيف معيّن، بالطن."""
    total = Decimal("0")
    for row in WarehouseWaste.objects.filter(category__in=categories):
        total += row.remaining
    return total
