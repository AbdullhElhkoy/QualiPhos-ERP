"""production: moved verbatim out of dcp/models.py."""

from decimal import Decimal
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from .choices import CLASS_CHOICES, DISPOSITION, SHIFT_CHOICES, SHIFT_GROUP_CHOICES, SILO_CHOICES
from .reference import Cycle, Reason


class DcpReport(models.Model):
    """تقرير مصنع DCP — C-1-10. البجزة بتتولد هنا."""

    date = models.DateField()
    shift_no = models.PositiveSmallIntegerField(choices=SHIFT_CHOICES)
    shift_group = models.CharField(max_length=1, choices=SHIFT_GROUP_CHOICES)
    cycle_day = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="اليوم داخل دورة الثمانية أيام"
    )
    note = models.CharField(max_length=200, blank=True)
    # أسماء الـQC على الوردية — بتتطبع في ورق التحميل، وبتتكتب مرة واحدة للوردية.
    qc_specialist_name = models.CharField(_("QC Specialist"), max_length=120, blank=True)
    qc_chemist_name = models.CharField(_("QC Chemist"), max_length=120, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_reports",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-shift_no", "shift_group"]
        unique_together = (("date", "shift_no", "shift_group"),)

    def __str__(self):
        return f"{self.code} — {self.date}"

    @property
    def code(self):
        return f"{self.shift_group}-{self.shift_no}"

    @property
    def shift_label(self):
        return dict(SHIFT_CHOICES).get(self.shift_no, "")

    @property
    def bags_count(self):
        return self.bags.count()

    @property
    def tons(self):
        total = self.bags.aggregate(models.Sum("weight_kg"))["weight_kg__sum"]
        return Decimal(total or 0) / Decimal(1000)



class Batch(models.Model):
    """باتش إنتاج داخل الوردية (TYPE و Q في تقرير المصنع)."""

    report = models.ForeignKey(DcpReport, on_delete=models.CASCADE, related_name="batches")
    code = models.CharField(max_length=40)
    batch_type = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["report", "code"]
        unique_together = (("report", "code"),)

    def __str__(self):
        return self.code



def _stamp(moment):
    """تاريخ ووقت بساعة 12 مع AM/PM: 21/12/2026 9:26 PM."""
    local = timezone.localtime(moment)
    return f"{local:%d/%m/%Y} {local.strftime('%-I:%M %p')}"



class NoteEdit(models.Model):
    """سجل تعديلات الملاحظة الكيميائية: مين عدّلها وإمتى، والقيمة قبل وبعد.

    الملاحظة الكيميائية بتتقفل بعد الحفظ، ورئيس القسم بس اللي بيعدّلها،
    وكل تعديل بيسيب سطر ظاهر جنب الملاحظة في كل الشاشات والطباعة والإكسل.
    """

    group = models.ForeignKey(
        "SampleGroup", on_delete=models.CASCADE, related_name="note_edits"
    )
    edited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_note_edits",
    )
    edited_at = models.DateTimeField(auto_now_add=True)
    old_value = models.CharField(max_length=200, blank=True)
    new_value = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-edited_at", "-id"]
        verbose_name = _("تعديل ملاحظة كيميائية")
        verbose_name_plural = _("تعديلات الملاحظة الكيميائية")

    def __str__(self):
        return f"{self.group_id} · {_stamp(self.edited_at)}"

    @property
    def who(self):
        user = self.edited_by
        if user is None:
            return "مستخدم محذوف"
        return user.get_full_name() or user.get_username()

    @property
    def line(self):
        """السطر اللي بيظهر جنب الملاحظة: «تم التعديل من خلال … — التاريخ». """
        return f"تم التعديل من خلال {self.who} — {_stamp(self.edited_at)}"



class ChemistryEdit(models.Model):
    """سطر في السجل لكل تحليل بيتغيّر بعد الحفظ: البارامتر، مين عدّله، إمتى، والقيمة قبل وبعد."""

    group = models.ForeignKey(
        "SampleGroup", on_delete=models.CASCADE, related_name="chem_edits"
    )
    edited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_chem_edits",
    )
    edited_at = models.DateTimeField(auto_now_add=True)
    bag = models.ForeignKey(
        "Bag", null=True, blank=True, on_delete=models.CASCADE, related_name="chem_edits"
    )
    param = models.CharField(max_length=12)
    old_value = models.CharField(max_length=40, blank=True)
    new_value = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ["-edited_at", "-id"]
        verbose_name = _("تعديل تحليل عينة")
        verbose_name_plural = _("تعديلات تحاليل العينات")

    def __str__(self):
        return f"{self.group_id} · {self.param} · {_stamp(self.edited_at)}"

    @property
    def who(self):
        user = self.edited_by
        if user is None:
            return "مستخدم محذوف"
        return user.get_full_name() or user.get_username()

    @property
    def line(self):
        """السطر اللي بيتكتب في الملاحظات: «تم التعديل لـ MC من خلال … — التاريخ»."""
        return f"تم التعديل لـ {self.param} من خلال {self.who} — {_stamp(self.edited_at)}"

    @property
    def was(self):
        """القيمة القديمة — عشان القارئ يشوف كانت كام."""
        return f"كانت {self.old_value or '—'} وبقت {self.new_value or '—'}"



class SampleGroup(models.Model):
    """العينة الممثلة: مجموعة بجزات بكود واحد، بتحاليلها.

    العينة الممثلة بتتحسب كعينة واحدة، مش بتتكرر على كل بجزة.
    """

    report = models.ForeignKey(DcpReport, on_delete=models.CASCADE, related_name="groups")
    cycle = models.ForeignKey(Cycle, on_delete=models.PROTECT, related_name="groups")
    code = models.CharField(max_length=140)
    default_silo = models.CharField(max_length=1, choices=SILO_CHOICES)
    mc = models.DecimalField("M.C %", max_digits=14, decimal_places=4, null=True, blank=True)
    p2o5 = models.DecimalField("P2O5 %", max_digits=14, decimal_places=4, null=True, blank=True)
    f_ppm = models.DecimalField("F ppm", max_digits=14, decimal_places=4, null=True, blank=True)
    cl = models.DecimalField("Cl %", max_digits=14, decimal_places=4, null=True, blank=True)
    bd = models.DecimalField("B.D", max_digits=14, decimal_places=4, null=True, blank=True)
    ca = models.DecimalField("Ca %", max_digits=14, decimal_places=4, null=True, blank=True)
    classification = models.CharField(max_length=3, choices=CLASS_CHOICES, blank=True)
    im_mark = models.CharField(max_length=1, blank=True, choices=[("W", "W"), ("R", "R")],
                               help_text="علامة IM: W أو R")
    over_mark = models.CharField(max_length=1, blank=True, choices=[("W", "W"), ("R", "R")],
                                 help_text="علامة OVER: W أو R")
    color_mark = models.CharField(max_length=1, blank=True, choices=[("W", "W"), ("R", "R")],
                                  help_text="علامة COLOR: W أو R")
    rc_codes = models.CharField(
        max_length=60, blank=True,
        help_text="أسباب R-C المحسوبة من الكيمياء، متوصلة بـ + (زي M.C+P2O5)",
    )
    wc_codes = models.CharField(
        max_length=60, blank=True,
        help_text="أسباب W-C المحسوبة من الكيمياء، متوصلة بـ +",
    )
    rc_reason = models.ForeignKey(
        Reason, null=True, blank=True, on_delete=models.SET_NULL, related_name="groups_rc"
    )
    wc_reason = models.ForeignKey(
        Reason, null=True, blank=True, on_delete=models.SET_NULL, related_name="groups_wc"
    )
    # ملاحظة المعمل: اللي بتتكتب وقت التحليل (العمود القديم note، والقيم القديمة فضلت فيه).
    note = models.CharField(max_length=200, blank=True)
    # ملاحظة مفتوحة: نص حر طويل، منفصل عن ملاحظة المعمل.
    open_note = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="dcp_groups",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["report", "id"]

    def __str__(self):
        return self.code

    @property
    def values(self):
        return {
            "MC": self.mc,
            "P2O5": self.p2o5,
            "F": self.f_ppm,
            "CL": self.cl,
            "BD": self.bd,
            "CA": self.ca,
        }

    @property
    def disposition(self):
        return DISPOSITION.get(self.classification, "")



class Bag(models.Model):
    # تحاليل البجزة نفسها (اختياري): لو فاضية، البجزة بتاخد تحاليل عينتها.
    mc = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    p2o5 = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    f_ppm = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    cl = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    bd = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    ca = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)

    """البجزة: سجل واحد، بحالة واحدة، وبتنتمي لدورة ورقم وسايلو."""

    report = models.ForeignKey(DcpReport, on_delete=models.CASCADE, related_name="bags")
    group = models.ForeignKey(
        SampleGroup, null=True, blank=True, on_delete=models.SET_NULL, related_name="bags"
    )
    cycle = models.ForeignKey(Cycle, on_delete=models.PROTECT, related_name="bags")
    number = models.PositiveIntegerField()
    c_number = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="رقم C وقت تسجيل البجزة — بيتحفظ عليها ومش بيتغيّر بعد كده",
    )
    silo = models.CharField(max_length=1, choices=SILO_CHOICES)
    weight_kg = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1000"))
    batch = models.ForeignKey(
        Batch, null=True, blank=True, on_delete=models.SET_NULL, related_name="bags"
    )
    height_cm = models.DecimalField(
        max_digits=6, decimal_places=1, null=True, blank=True,
        help_text="ارتفاع القفير بالسنتيمتر — بيحكم G أو Y لما P2O5 يعدي 40.5",
    )
    height_pick = models.CharField(
        max_length=1, blank=True, choices=[("Y", "Y"), ("G", "G")],
        help_text="G أو Y — بيتسجل بس لما التحليل يطلع أصفر أو أخضر",
    )
    physical_cause = models.ForeignKey(
        Reason, null=True, blank=True, on_delete=models.SET_NULL, related_name="bags_physical"
    )
    classification_override = models.CharField(
        max_length=3, choices=CLASS_CHOICES, blank=True,
        help_text="لو الطبيعة (IM / OVER / COLOR) هي اللي حكمت مش الكيمياء",
    )
    classification = models.CharField(max_length=3, choices=CLASS_CHOICES, blank=True)
    im_mark = models.CharField(max_length=1, blank=True, choices=[("W", "W"), ("R", "R")],
                               help_text="علامة IM: W أو R")
    over_mark = models.CharField(max_length=1, blank=True, choices=[("W", "W"), ("R", "R")],
                                 help_text="علامة OVER: W أو R")
    color_mark = models.CharField(max_length=1, blank=True, choices=[("W", "W"), ("R", "R")],
                                  help_text="علامة COLOR: W أو R")
    rc_codes = models.CharField(max_length=60, blank=True, help_text="أسباب R-C من الكيمياء")
    wc_codes = models.CharField(max_length=60, blank=True, help_text="أسباب W-C من الكيمياء")
    rc_reason = models.ForeignKey(
        Reason, null=True, blank=True, on_delete=models.SET_NULL, related_name="bags_rc"
    )
    wc_reason = models.ForeignKey(
        Reason, null=True, blank=True, on_delete=models.SET_NULL, related_name="bags_wc"
    )
    open_note = models.TextField(
        blank=True, default="", help_text="ملاحظات أخرى على البجزة نفسها",
    )
    is_im = models.BooleanField("I.M", default=False)
    is_test = models.BooleanField("بجزة اختبار", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["cycle__number", "number"]
        # التعارض على الدورة والرقم بس — السايلو جزء من الهوية مش من الفحص
        unique_together = (("cycle", "number"),)
        indexes = [models.Index(fields=["report", "silo"])]

    def __str__(self):
        return f"{self.silo} {self.number}"

    @property
    def label(self):
        return f"{self.silo} {self.number}"

    @property
    def values(self):
        """تحاليل البجزة: قيمها هي لو اتكتبت، وإلا تحاليل عينتها."""
        group = self.group.values if self.group is not None else {}
        return {
            "MC": self.mc if self.mc is not None else group.get("MC"),
            "P2O5": self.p2o5 if self.p2o5 is not None else group.get("P2O5"),
            "F": self.f_ppm if self.f_ppm is not None else group.get("F"),
            "CL": self.cl if self.cl is not None else group.get("CL"),
            "BD": self.bd if self.bd is not None else group.get("BD"),
            "CA": self.ca if self.ca is not None else group.get("CA"),
        }

    @property
    def disposition(self):
        return DISPOSITION.get(self.classification, "")

    @property
    def is_conforming(self):
        return self.disposition == "EXP"

    def clean_classification(self):
        """يحسب التصنيف من الكيمياء، مع مراعاة الطبيعة اللي اختارها الشخص."""
        from dcp.classification import classify_bag

        return classify_bag(self)

