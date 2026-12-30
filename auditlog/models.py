"""سجل الأمان: حركات النسخ الاحتياطي والحسابات، ومحاولات الدخول، وعلامة تغيير كلمة السر.

الجداول هنا لوحدها عن قصد: هي حالة أمنية ماشية مع الوقت، مش جزء من بيانات
المصنع، وبتتقرا في سجل النشاط وفي أمر `manage.py audit`.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class AuditEvent(models.Model):
    """حركة واحدة تستاهل تتسجل: مين عمل إيه، منين، وامتى."""

    KIND_BACKUP = "backup"
    KIND_USER = "user"
    KIND_SETUP = "setup"
    KIND_LOGIN = "login"
    KIND_SECURITY = "security"
    KIND_CHOICES = [
        (KIND_BACKUP, _("نسخة احتياطية")),
        (KIND_USER, _("حسابات وصلاحيات")),
        (KIND_SETUP, _("أول حساب")),
        (KIND_LOGIN, _("دخول")),
        (KIND_SECURITY, _("أمان")),
    ]

    kind = models.CharField(_("النوع"), max_length=20, choices=KIND_CHOICES, db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="audit_events",
        verbose_name=_("اللي عملها"),
    )
    # الاسم وقت الحركة: الحساب ممكن يتغير أو يتمسح بعدين والسطر يفضل مفهوم.
    actor_label = models.CharField(_("اسم اللي عملها"), max_length=120, blank=True)
    detail = models.CharField(_("التفاصيل"), max_length=300, blank=True)
    ip = models.GenericIPAddressField(_("العنوان"), null=True, blank=True)
    created_at = models.DateTimeField(_("الوقت"), default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("حركة أمنية")
        verbose_name_plural = _("سجل الأمان")

    def __str__(self):
        return f"{self.get_kind_display()} — {self.detail}"

    @property
    def verb_label(self):
        """الفعل اللي بيتعرض في سجل النشاط."""
        return {
            self.KIND_BACKUP: _("نزّل نسخة"),
            self.KIND_USER: _("عدّل حساب"),
            self.KIND_SETUP: _("أنشأ أول حساب"),
            self.KIND_LOGIN: _("دخل"),
            self.KIND_SECURITY: _("حركة أمنية"),
        }.get(self.kind, _("حركة أمنية"))


class LoginAttempt(models.Model):
    """عدّاد محاولات الدخول الغلط لمفتاح واحد (اسم المستخدم + العنوان).

    الصف بيتقفل بعد عدد محاولات، والقفل بيفتح لوحده بعد المدة — من غير ما حد
    يعمل حاجة. المفتاح اسم+عنوان عشان وردية الليل ما تتقفلش بسبب حد تاني.
    """

    key = models.CharField(_("المفتاح"), max_length=200, unique=True)
    failures = models.PositiveIntegerField(_("محاولات غلط"), default=0)
    window_start = models.DateTimeField(_("بداية العد"), default=timezone.now)
    locked_until = models.DateTimeField(_("مقفول لحد"), null=True, blank=True)

    class Meta:
        verbose_name = _("محاولة دخول")
        verbose_name_plural = _("محاولات الدخول")

    def __str__(self):
        return self.key


class PasswordChangeRequired(models.Model):
    """الحساب لازم يغيّر كلمة السر قبل ما يكمل.

    العلامة في جدول لوحدها مش عمود على المستخدم: بتتفتح لما الأدمن يعمل أو
    يصفّر كلمة سر، وبتتقفل أول ما صاحبها يغيّرها بنفسه.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="password_change_required", verbose_name=_("المستخدم"),
    )
    required_at = models.DateTimeField(_("مطلوب من"), default=timezone.now)

    class Meta:
        verbose_name = _("تغيير كلمة سر مطلوب")
        verbose_name_plural = _("تغيير كلمة السر المطلوب")

    def __str__(self):
        return f"{self.user} — {self.required_at:%Y-%m-%d %H:%M}"
