"""حسابات QualiPhos ERP — مستخدمين لوحدهم، مش مستخدمين الـERP."""

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _


class User(AbstractUser):
    """مستخدم التطبيق: لكل واحد دور في المصنع.

    الأدوار هي اللي بتحدد مين يدخل حدود المواصفة والأسباب والمستخدمين.
    """

    ROLE_ADMIN = "admin"
    ROLE_MANAGER = "manager"
    ROLE_DEPARTMENT_HEAD = "department_head"
    ROLE_SHIFT_HEAD = "shift_head"
    ROLE_CHEMIST = "chemist"
    ROLE_SUPERVISOR = "supervisor"
    ROLE_SPECIALIST = "specialist"

    # الترتيب من الأخصائي للمدير: الأخصائي هو الافتراضي لأي حساب جديد
    ROLE_CHOICES = [
        (ROLE_ADMIN, _("أدمن")),
        (ROLE_SPECIALIST, _("أخصائي")),
        (ROLE_SUPERVISOR, _("مشرف")),
        (ROLE_CHEMIST, _("كميائي")),
        (ROLE_SHIFT_HEAD, _("رئيس وردية")),
        (ROLE_DEPARTMENT_HEAD, _("رئيس قسم")),
        (ROLE_MANAGER, _("مدير")),
    ]

    MANAGING_ROLES = (ROLE_ADMIN, ROLE_MANAGER, ROLE_DEPARTMENT_HEAD)

    SHIFT_GROUP_CHOICES = [("A", "A"), ("B", "B"), ("C", "C"), ("D", "D")]

    role = models.CharField(_("الدور"), max_length=20, choices=ROLE_CHOICES, default=ROLE_SPECIALIST)
    # الثيم اللي اختاره المستخدم — بيتبدّل من الزرار اللي في الشريط العلوي.
    THEME_CHOICES = [("light", "نهاري"), ("dark", "ليلي")]
    theme = models.CharField(_("الثيم"), max_length=8, choices=THEME_CHOICES, default="light")
    shift_group = models.CharField(
        _("مجموعة الوردية"), max_length=1, choices=SHIFT_GROUP_CHOICES, blank=True
    )
    # صلاحية مستقلة: إدخال الإخطارات وتعديلها. بتتفتح للحساب من شاشة تعديل الحساب.
    can_enter_notices = models.BooleanField("إدخال وتعديل الإخطارات", default=False)

    class Meta:
        verbose_name = _("مستخدم")
        verbose_name_plural = _("المستخدمين")

    @property
    def role_label(self):
        return dict(self.ROLE_CHOICES).get(self.role, "")

    @property
    def can_enter_notices_perm(self):
        return bool(self.is_superuser or self.can_enter_notices)

    def can(self, section, action="view"):
        """هل الحساب ده يقدر يعمل العملية دي على الشاشة دي؟"""
        if not self.is_active:
            return False
        # الأدمن بيمسك كل الصلاحيات بقاعدة، مش بصف في الداتابيز: أي مفتاح جديد
        # بيدخل الكود بيدخل معاه من غير ما حد يفتحله صف.
        if self.is_superuser or self.role == self.ROLE_ADMIN:
            return True
        return self.perms.filter(section=section, **{f"can_{action}": True}).exists()

    @property
    def can_manage(self):
        return bool(
            self.is_superuser or self.is_active and self.role in self.MANAGING_ROLES
        )

    @property
    def can_manage_users(self):
        """إدارة المستخدمين للأدمن بس — مش للمدير ولا رئيس القسم."""
        return bool(self.is_superuser or self.is_active and self.role == self.ROLE_ADMIN)


class Permission(models.Model):
    """صلاحية حساب على شاشة: قراءة / إضافة / تعديل."""

    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="perms")
    section = models.CharField("الشاشة", max_length=60)
    can_view = models.BooleanField("قراءة", default=False)
    can_add = models.BooleanField("إضافة", default=False)
    can_edit = models.BooleanField("تعديل", default=False)

    class Meta:
        unique_together = ("user", "section")
        verbose_name = "صلاحية"
        verbose_name_plural = "الصلاحيات"

    def __str__(self):
        return f"{self.user} — {self.section}"
