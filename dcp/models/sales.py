"""sales: moved verbatim out of dcp/models.py."""

from decimal import Decimal
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from .choices import SALES_ITEM_NAME, SALES_KINDS, SALES_KIND_LABELS, SALES_PALLET_LABELS, SALES_SECTOR, SALES_UNITS, SALES_UNIT_LABELS


class SalesNotification(models.Model):
    """إخطار مبيعات: تصدير أو عميل محلى.

    الرقم مسلسل لوحده لكل نوع، والصنف والقطاع ثابتين على مستوى الموديل
    عشان ما يتكتبوش كل مرة.
    """

    kind = models.CharField(_("النوع"), max_length=10, choices=SALES_KINDS)
    number = models.PositiveIntegerField(_("اخطار رقم"))
    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    sector = models.CharField(_("القطاع"), max_length=30, default=SALES_SECTOR)
    country = models.CharField(_("الدولة"), max_length=60, blank=True)
    pi = models.CharField(_("PI"), max_length=40, blank=True)
    purchase_request = models.CharField(_("طلب شراء"), max_length=60, blank=True)
    customer_name = models.CharField(_("اسم العميل"), max_length=120)
    customer_code = models.CharField(_("كود العميل"), max_length=30, blank=True)
    sales_order = models.CharField(_("امر بيع"), max_length=40, blank=True)
    packing_code = models.CharField(_("كود التعبئة"), max_length=30, blank=True)
    packing_desc = models.CharField(_("وصف كود التعبئة"), max_length=160, blank=True)
    sticker = models.BooleanField(_("الاستيكر"), default=False)
    sticker_url = models.CharField(_("رابط الاستيكر"), max_length=300, blank=True)
    pallets = models.CharField(_("البالتات"), max_length=20, blank=True)
    container_cap = models.CharField(_("سعة الحاوية"), max_length=30, blank=True)
    sacks = models.CharField(_("الشكائر"), max_length=60, blank=True)
    bags = models.CharField(_("الباجزات"), max_length=60, blank=True)
    notes = models.CharField(_("ملاحظات"), max_length=200, blank=True)
    batch_no = models.CharField(_("Batch No"), max_length=40, blank=True)
    pro_date = models.CharField(_("Pro Date"), max_length=20, blank=True)
    exp_date = models.CharField(_("Exp Date"), max_length=20, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_sales_notifications",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-number"]
        verbose_name = _("اخطار مبيعات")
        verbose_name_plural = _("اخطارات المبيعات")
        constraints = [
            models.UniqueConstraint(fields=["kind", "number"], name="dcp_sales_kind_number"),
        ]

    def __str__(self):
        return f"{SALES_KIND_LABELS.get(self.kind, self.kind)} {self.number}"

    @property
    def kind_label(self):
        return SALES_KIND_LABELS.get(self.kind, self.kind)

    @property
    def total_quantity(self):
        """إجمالي الدفعات لو فيه دفعات، وإلا إجمالي الأصناف (إخطار قديم)."""
        total = sum((line.quantity for line in self.instalments.all()), Decimal("0"))
        if total:
            return total
        return sum((line.quantity for line in self.items.all()), Decimal("0"))

    @property
    def pi_label(self):
        """«G115 · G116» — كل الـ PI في الإخطار."""
        return " · ".join(line.pi for line in self.instalments.all() if line.pi)

    @property
    def batch_label(self):
        return " · ".join(line.batch_no for line in self.instalments.all() if line.batch_no)

    @property
    def quantity_label(self):
        """«80 طن» — مجموع كميات السطور بالوحدة اللي على السطر الأول."""
        total = self.total_quantity
        if not total:
            return ""
        first = self.items.first()
        unit = SALES_UNIT_LABELS.get(first.unit, first.unit) if first else ""
        return f"{trim_decimal(total)} {unit}".strip()

    @property
    def pallets_label(self):
        return SALES_PALLET_LABELS.get(self.pallets, "")



def trim_decimal(value):
    """80.00 → «80» و 80.50 → «80.5»."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text or "0"



class SalesNotificationItem(models.Model):
    """سطر صنف في الإخطار — اسم الصنف ثابت، والكمية والملاحظات بتتكتب."""

    notification = models.ForeignKey(
        SalesNotification, on_delete=models.CASCADE, related_name="items",
        verbose_name=_("الإخطار"),
    )
    code = models.CharField(_("كود الصنف"), max_length=30, blank=True)
    name = models.CharField(_("اسم الصنف"), max_length=120, default=SALES_ITEM_NAME)
    quantity = models.DecimalField(
        _("الكمية"), max_digits=12, decimal_places=2, default=Decimal("0")
    )
    unit = models.CharField(_("الوحدة"), max_length=10, default="TO", choices=SALES_UNITS)
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]
        verbose_name = _("سطر صنف")
        verbose_name_plural = _("سطور الأصناف")

    def __str__(self):
        return f"{self.name} — {trim_decimal(self.quantity)}"



class SalesInstalment(models.Model):
    """دفعة في الإخطار: الإخطار الواحد ممكن يخرج على أكتر من دفعة.

    كل دفعة ليها PI وباتش وكمية وحاوية وتواريخ لوحدها، والباتش بيمشي مع الـ PI.
    """

    notification = models.ForeignKey(
        SalesNotification, on_delete=models.CASCADE, related_name="instalments",
        verbose_name=_("الإخطار"),
    )
    pi = models.CharField(_("PI"), max_length=40, blank=True)
    batch_no = models.CharField(_("الباتش"), max_length=40, blank=True)
    quantity = models.DecimalField(
        _("الكمية (طن)"), max_digits=12, decimal_places=2, default=Decimal("0")
    )
    bags = models.CharField(_("الباجزات"), max_length=60, blank=True)
    sacks = models.CharField(_("الشكاير"), max_length=60, blank=True)
    pallets = models.CharField(_("البالتات"), max_length=20, blank=True)
    container_cap = models.CharField(_("سعة الحاوية"), max_length=30, blank=True)
    pro_date = models.CharField(_("Pro Date"), max_length=20, blank=True)
    exp_date = models.CharField(_("Exp Date"), max_length=20, blank=True)
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]
        verbose_name = _("دفعة")
        verbose_name_plural = _("الدفعات")

    def __str__(self):
        return f"{self.pi or '—'} · {self.batch_no or '—'}"

    @property
    def quantity_label(self):
        return trim_decimal(self.quantity)

    @property
    def pallets_label(self):
        return SALES_PALLET_LABELS.get(self.pallets, "")



class SalesNotice(models.Model):
    """إشعار تغيير في إخطارات المبيعات — بيوصل لكل المستخدمين.

    كل سطر بيوصف تغيير واحد حصل، وبيفضل غير مقروء لكل مستخدم لحد ما
    يقفل البوب أب بتاعه.
    """

    NOTICE_KINDS = [("add", "اضافة"), ("edit", "تعديل")]

    kind = models.CharField(_("نوع التغيير"), max_length=10, choices=NOTICE_KINDS)
    title = models.CharField(_("العنوان"), max_length=160)
    customer = models.CharField(_("العميل"), max_length=120, blank=True)
    item_summary = models.CharField(_("الصنف والكمية"), max_length=160, blank=True)
    change_summary = models.CharField(_("اللي اتغير"), max_length=400, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_sales_notices",
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("إشعار مبيعات")
        verbose_name_plural = _("إشعارات المبيعات")

    def __str__(self):
        return f"{self.get_kind_display()} — {self.title}"

    @property
    def actor_label(self):
        if not self.actor:
            return ""
        return self.actor.get_full_name() or self.actor.username



class SalesNoticeSeen(models.Model):
    """قفل الإشعار لمستخدم واحد. الإشعار بيفضل ظاهر لباقي المستخدمين."""

    notice = models.ForeignKey(
        SalesNotice, on_delete=models.CASCADE, related_name="seen_by",
        verbose_name=_("الإشعار"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="dcp_sales_seen",
        verbose_name=_("المستخدم"),
    )
    seen_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = _("إشعار مقروء")
        verbose_name_plural = _("إشعارات مقروءة")
        constraints = [
            models.UniqueConstraint(fields=["notice", "user"], name="dcp_sales_notice_one_per_user"),
        ]

