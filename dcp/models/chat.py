"""chat: moved verbatim out of dcp/models.py."""

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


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

