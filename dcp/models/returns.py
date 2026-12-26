"""returns: moved verbatim out of dcp/models.py."""

from decimal import Decimal
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _
from .choices import CUSTOMER_RETURN_DISPOSALS
from .production import DcpReport
from .logistics import Customer
from .sales import trim_decimal


class CustomerReturn(models.Model):
    """كمية راجعة من عميل — بالطن وبس، من غير رقم طن ولا رقم C.

    بتدخل رصيد المخزن ككمية مجرّدة (مش بجزة)، وبتفضل فيه لحد ما يتسجل
    التصرف فيها. عشان كده مالهاش أي علاقة بجدول البجزات: ما ينفعش تتحمّل
    ولا تتسلّم زي طن برقم، وما بتظهرش في قوايم التحميل ولا التسليم.
    """

    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.SET_NULL, related_name="returns"
    )
    customer_name = models.CharField(_("العميل"), max_length=120)
    returned_on = models.DateField(_("تاريخ المرتجع"))
    tons = models.DecimalField(_("الكمية بالطن"), max_digits=10, decimal_places=2)
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL, related_name="customer_returns"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_customer_returns",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)
    # آخر تعديل وآخر مسح: بيتحفظوا عشان الحركة تفضل في سجل النشاط بعد الحذف.
    edited_at = models.DateTimeField(_("وقت آخر تعديل"), null=True, blank=True)
    edited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_customer_returns_edited",
    )
    deleted_at = models.DateTimeField(_("وقت المسح"), null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_customer_returns_deleted",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("مرتجع من العملاء")
        verbose_name_plural = _("مرتجعات العملاء")

    @property
    def disposed_tons(self):
        """اللي اتصرف فيه بالفعل — مجموع التصرفات المسجلة اللي ما اتمسحتش."""
        total = self.disposals.filter(deleted_at__isnull=True).aggregate(total=models.Sum("tons"))["total"]
        return total or Decimal("0")

    @property
    def remaining_tons(self):
        """الباقي في المخزن من الكمية دي."""
        return (self.tons or Decimal("0")) - self.disposed_tons

    @property
    def is_open(self):
        return self.remaining_tons > 0

    def __str__(self):
        return f"{self.customer_name} — {trim_decimal(self.tons)} طن"



class CustomerReturnDisposal(models.Model):
    """التصرف في كمية من مرتجع العملاء: تصرف أو بيع أو تحميل — بالطن."""

    customer_return = models.ForeignKey(
        CustomerReturn, on_delete=models.CASCADE, related_name="disposals"
    )
    kind = models.CharField(_("نوع التصرف"), max_length=8, choices=CUSTOMER_RETURN_DISPOSALS)
    tons = models.DecimalField(_("الكمية بالطن"), max_digits=10, decimal_places=2)
    disposed_on = models.DateField(_("تاريخ التصرف"))
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_customer_return_disposals",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)
    deleted_at = models.DateTimeField(_("وقت المسح"), null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_customer_return_disposals_deleted",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("تصرف في مرتجع عملاء")
        verbose_name_plural = _("تصرفات مرتجع العملاء")

    def __str__(self):
        return f"{self.get_kind_display()} — {trim_decimal(self.tons)} طن"

