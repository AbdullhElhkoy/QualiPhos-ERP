"""QualiPhos ERP — نموذج البيانات.

كل رقم بجزة هو سجل واحد بحالة واحدة. البجزة بتتولد في تقرير مصنع DCP،
والرقم لازم يكون موجود هنا قبل أي حركة عليه.
"""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .choices import CLASS_CHOICES, CUSTOMER_RETURN_DISPOSALS, DELIVERY_DESTINATIONS, DISPOSITION, LOADING_TYPES, PROPERTIES, PROPERTY_CODES, SALES_ITEM_NAME, SALES_KINDS, SALES_KIND_LABELS, SALES_PALLET_LABELS, SALES_SECTOR, SALES_UNITS, SALES_UNIT_LABELS, SHIFT_CHOICES, SHIFT_GROUP_CHOICES, SILO_CHOICES

from .reference import Cycle, Reason

from .production import Bag, DcpReport

from .logistics import Customer, LOADING_SECTIONS


# ---------------------------------------------------------------------------
# الخواص
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# التصنيفات
# ---------------------------------------------------------------------------



# التصنيف ← التسويق. المطابق (Exp) = G و Y و G+Y و B. المحلي (DOM) = W.
# غير المطابق (NC) = R. نسبة المطابقة هي نسبة التصدير.



# ---------------------------------------------------------------------------
# التحميل والتجهيز والتسليم والشكاير
# ---------------------------------------------------------------------------


# التسليم لمخزن واحد بس — مفيش مخازن مصانع تانية.



# ---------------------------------------------------------------------------
# مرتجع من العملاء: كمية بالطن من غير رقم طن ولا رقم C
# ---------------------------------------------------------------------------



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


# ---------------------------------------------------------------------------
# إخطارات المبيعات
# ---------------------------------------------------------------------------



class ChatRoom(models.Model):
    """غرفة شات: العام لكل المستخدمين، وردية A/B/C/D، أو شخصي بين اتنين."""

    KIND_GENERAL = "general"
    KIND_SHIFT = "shift"
    KIND_DM = "dm"
    KIND_CHOICES = [
        (KIND_GENERAL, _("عام")),
        (KIND_SHIFT, _("وردية")),
        (KIND_DM, _("شخصي")),
    ]

    kind = models.CharField(_("النوع"), max_length=10, choices=KIND_CHOICES)
    shift_group = models.CharField(_("الوردية"), max_length=1, blank=True)
    dm_key = models.CharField(_("مفتاح الشخصي"), max_length=20, blank=True, db_index=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["kind", "shift_group"]
        verbose_name = _("غرفة شات")
        verbose_name_plural = _("غرف الشات")

    def __str__(self):
        return self.title

    @property
    def title(self):
        if self.kind == self.KIND_GENERAL:
            return _("الشات العام")
        if self.kind == self.KIND_SHIFT:
            return f"{_('شات وردية')} {self.shift_group}"
        return _("محادثة شخصية")

    @classmethod
    def general(cls):
        room, _created = cls.objects.get_or_create(kind=cls.KIND_GENERAL)
        return room

    @classmethod
    def shift(cls, group):
        room, _created = cls.objects.get_or_create(kind=cls.KIND_SHIFT, shift_group=group)
        return room

    @classmethod
    def dm(cls, user_a, user_b):
        low, high = sorted([user_a.pk, user_b.pk])
        key = f"{low}-{high}"
        room, _created = cls.objects.get_or_create(kind=cls.KIND_DM, dm_key=key)
        return room

    def partner(self, user):
        """الطرف التاني في المحادثة الشخصية."""
        if self.kind != self.KIND_DM or not self.dm_key:
            return None
        low, high = self.dm_key.split("-")
        other_id = int(high) if str(user.pk) == low else int(low)
        from django.contrib.auth import get_user_model

        return get_user_model().objects.filter(pk=other_id).first()

    def sees(self, user):
        """هل المستخدم ده من حقّه يشوف الغرفة؟"""
        if not getattr(user, "is_authenticated", False):
            return False
        if self.kind == self.KIND_GENERAL:
            return True
        if self.kind == self.KIND_SHIFT:
            return bool(user.shift_group) and user.shift_group == self.shift_group
        if self.kind == self.KIND_DM:
            return str(user.pk) in (self.dm_key or "").split("-")
        return False


class ChatMessage(models.Model):
    """رسالة في غرفة شات."""

    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_chat_messages",
        verbose_name=_("الكاتب"),
    )
    text = models.TextField(_("الرسالة"))
    created_at = models.DateTimeField(_("الوقت"), default=timezone.now)

    class Meta:
        ordering = ["created_at"]
        verbose_name = _("رسالة")
        verbose_name_plural = _("الرسايل")

    def __str__(self):
        return self.text[:40]

    @property
    def author_label(self):
        if not self.author:
            return _("مستخدم محذوف")
        return self.author.get_full_name() or self.author.username

    @property
    def initial(self):
        return (self.author_label or "?").strip()[:1]


class ChatRead(models.Model):
    """آخر مرة كل مستخدم فتح الغرفة — منها بيتحسب غير المقروء."""

    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name="reads")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="dcp_chat_reads"
    )
    last_read_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = (("room", "user"),)
        verbose_name = _("قراءة شات")
        verbose_name_plural = _("قراءات الشات")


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


class ExportBagsContainer(models.Model):
    """حاوية في قائمة بجزات التصدير: رقمها ووزنها القائم والصافي."""

    loading = models.ForeignKey(
        ExportBagsLoading, on_delete=models.CASCADE, related_name="containers",
        verbose_name=_("قائمة التحميل"),
    )
    container_no = models.CharField(_("رقم الحاوية"), max_length=40, blank=True)
    container_no_2 = models.CharField(_("رقم الحاوية التاني"), max_length=40, blank=True)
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


# مصادر صرف البجزات لمصنع حمض الفسفوريك: المستخدم بيختار المصدر لكل تسجيل.
CHURCH_ACID_SOURCES = [
    ("store_waste", _("هادر المخزن")),
    ("broom", _("رصيد الكنسة")),
    ("industrial", _("رصيد الصناعى")),
]
# مصدر قديم اتشال من القايمة: صفوفه القديمة بتفضل في الجدول وبتتعرض باسمها.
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
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = _("سطر تحميل محلي")
        verbose_name_plural = _("سطور التحميل المحلي")

    def __str__(self):
        return f"{self.loading_type} — {self.net_wt}"
