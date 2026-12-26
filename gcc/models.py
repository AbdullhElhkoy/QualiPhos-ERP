"""GCC tables. Every operational row belongs to exactly one plant.

Isolation is enforced in one place: :class:`PlantScopedManager` refuses any
query while no plant is set for the request. Views never filter by plant by
hand; the manager does it, and a forgotten plant raises instead of leaking.
"""

import contextvars
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from gcc import shifts


class PlantNotSet(RuntimeError):
    """Raised when a plant-scoped table is queried with no plant selected."""


_current_plant = contextvars.ContextVar("gcc_plant", default=None)


def set_current_plant(plant):
    """Point every plant-scoped table at ``plant`` for this request."""
    return _current_plant.set(plant)


def reset_current_plant(token):
    _current_plant.reset(token)


def current_plant():
    return _current_plant.get()


class PlantScopedQuerySet(models.QuerySet):
    """A queryset that is always already filtered to one plant."""

    def all_plants(self):
        """Explicit, greppable escape hatch — only for cross-plant checks."""
        return self


class PlantScopedManager(models.Manager.from_queryset(PlantScopedQuerySet)):
    def get_queryset(self):
        plant = _current_plant.get()
        if plant is None:
            raise PlantNotSet(
                "استعلام على جدول GCC من غير مصنع محدد — "
                "المصنع لازم ييجي من الرابط (gcc.middleware)."
            )
        return super().get_queryset().filter(plant=plant)

    def all_plants(self):
        return super().get_queryset()


class Plant(models.Model):
    """GCC1 / GCC2. The only shared table in this app."""

    code = models.SlugField(_("الكود"), max_length=20, unique=True)
    name_ar = models.CharField(_("الاسم العربي"), max_length=80)
    is_dcp = models.BooleanField(_("مصنع DCP"), default=False)
    is_active = models.BooleanField(_("مفعّل"), default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["code"]
        verbose_name = _("مصنع GCC")
        verbose_name_plural = _("مصانع GCC")

    def __str__(self):
        return self.name_ar

    def label(self, lang):
        """Arabic UI shows the product name, English UI shows the code."""
        return self.name_ar if lang == "ar" else self.code

    @property
    def is_ready(self):
        return self.is_active


class PlantScopedModel(models.Model):
    """Base for every operational table: a plant column plus the scoped manager."""

    plant = models.ForeignKey(
        Plant, on_delete=models.PROTECT, related_name="%(class)s_rows", verbose_name=_("المصنع")
    )

    objects = PlantScopedManager()

    def save(self, *args, **kwargs):
        if self.plant_id is None:
            plant = _current_plant.get()
            if plant is None:
                raise PlantNotSet("حفظ سطر GCC من غير مصنع محدد.")
            self.plant = plant
        return super().save(*args, **kwargs)

    class Meta:
        abstract = True


class Sequence(PlantScopedModel):
    """One counter per kind per plant — C numbers and order numbers."""

    KIND_C_NUMBER = "c_number"
    KIND_ORDER_EXPORT = "order_export"
    KIND_ORDER_LOCAL = "order_local"
    KIND_CHOICES = [
        (KIND_C_NUMBER, _("رقم C")),
        (KIND_ORDER_EXPORT, _("إخطار تصدير")),
        (KIND_ORDER_LOCAL, _("إخطار محلي")),
    ]

    kind = models.CharField(_("النوع"), max_length=20, choices=KIND_CHOICES)
    current = models.PositiveIntegerField(_("الرقم الحالي"), default=1)
    tons_counted = models.DecimalField(
        _("أطنان داخل الخطوة"), max_digits=14, decimal_places=2, default=Decimal("0")
    )
    tons_per_step = models.PositiveIntegerField(_("كل كام طن يزيد الرقم"), default=10000)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = (("plant", "kind"),)
        verbose_name = _("عدّاد")
        verbose_name_plural = _("عدّادات")

    def __str__(self):
        return f"{self.plant.code} · {self.get_kind_display()} · {self.current}"

    @classmethod
    def load(cls, kind):
        counter, _created = cls.objects.get_or_create(kind=kind)
        return counter

    def take_c_number(self):
        return self.current

    def add_tons(self, tons):
        """Same rule as DCP: the C number moves one step every N tons."""
        tons = Decimal(str(tons or 0))
        step = self.tons_per_step or 10000
        self.tons_counted = (self.tons_counted or Decimal("0")) + tons
        while self.tons_counted >= step:
            self.tons_counted -= step
            self.current += 1
        self.save(update_fields=["tons_counted", "current", "updated_at"])
        return self.current


class ShiftReport(PlantScopedModel):
    """The plant's shift record for one date. Bags hang off it."""

    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    shift_no = models.PositiveSmallIntegerField(_("الوردية"), choices=shifts.SHIFT_CHOICES)
    shift_group = models.CharField(_("المجموعة"), max_length=1, choices=shifts.GROUP_CHOICES)
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="gcc_reports", verbose_name=_("اللي سجّل"),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-shift_no", "shift_group"]
        unique_together = (("plant", "date", "shift_no", "shift_group"),)
        verbose_name = _("سجل وردية")
        verbose_name_plural = _("سجلات الورديات")

    def __str__(self):
        return f"{self.plant.code} · {self.date} · {self.code}"

    @property
    def code(self):
        return f"{self.shift_group}-{self.shift_no}"

    @property
    def shift_label(self):
        return dict(shifts.SHIFT_CHOICES).get(self.shift_no, "")

    @property
    def bags_count(self):
        return self.bags.count()

    @property
    def tons(self):
        total = self.bags.aggregate(models.Sum("weight_kg"))["weight_kg__sum"]
        return (Decimal(total or 0) / Decimal("1000"))


class SampleGroup(PlantScopedModel):
    """The representative sample: chemistry only.

    Classification needs per-plant spec limits, and those start empty for every
    GCC plant, so no class is computed yet.
    """

    report = models.ForeignKey(
        ShiftReport, on_delete=models.CASCADE, related_name="groups", verbose_name=_("الوردية")
    )
    code = models.CharField(_("كود العينة"), max_length=140)
    silo = models.CharField(_("السايلو"), max_length=1, blank=True, default="")
    mc = models.DecimalField("M.C %", max_digits=14, decimal_places=4, null=True, blank=True)
    p2o5 = models.DecimalField("P2O5 %", max_digits=14, decimal_places=4, null=True, blank=True)
    f_ppm = models.DecimalField("F ppm", max_digits=14, decimal_places=4, null=True, blank=True)
    cl = models.DecimalField("Cl %", max_digits=14, decimal_places=4, null=True, blank=True)
    bd = models.DecimalField("B.D", max_digits=14, decimal_places=4, null=True, blank=True)
    ca = models.DecimalField("Ca %", max_digits=14, decimal_places=4, null=True, blank=True)
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="gcc_groups", verbose_name=_("اللي سجّل"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["report", "id"]
        verbose_name = _("عينة ممثلة")
        verbose_name_plural = _("عينات ممثلة")

    def __str__(self):
        return self.code

    @property
    def values(self):
        return {"MC": self.mc, "P2O5": self.p2o5, "F": self.f_ppm, "CL": self.cl, "BD": self.bd, "CA": self.ca}


class Bag(PlantScopedModel):
    """A bag of product. Its number and C number come from the plant counters."""

    report = models.ForeignKey(
        ShiftReport, on_delete=models.CASCADE, related_name="bags", verbose_name=_("الوردية")
    )
    group = models.ForeignKey(
        SampleGroup, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="bags", verbose_name=_("العينة"),
    )
    number = models.PositiveIntegerField(_("رقم البجزة"))
    c_number = models.PositiveIntegerField(_("رقم C"), default=0)
    weight_kg = models.DecimalField(
        _("الوزن كجم"), max_digits=12, decimal_places=2, default=Decimal("1000")
    )
    batch_no = models.CharField(_("الباتش"), max_length=40, blank=True, default="")
    silo = models.CharField(_("السايلو"), max_length=1, blank=True, default="")
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="gcc_bags", verbose_name=_("اللي سجّل"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-report__date", "number"]
        unique_together = (("plant", "number"),)
        verbose_name = _("بجزة")
        verbose_name_plural = _("بجزات")

    def __str__(self):
        return f"{self.number}"

    @property
    def tons(self):
        return Decimal(self.weight_kg or 0) / Decimal("1000")


class SackGroup(PlantScopedModel):
    """A bag opened into sacks: the ton, the sack count and the packing batch."""

    source_bag = models.OneToOneField(
        Bag, on_delete=models.CASCADE, related_name="sack_group", verbose_name=_("الطن")
    )
    sacks_count = models.PositiveIntegerField(_("عدد الشكاير"), default=0)
    weight_per_sack_kg = models.DecimalField(
        _("وزن الشيكارة كجم"), max_digits=8, decimal_places=2, default=Decimal("25")
    )
    batch_no = models.CharField(_("الباتش"), max_length=40, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="gcc_sack_groups", verbose_name=_("اللي سجّل"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("مجموعة شكاير")
        verbose_name_plural = _("مجموعات الشكاير")

    def __str__(self):
        return f"{self.source_bag.number} · {self.sacks_count}"

    @property
    def tons(self):
        return (Decimal(self.sacks_count or 0) * Decimal(self.weight_per_sack_kg or 0)) / Decimal("1000")


class Delivery(PlantScopedModel):
    """A delivery to the plant store, or to a customer."""

    DESTINATION_STORE = "STORE"
    DESTINATION_CHOICES = [(DESTINATION_STORE, _("المخزن"))]

    report = models.ForeignKey(
        ShiftReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="deliveries", verbose_name=_("الوردية"),
    )
    destination = models.CharField(_("الوجهة"), max_length=10, choices=DESTINATION_CHOICES,
                                   default=DESTINATION_STORE)
    delivered_at = models.DateTimeField(_("وقت التسليم"), default=timezone.now)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="gcc_deliveries", verbose_name=_("اللي سجّل"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-delivered_at"]
        verbose_name = _("تسليم")
        verbose_name_plural = _("تسليمات")

    def __str__(self):
        return f"{self.plant.code} · {self.delivered_at:%d/%m/%Y}"

    @property
    def bags_count(self):
        return self.lines.filter(bag__isnull=False).count()

    @property
    def tons(self):
        total = Decimal("0")
        for line in self.lines.all():
            if line.bag_id:
                total += line.bag.tons
            elif line.sack_group_id:
                total += line.sack_group.tons
        return total


class DeliveryLine(PlantScopedModel):
    """One bag or one sack group delivered."""

    delivery = models.ForeignKey(
        Delivery, on_delete=models.CASCADE, related_name="lines", verbose_name=_("التسليم")
    )
    bag = models.ForeignKey(
        Bag, null=True, blank=True, on_delete=models.PROTECT, related_name="delivery_lines",
        verbose_name=_("البجزة"),
    )
    sack_group = models.ForeignKey(
        SackGroup, null=True, blank=True, on_delete=models.PROTECT, related_name="delivery_lines",
        verbose_name=_("مجموعة الشكاير"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("سطر تسليم")
        verbose_name_plural = _("سطور التسليم")


class Preparation(PlantScopedModel):
    """A delivered ton prepared for loading. One row per bag."""

    SECTION_BAGS_EXPORT = "bags_export"
    SECTION_SACKS_EXPORT = "sacks_export"
    SECTION_SACKS_LOCAL = "sacks_local"
    SECTION_CHOICES = [
        (SECTION_BAGS_EXPORT, _("تجهيز بجزات التصدير")),
        (SECTION_SACKS_EXPORT, _("تجهيز شكاير التصدير")),
        (SECTION_SACKS_LOCAL, _("تجهيز شكاير المحلي")),
    ]

    bag = models.OneToOneField(
        Bag, on_delete=models.CASCADE, related_name="preparation", verbose_name=_("الطن")
    )
    section = models.CharField(_("القسم"), max_length=14, choices=SECTION_CHOICES,
                               default=SECTION_BAGS_EXPORT)
    sacks_count = models.PositiveIntegerField(_("عدد الشكاير"), default=0)
    prepared_at = models.DateTimeField(_("وقت التجهيز"), default=timezone.now)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="gcc_preparations", verbose_name=_("اللي سجّل"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-prepared_at"]
        verbose_name = _("تجهيز")
        verbose_name_plural = _("تجهيزات")


class Loading(PlantScopedModel):
    """A loading list: the bags that left against a customer."""

    LOADING_EXPORT = "EXPORT"
    LOADING_DOMESTIC = "DOMESTIC"
    LOADING_CHOICES = [(LOADING_EXPORT, _("تصدير")), (LOADING_DOMESTIC, _("محلي"))]

    report = models.ForeignKey(
        ShiftReport, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="loadings", verbose_name=_("الوردية"),
    )
    customer_name = models.CharField(_("اسم العميل"), max_length=120, blank=True, default="")
    loading_type = models.CharField(_("نوع التحميل"), max_length=10, choices=LOADING_CHOICES,
                                    default=LOADING_EXPORT)
    loaded_at = models.DateTimeField(_("وقت التحميل"), default=timezone.now)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="gcc_loadings", verbose_name=_("اللي سجّل"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-loaded_at"]
        verbose_name = _("تحميل")
        verbose_name_plural = _("تحميلات")

    @property
    def bags_count(self):
        return self.lines.count()


class LoadingLine(PlantScopedModel):
    """One bag on a loading list — a bag loads once."""

    loading = models.ForeignKey(
        Loading, on_delete=models.CASCADE, related_name="lines", verbose_name=_("التحميل")
    )
    bag = models.OneToOneField(
        Bag, on_delete=models.PROTECT, related_name="loading_line", verbose_name=_("البجزة")
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("سطر تحميل")
        verbose_name_plural = _("سطور التحميل")


class WarehouseReturn(PlantScopedModel):
    """A ton sent back from the store: it leaves the warehouse again.

    Creating one deletes the bag's store delivery line, so the balance drops by
    the same amount it rose when the ton was delivered.
    """

    bag = models.ForeignKey(
        Bag, on_delete=models.CASCADE, related_name="warehouse_returns", verbose_name=_("البجزة")
    )
    returned_at = models.DateTimeField(_("وقت المرتجع"), default=timezone.now)
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="gcc_warehouse_returns", verbose_name=_("اللي سجّل"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-returned_at"]
        verbose_name = _("مرتجع للمخزن")
        verbose_name_plural = _("مرتجعات المخزن")


class CustomerReturn(PlantScopedModel):
    """Product a customer sent back, as a quantity."""

    customer_name = models.CharField(_("اسم العميل"), max_length=120)
    date = models.DateField(_("التاريخ"), default=timezone.localdate)
    tons = models.DecimalField(_("الطنانة"), max_digits=12, decimal_places=3, default=Decimal("0"))
    note = models.CharField(_("ملاحظة"), max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="gcc_customer_returns", verbose_name=_("اللي سجّل"),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]
        verbose_name = _("مرتجع عميل")
        verbose_name_plural = _("مرتجعات العملاء")
