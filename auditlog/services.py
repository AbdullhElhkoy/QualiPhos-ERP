"""خدمات سجل الأمان: تسجيل الحركات، وعدّاد محاولات الدخول، وعلامة كلمة السر."""

from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from auditlog.models import AuditEvent, LoginAttempt, PasswordChangeRequired


# --- الحركات -----------------------------------------------------------------

def record(request, kind, detail, actor=None):
    """يسجل حركة أمنية. بيرجع الصف، أو None لو مفيش طلب (زي الأوامر)."""
    user = actor if actor is not None else getattr(request, "user", None)
    if user is not None and not getattr(user, "is_authenticated", False):
        user = None
    label = ""
    if user is not None:
        label = user.get_full_name() or user.username
    return AuditEvent.objects.create(
        kind=kind,
        actor=user,
        actor_label=label,
        detail=(detail or "")[:300],
        ip=client_ip(request) if request is not None else None,
    )


def recent(limit=20):
    return AuditEvent.objects.select_related("actor").order_by("-created_at", "-pk")[:limit]


# --- عنوان الطالب -------------------------------------------------------------

def client_ip(request):
    """عنوان الطالب: آخر عنوان في X-Forwarded-For (أقرب وكيل)، وإلا REMOTE_ADDR.

    آخر عنوان هو اللي الوكيل اللي جنبنا هو اللي كتبه، فمش سهل يتزوّر زي أول
    عنوان اللي العميل نفسه بيبعته.
    """
    forwarded = [part.strip() for part in (request.META.get("HTTP_X_FORWARDED_FOR") or "").split(",")]
    forwarded = [part for part in forwarded if part]
    if forwarded:
        return forwarded[-1][:45]
    return (request.META.get("REMOTE_ADDR") or "")[:45] or None


# --- عدّاد الدخول -------------------------------------------------------------

def _max_failures():
    return int(getattr(settings, "LOGIN_MAX_FAILURES", 5))


def _lock_minutes():
    return int(getattr(settings, "LOGIN_LOCK_MINUTES", 15))


def _window_minutes():
    return int(getattr(settings, "LOGIN_WINDOW_MINUTES", 15))


def login_key(request, username):
    """مفتاح العدّاد: اسم المستخدم + العنوان.

    مفتاح لكل اسم على حدة عشان محاولات حد ما تقفلش حساب حد تاني، والعنوان
    عشان حد ما يقفلش حساب زميله بالتخمين من مكان تاني.
    """
    return f"{(username or '').strip().lower()}|{client_ip(request) or '-'}"[:200]


def locked_for(key):
    """الثواني الباقية في القفل، أو صفر لو مفتوح."""
    row = LoginAttempt.objects.filter(key=key).first()
    if row is None or row.locked_until is None:
        return 0
    left = (row.locked_until - timezone.now()).total_seconds()
    return int(left) if left > 0 else 0


def register_failure(request, key, username=""):
    """يحسب محاولة غلط، ويقفل المفتاح لو وصل للحد. بيرجع ثواني القفل الجديد."""
    now = timezone.now()
    row, _created = LoginAttempt.objects.get_or_create(key=key)
    if row.locked_until is not None and row.locked_until > now:
        return int((row.locked_until - now).total_seconds())
    if row.window_start is None or now - row.window_start > timedelta(minutes=_window_minutes()):
        row.failures, row.window_start = 1, now
    else:
        row.failures += 1
    wait = 0
    if row.failures >= _max_failures():
        row.locked_until = now + timedelta(minutes=_lock_minutes())
        row.failures = 0
        row.window_start = now
        wait = int((row.locked_until - now).total_seconds())
        record(
            request, AuditEvent.KIND_SECURITY,
            f"قفل دخول بعد {_max_failures()} محاولات غلط: {username or key}",
        )
    row.save()
    return wait


def clear_failures(key):
    LoginAttempt.objects.filter(key=key).delete()


# --- علامة تغيير كلمة السر ---------------------------------------------------

def require_change(user):
    """يعلّم الحساب إنه لازم يغيّر كلمة السر (بعد ما الأدمن يعملها أو يصفّرها)."""
    if user is None or not getattr(user, "pk", None):
        return
    PasswordChangeRequired.objects.update_or_create(
        user=user, defaults={"required_at": timezone.now()}
    )


def clear_change(user):
    if user is None or not getattr(user, "pk", None):
        return
    PasswordChangeRequired.objects.filter(user=user).delete()


def is_change_required(user):
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return PasswordChangeRequired.objects.filter(user=user).exists()
