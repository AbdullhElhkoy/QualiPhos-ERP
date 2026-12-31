"""loading: moved verbatim out of dcp/models.py."""

from decimal import Decimal
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from .production import DcpReport
from .logistics import Customer, LOADING_SECTIONS


class ExportBagsLoading(models.Model):
    """قائمة تحميل بجزات التصدير: الإخطار والدفعة فوق، والحاويات تحت.

    أرقام البجزات مش بتتكتب هنا — بتتقرأ من التجهيز على نفس الـ PI،
    وأوزان الحاويات بس هي اللي بتتكتب. أخصائي الجودة هو اللي بيسجّل،
    وكيميائي الوردية بيتختار من ناس الوردية.
    """

    section = models.CharField(
        _("القسم"), max_length=14, choices=LOADING_SECTIONS, default="bags_export",
        help_text=_("بجزات تصدير ولا شكاير تصدير — القايمتين منفصلتين."),
    )
    notification = models.ForeignKey(
        "SalesNotification", on_delete=models.PROTECT, related_name="export_bags_loadings",
        verbose_name=_("الإخطار"),
    )
    instalment = models.ForeignKey(
        "SalesInstalment", on_delete=models.PROTECT, related_name="export_bags_loadings",
        verbose_name=_("الدفعة"),
    )
    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="export_bags_loadings", verbose_name=_("الوردية"),
    )
    qc_specialist = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_export_bags_loadings", verbose_name=_("أخصائي الجودة"),
    )
    qc_specialist_name = models.CharField(_("اسم أخصائي الجودة"), max_length=120, blank=True)
    qc_chemist = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_export_bags_chemist_loadings", verbose_name=_("كيميائي الوردية"),
    )
    qc_chemist_name = models.CharField(_("اسم كيميائي الوردية"), max_length=120, blank=True)
    qc_chemist_role = models.CharField(_("دور كيميائي الوردية"), max_length=20, blank=True)
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("تحميل بجزات تصدير")
        verbose_name_plural = _("تحميل بجزات التصدير")

    def __str__(self):
        return f"بجزات تصدير — إخطار {self.notification.number} · PI {self.instalment.pi}"

    @property
    def containers_total(self):
        """عدد أرقام الحاويات: السطر ممكن يشيل حاويتين بأوزان واحدة."""
        return sum(1 for row in self.containers.all() if row.container_no) + sum(
            1 for row in self.containers.all() if row.container_no_2
        )



class ExportTruck(models.Model):
    """عربية في قائمة تحميل التصدير: رقمها ووزنها القائم والصافي، والحاويات تحتها.

    العربية هي اللي بتشيل الحاويات، فوزن العربية هو اللي بيتسجل هنا، ووزن كل
    حاوية بيتسجل على الحاوية نفسها.
    """

    loading = models.ForeignKey(
        ExportBagsLoading, on_delete=models.CASCADE, related_name="trucks",
        verbose_name=_("قائمة التحميل"),
    )
    car_number = models.CharField(_("رقم العربية"), max_length=40, blank=True)
    gross_wt = models.DecimalField(
        _("Gross WT"), max_digits=12, decimal_places=2, default=Decimal("0")
    )
    net_wt = models.DecimalField(
        _("Net WT"), max_digits=12, decimal_places=2, default=Decimal("0")
    )
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = _("عربية تحميل تصدير")
        verbose_name_plural = _("عربيات تحميل التصدير")

    def __str__(self):
        return self.car_number or "—"

    @property
    def containers_total(self):
        """عدد أرقام الحاويات اللي على العربية."""
        return sum(1 for row in self.containers.all() if row.container_no) + sum(
            1 for row in self.containers.all() if row.container_no_2
        )


class ExportBagsContainer(models.Model):
    """حاوية في قائمة بجزات التصدير: رقمها ووزنها القائم والصافي، وتحت العربية بتاعتها."""

    loading = models.ForeignKey(
        ExportBagsLoading, on_delete=models.CASCADE, related_name="containers",
        verbose_name=_("قائمة التحميل"),
    )
    truck = models.ForeignKey(
        "ExportTruck", null=True, blank=True, on_delete=models.CASCADE,
        related_name="containers", verbose_name=_("العربية"),
    )
    container_no = models.CharField(_("رقم الحاوية"), max_length=40, blank=True)
    container_no_2 = models.CharField(_("رقم الحاوية التاني"), max_length=40, blank=True)
    packing = models.CharField(_("التعبئة"), max_length=40, blank=True)
    gross_wt = models.DecimalField(
        _("Gross WT"), max_digits=12, decimal_places=2, default=Decimal("0")
    )
    net_wt = models.DecimalField(
        _("Net WT"), max_digits=12, decimal_places=2, default=Decimal("0")
    )
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = _("حاوية تحميل")
        verbose_name_plural = _("حاويات التحميل")

    def __str__(self):
        return self.container_no or "—"



LOCAL_LOADING_KINDS = [
    ("فرش", _("فرش")),
    ("بالتات", _("بالتات")),
]



class LocalLoading(models.Model):
    """قائمة تحميل محلي: العميل ونوع التحميل والأوزان — من غير إخطار ولا حاويات.

    شكاير محلي بتاخد من الكميات المتجهّزة في المخزن، وده رأس القائمة اللي
    بيتسجل عليها العميل ونوع التحميل (فرش أو بالتات).
    """

    section = models.CharField(
        _("القسم"), max_length=14, choices=LOADING_SECTIONS, default="sacks_local",
    )
    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="local_loadings", verbose_name=_("الوردية"),
    )
    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="local_loadings", verbose_name=_("اسم العميل"),
    )
    customer_name = models.CharField(_("اسم العميل"), max_length=120, blank=True)
    car_number = models.CharField(_("عربية"), max_length=40, blank=True)
    numbers = models.CharField(
        _("أرقام البجزات المحمّلة"), max_length=400, blank=True, default="",
        help_text=_("أرقام البجزات اللي اتحمّلت على العربية دي — بتتكتب لوحدها من الأرقام اللي اتحمّلت."),
    )
    notification = models.ForeignKey(
        "SalesNotification", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="local_loadings", verbose_name=_("إخطار التصدير"),
    )
    instalment = models.ForeignKey(
        "SalesInstalment", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="local_loadings", verbose_name=_("PI"),
    )
    note = models.CharField(_("ملاحظات"), max_length=160, blank=True)
    qc_specialist_name = models.CharField(_("أخصائي الجودة"), max_length=120, blank=True)
    qc_chemist = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_local_loadings", verbose_name=_("كيميائي الوردية"),
    )
    qc_chemist_name = models.CharField(_("اسم كيميائي الوردية"), max_length=120, blank=True)
    qc_chemist_role = models.CharField(_("دور كيميائي الوردية"), max_length=20, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="dcp_local_loadings_created",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("تحميل محلي")
        verbose_name_plural = _("تحميل محلي")

    def __str__(self):
        return f"{self.customer_name or '—'} — {self.date:%d/%m/%Y}"

    @property
    def gross_total(self):
        return sum((row.gross_wt for row in self.rows.all()), Decimal("0"))

    @property
    def net_total(self):
        return sum((row.net_wt for row in self.rows.all()), Decimal("0"))



class LocalLoadingRow(models.Model):
    """سطر في قائمة التحميل المحلي: نوع التحميل (فرش/بالتات) والوزن القائم والصافي."""

    loading = models.ForeignKey(
        LocalLoading, on_delete=models.CASCADE, related_name="rows", verbose_name=_("القائمة"),
    )
    loading_type = models.CharField(
        _("نوع التحميل"), max_length=10, choices=LOCAL_LOADING_KINDS, blank=True, default="",
    )
    gross_wt = models.DecimalField(_("Gross WT"), max_digits=12, decimal_places=2, default=Decimal("0"))
    net_wt = models.DecimalField(_("Net WT"), max_digits=12, decimal_places=2, default=Decimal("0"))
    batch = models.CharField(_("باتش التعبئة"), max_length=40, blank=True, default="")
    quantity = models.DecimalField(_("الكمية (طن)"), max_digits=12, decimal_places=2, default=Decimal("0"))
    numbers = models.CharField(_("الأرقام"), max_length=400, blank=True, default="")
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = _("سطر تحميل محلي")
        verbose_name_plural = _("سطور التحميل المحلي")

    def __str__(self):
        return f"{self.loading_type} — {self.net_wt}"

