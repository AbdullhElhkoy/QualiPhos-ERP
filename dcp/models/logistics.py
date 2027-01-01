"""logistics: moved verbatim out of dcp/models.py."""

from decimal import Decimal
from django.conf import settings
from django.db import models
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from .choices import CLASS_CHOICES, DELIVERY_DESTINATIONS, LOADING_TYPES
from .production import Bag, DcpReport


class PackingBatch(models.Model):
    """لستة الباتش: رئيس القسم بيسجلها، وشيت تعبئة الشكاير بيختار منها.

    القايمة بتبدأ فاضية. وطول ما هي فاضية عمود الباتش في الشيت بيفضل كتابة حرة،
    وأول ما يبقى فيها أسماء الشيت بيختار منها بس.
    """

    BATCH_KIND_LOCAL = "local"
    BATCH_KIND_EXPORT = "export"
    BATCH_KIND_CHOICES = [
        (BATCH_KIND_LOCAL, _("محلي")),
        (BATCH_KIND_EXPORT, _("تصدير")),
    ]

    name = models.CharField(_("الباتش"), max_length=40)
    number = models.CharField(_("الرقم"), max_length=20, blank=True, default="")
    kind = models.CharField(
        _("النوع"), max_length=10, choices=BATCH_KIND_CHOICES, blank=True, default="",
        help_text=_("محلي ولا تصدير — بيتحدد وقت الإضافة."),
    )
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_packing_batches",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "number"]
        verbose_name = _("باتش")
        verbose_name_plural = _("لستة الباتش")
        # الاسم ممكن يتكرر — الرقم هو اللي بيفرّق، والكود الكامل (اسم + رقم) هو اللي متكررش.
        constraints = [
            models.UniqueConstraint(fields=["name", "number"], name="dcp_packingbatch_code_unique"),
        ]

    @property
    def code(self):
        """الكود الكامل اللي بيتخزن على الطن وبيظهر في القوايم: البادئة + الرقم ملزوقين.

        «OV W 1» + «1126» = «OV W 11126»، ونفس البادئة + «0127» = «OV W 10127».
        """
        return f"{self.name}{self.number}".strip()

    @classmethod
    def code_taken(cls, code, exclude_pk=None):
        """الكود ممكن يتكرر من تقسيم تاني (OV W 11 + 126)، فبنتأكد من الكود نفسه."""
        code = (code or "").strip()
        if not code:
            return False
        qs = cls.objects.all()
        if exclude_pk:
            qs = qs.exclude(pk=exclude_pk)
        return any(batch.code == code for batch in qs)

    def __str__(self):
        return self.code



class PackingBoxNumbers(models.Model):
    """أرقام الخانة (محلي/تصدير): بتفضل مكانها في الخانة.

    الاسم بيتكتب مرة، وكل رقم في الخانة بيعمل كود لوحده: «OV W 1» + 1126 و0127
    = «OV W 11126» و«OV W 10127». وكل اسم جديد بعد كده بياخد أرقام الخانة زي ما هي.
    """

    kind = models.CharField(
        _("النوع"), max_length=10, unique=True, choices=PackingBatch.BATCH_KIND_CHOICES,
    )
    number_1 = models.CharField(_("الرقم الأول"), max_length=20, blank=True, default="")
    number_2 = models.CharField(_("الرقم التاني"), max_length=20, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("أرقام خانة الباتش")
        verbose_name_plural = _("أرقام خانات الباتش")

    def numbers(self):
        return [n for n in (self.number_1, self.number_2) if n]

    @classmethod
    def load(cls, kind):
        row, _created = cls.objects.get_or_create(kind=kind)
        return row

    def __str__(self):
        return f"{self.get_kind_display()}: {' '.join(self.numbers()) or '—'}"



class Country(models.Model):
    """قايمة الدول — رئيس القسم هو اللي بيحدّثها، والتحميل بيختار منها."""

    name = models.CharField(_("الدولة"), max_length=80, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("دولة")
        verbose_name_plural = _("الدول")

    def __str__(self):
        return self.name



class Customer(models.Model):
    """قايمة العملاء — رئيس القسم هو اللي بيحدّثها، والتحميل بيختار منها."""

    name = models.CharField(_("العميل"), max_length=120, unique=True)
    code = models.CharField(_("الكود"), max_length=40, blank=True)
    country = models.ForeignKey(
        Country, null=True, blank=True, on_delete=models.SET_NULL, related_name="customers"
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("عميل")
        verbose_name_plural = _("العملاء")

    def __str__(self):
        return self.name



PREPARATION_SECTIONS = [
    ("bags_export", "بجزات التصدير"),
    ("sacks_export", "شكاير التصدير"),
    ("sacks_local", "شكاير المحلي"),
]



class Preparation(models.Model):
    """التجهيز: طن بيتجهّز لدفعة في إخطار، وباتش التعبئة مكتوب بإيد.

    الطن ممكن يتجهّز على أكتر من سطر: يتجهّز منه جزء والباقي يفضل مش متجهّز
    (يتجهّز بعدين أو يتحمّل فرش). المجموع ما يعديش عدد شكاير البالة، وده
    اللي بيتحرس عليه في شاشة التجهيز.
    """

    bag = models.ForeignKey(
        Bag, on_delete=models.PROTECT, related_name="preparations", verbose_name=_("البجزة")
    )
    section = models.CharField(
        _("القسم"), max_length=14, choices=PREPARATION_SECTIONS, blank=True,
    )
    # الحاوية اللي الطن ده اتحمّل فيها — بتتحدد أوتوماتيك بالوزن وقت الحفظ.
    container = models.ForeignKey(
        "ExportBagsContainer", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="prepared_bags", verbose_name=_("الحاوية"),
    )
    notification = models.ForeignKey(
        "SalesNotification", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="preparations", verbose_name=_("الإخطار"),
    )
    instalment = models.ForeignKey(
        "SalesInstalment", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="preparations", verbose_name=_("الدفعة"),
    )
    packing_batch = models.CharField(_("باتش التعبئة"), max_length=40)
    sacks_count = models.PositiveIntegerField(_("عدد الشكاير"), default=0)
    prepared_at = models.DateTimeField(_("وقت التجهيز"), auto_now_add=True)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL, related_name="preparations"
    )
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_preparations",
    )

    class Meta:
        ordering = ["-prepared_at"]
        verbose_name = _("تجهيز")
        verbose_name_plural = _("التجهيز")

    def __str__(self):
        return f"{self.bag.label} — {self.packing_batch}"

    @property
    def prepared_tons(self):
        """الكمية المتجهّزة: الشكاير اللي اتجهّزت × وزن الشيكارة، وإلا وزن البجزة.

        الاسم مش ``tons`` لأن شاشة التجهيز بتحط ``row.tons`` على الصف بنفسها.
        """
        if self.sacks_count:
            group = self.bag.sack_groups.first() if self.bag_id else None
            per_sack = (group.weight_per_sack_kg if group is not None else None) or Decimal("25")
            return (Decimal(self.sacks_count) * Decimal(per_sack)) / Decimal("1000")
        return (self.bag.weight_kg or Decimal("0")) / Decimal("1000")

    @property
    def prepared_sacks(self):
        """مجموع الشكاير المتجهّزة على البجزة دي من كل السطور."""
        return (
            Preparation.objects.filter(bag_id=self.bag_id)
            .aggregate(total=Sum("sacks_count"))["total"]
            or 0
        )



class SackGroup(models.Model):
    """الشكاير: بجزة كبيرة بتتفتح شكاير ٢٥ كجم، وكل مجموعة شكاير ليها تصنيفها."""

    source_bag = models.ForeignKey(
        Bag, on_delete=models.PROTECT, related_name="sack_groups", verbose_name=_("البجزة الكبيرة")
    )
    sacks_count = models.PositiveIntegerField(_("عدد الشكاير"), default=0)
    weight_per_sack_kg = models.DecimalField(
        _("وزن الشكارة كجم"), max_digits=8, decimal_places=2, default=Decimal("25")
    )
    packing_batch = models.CharField(_("باتش التعبئة"), max_length=40, blank=True)
    # باتش التصدير مربوط بدفعته: الكود والـPI بيتقروا منها، مش متخزنين نص تاني
    instalment = models.ForeignKey(
        "SalesInstalment", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="sack_groups", verbose_name=_("الدفعة"),
    )
    pallet_no = models.PositiveIntegerField(_("رقم البالته"), null=True, blank=True)
    classification = models.CharField(_("التصنيف"), max_length=3, choices=CLASS_CHOICES, blank=True)
    opened_at = models.DateTimeField(_("وقت الفتح"), auto_now_add=True)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL, related_name="sack_groups"
    )
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_sack_groups",
    )

    class Meta:
        ordering = ["-opened_at"]
        verbose_name = _("مجموعة شكاير")
        verbose_name_plural = _("الشكاير")

    @property
    def batch_code(self):
        """كود الباتش: من الدفعة لو البالة تصدير، وإلا النص المحلي."""
        if self.instalment_id and self.instalment is not None:
            return (self.instalment.batch_no or "").strip()
        return (self.packing_batch or "").strip()

    @property
    def pi(self):
        """PI الدفعة — للعرض والتقارير، مش على شاشة التعبئة."""
        if self.instalment_id and self.instalment is not None:
            return (self.instalment.pi or "").strip()
        return ""

    def __str__(self):
        return f"{self.source_bag.label} — {self.sacks_count}"



class PackingSpec(models.Model):
    """مواصفة تعبئة الشكاير: قاعدة توليد الباتش والقواعد اللي بيشتغل بيها الموديول.

    كل الأدوار بتقراها، والمدير بس هو اللي بيغيّرها — زي صفحة المواصفة.
    """

    batch_rule = models.TextField(
        "قاعدة توليد رقم الباتش", blank=True, default="",
        help_text="شكل الرقم، وبيتولّد من إيه، وإمتى بيتغيّر أو بيتلغى.",
    )
    extra_rules = models.TextField(
        "قواعد إضافية للتعبئة", blank=True, default="",
    )
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_packing_specs",
    )

    class Meta:
        verbose_name = _("مواصفة تعبئة الشكاير")
        verbose_name_plural = _("مواصفة تعبئة الشكاير")

    def __str__(self):
        return "مواصفة تعبئة الشكاير"

    @classmethod
    def current(cls):
        spec, _created = cls.objects.get_or_create(pk=1)
        return spec



LOADING_SECTIONS = [
    ("bags_export", "بجزات تصدير"),
    ("bags_local", "بجزات محلي"),
    ("sacks_export", "شكاير تصدير"),
    ("sacks_local", "شكاير محلي"),
]



class LoadingSlip(models.Model):
    """قائمة تحميل: الورقة اللي بتتطبع — التاريخ والوردية والبيانات المشتركة على الحاويات.

    أقسامها أربعة: بجزات تصدير، بجزات محلي، شكاير تصدير، شكاير محلي. التصدير
    بيتسجل بالكمية مع رقم الإخطار والـ PI، والمحلي بيتسجل بالباتش والعميل وقت
    التحميل. الحاويات تحت الورقة، وكل حاوية ليها أرقامها.
    """

    section = models.CharField(_("القسم"), max_length=14, choices=LOADING_SECTIONS)
    report = models.ForeignKey(
        "DcpReport", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="loading_slips", verbose_name=_("الوردية"),
    )
    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    notification = models.ForeignKey(
        "SalesNotification", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="loading_slips", verbose_name=_("الإخطار"),
    )
    instalment = models.ForeignKey(
        "SalesInstalment", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="loading_slips", verbose_name=_("الدفعة"),
    )
    product = models.CharField(_("الصنف"), max_length=40, default="DCP")
    country = models.CharField(_("الدولة"), max_length=60, blank=True)
    customer_name = models.CharField(_("العميل"), max_length=120, blank=True)
    dom_exp = models.CharField(_("DOM / EXP"), max_length=10, blank=True)
    packing = models.CharField(_("التعبئة"), max_length=40, blank=True)
    bn = models.CharField(_("B.N"), max_length=40, blank=True)
    net_wt = models.DecimalField(
        _("Net.WT"), max_digits=10, decimal_places=2, default=Decimal("0")
    )
    gross_wt = models.DecimalField(
        _("Gross WT"), max_digits=12, decimal_places=2, default=Decimal("0")
    )
    premission_no = models.CharField(_("Premission No"), max_length=40, blank=True)
    batch_no = models.CharField(_("الباتش"), max_length=40, blank=True)
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_loading_slips",
    )
    created_at = models.DateTimeField(_("وقت التسجيل"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("قائمة تحميل")
        verbose_name_plural = _("قائمة التحميلات")

    def __str__(self):
        return f"{self.get_section_display()} — {self.date:%d/%m/%Y}"

    @property
    def is_export(self):
        return self.section.endswith("_export")

    @property
    def is_sacks(self):
        return self.section.startswith("sacks")



class LoadingSlipLine(models.Model):
    """حاوية في قائمة التحميل: رقم الحاوية وأرقامها اللي في الخانة."""

    slip = models.ForeignKey(LoadingSlip, on_delete=models.CASCADE, related_name="containers")
    container_no = models.CharField(_("رقم الحاوية"), max_length=40, blank=True)
    net_wt = models.DecimalField(
        _("Net.WT"), max_digits=10, decimal_places=2, null=True, blank=True,
        help_text=_("وزن الحاوية بالطن — الرقم في الورقة بيساوي طن"),
    )
    packing = models.CharField(_("التعبئة"), max_length=40, blank=True)
    bags_numbers = models.TextField(_("أرقام البجزات"), blank=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = _("حاوية")
        verbose_name_plural = _("الحاويات")

    def __str__(self):
        return self.container_no or "—"

    @property
    def numbers(self):
        return [part for part in (self.bags_numbers or "").replace("\n", " ").split() if part]



class Loading(models.Model):
    """التحميل: كل رقم موجود على البجزة بيتنقل هنا، والتحميل مجمّع بالتصنيف."""

    loaded_at = models.DateTimeField(_("وقت التحميل"), auto_now_add=True)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL, related_name="loadings"
    )
    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.PROTECT, verbose_name=_("العميل")
    )
    country = models.ForeignKey(
        Country, null=True, blank=True, on_delete=models.SET_NULL, verbose_name=_("الدولة")
    )
    loading_type = models.CharField(_("نوع التحميل"), max_length=10, choices=LOADING_TYPES)
    container_no = models.CharField(_("رقم الحاوية"), max_length=40, blank=True)
    classification = models.CharField(_("التصنيف"), max_length=3, choices=CLASS_CHOICES, blank=True)
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_loadings",
    )

    class Meta:
        ordering = ["-loaded_at"]
        verbose_name = _("تحميل")
        verbose_name_plural = _("التحميل")

    def __str__(self):
        return f"{self.customer} — {self.loaded_at:%Y-%m-%d %H:%M}"

    @property
    def bags_count(self):
        return self.lines.count()

    @property
    def tons(self):
        total = sum(float(line.bag.weight_kg or 0) for line in self.lines.all())
        return Decimal(total) / Decimal(1000)



class LoadingLine(models.Model):
    """رقم بجزة محمّل. الرقم بيتقفل بعد التحميل ومايتحمّلش تاني."""

    loading = models.ForeignKey(Loading, on_delete=models.CASCADE, related_name="lines")
    bag = models.OneToOneField(
        Bag, on_delete=models.PROTECT, related_name="loading_line", verbose_name=_("البجزة")
    )

    class Meta:
        verbose_name = _("سطر تحميل")
        verbose_name_plural = _("سطور التحميل")

    def __str__(self):
        return self.bag.label



class Delivery(models.Model):
    """التسليم: الشكاير والبجزات الكبيرة بتتسلم، والكنسة كمية من غير أرقام."""

    delivered_at = models.DateTimeField(_("وقت التسليم"), auto_now_add=True)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL, related_name="deliveries"
    )
    destination = models.CharField(
        _("جهة التسليم"), max_length=12, choices=DELIVERY_DESTINATIONS
    )
    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.SET_NULL, verbose_name=_("العميل")
    )
    broom_kg = models.DecimalField(
        _("الكنسة كجم"), max_digits=12, decimal_places=2, default=Decimal("0")
    )
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_deliveries",
    )

    class Meta:
        ordering = ["-delivered_at"]
        verbose_name = _("تسليم")
        verbose_name_plural = _("التسليمات")

    @property
    def destination_label(self):
        """المخزن واحد. أي تسليم قديم متسجل بجهة تانية بيتقري «المخزن» من غير ما السجل يتغيّر."""
        return dict(DELIVERY_DESTINATIONS).get(self.destination, _("المخزن"))

    def __str__(self):
        return f"{self.destination_label} — {self.delivered_at:%Y-%m-%d %H:%M}"

    @property
    def bags_count(self):
        return self.lines.count()



class DeliveryLine(models.Model):
    """سطر تسليم: بجزة كبيرة أو مجموعة شكاير.

    مجموعة الشكاير بتتسلّم مرة واحدة بس — القاعدة على مستوى قاعدة البيانات
    عشان أي مسار تسليم جديد يلتزم بيها، مش شاشة التسليم لوحدها.
    """

    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE, related_name="lines")
    bag = models.ForeignKey(
        Bag, null=True, blank=True, on_delete=models.PROTECT, related_name="delivery_lines",
        verbose_name=_("البجزة"),
    )
    sack_group = models.ForeignKey(
        SackGroup, null=True, blank=True, on_delete=models.PROTECT, related_name="delivery_lines",
        verbose_name=_("مجموعة الشكاير"),
    )

    class Meta:
        verbose_name = _("سطر تسليم")
        verbose_name_plural = _("سطور التسليم")
        constraints = [
            models.UniqueConstraint(
                fields=["sack_group"],
                condition=models.Q(sack_group__isnull=False),
                name="dcp_delivery_line_one_per_sack_group",
            ),
        ]

    def __str__(self):
        return str(self.bag or self.sack_group)



RETURN_KINDS = [
    ("bag", "بجزة"),
    ("sack", "طن شكاير"),
]



class WarehouseReturn(models.Model):
    """مرتجع من المخزن: بيلغي تسليم سطر واحد ويرجّع الكمية مكانها.

    السطر بيتشال من التسليم، والمرتجع بيحفظ صورة منه (رقم الطن ورقم C
    والباتش والكمية) عشان يطبع ويتقري في سجل النشاط بعد ما التسليم يتلغي.
    """

    returned_at = models.DateTimeField(_("وقت المرتجع"), auto_now_add=True)
    kind = models.CharField(_("النوع"), max_length=6, choices=RETURN_KINDS)
    report = models.ForeignKey(
        DcpReport, null=True, blank=True, on_delete=models.SET_NULL, related_name="warehouse_returns"
    )
    delivery_at = models.DateTimeField(_("وقت التسليم الأصلي"))
    ton_number = models.PositiveIntegerField(_("رقم الطن"))
    c_number = models.CharField(_("رقم C"), max_length=8, blank=True)
    batch = models.CharField(_("الباتش"), max_length=40, blank=True)
    sacks_count = models.PositiveIntegerField(_("عدد الشكاير"), default=0)
    weight_per_sack_kg = models.DecimalField(
        _("وزن الشيكارة كجم"), max_digits=8, decimal_places=2, default=Decimal("25")
    )
    bag = models.ForeignKey(
        Bag, null=True, blank=True, on_delete=models.PROTECT,
        related_name="warehouse_returns", verbose_name=_("البجزة"),
    )
    sack_group = models.ForeignKey(
        SackGroup, null=True, blank=True, on_delete=models.PROTECT,
        related_name="warehouse_returns", verbose_name=_("مجموعة الشكاير"),
    )
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    batch_key = models.CharField(
        _("مجموعة المرتجع"), max_length=32, blank=True,
        help_text="المرتجع الجماعي بيتسجل بمفتاح واحد عشان يظهر حركة واحدة في سجل النشاط",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_warehouse_returns",
    )

    class Meta:
        ordering = ["-returned_at"]
        verbose_name = _("مرتجع من المخزن")
        verbose_name_plural = _("مرتجعات المخزن")

    @property
    def tons(self):
        """طن شكاير = عدد الشكاير × وزن الشيكارة ÷ ١٠٠٠ (المخزّن فضل عدد)."""
        value = Decimal(self.sacks_count or 0) * Decimal(self.weight_per_sack_kg or 25) / Decimal("1000")
        text = format(value.normalize(), "f")
        return text.rstrip("0").rstrip(".") if "." in text else text

    def __str__(self):
        return f"{self.get_kind_display()} — {self.ton_number}"

