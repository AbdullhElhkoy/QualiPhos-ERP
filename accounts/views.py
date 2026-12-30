"""شاشات المستخدمين: أول حساب، وإضافة الـ35، وتغيير كلمة السر."""

from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

import re

from accounts.models import User
from accounts.permissions import ensure_auto_sections, form_groups, granted_set, save_perms
from auditlog import services as security
from auditlog.models import AuditEvent


def _has_manager():
    return User.objects.filter(
        Q(role__in=User.MANAGING_ROLES) | Q(is_superuser=True), is_active=True
    ).exists()


def _needs_setup():
    """شاشة أول حساب بتتفتح بس لما مفيش أي حساب خالص.

    قبل كده كانت بتتفتح لما مفيش «مدير نشط»، فلو كل المدراء اتعملهم إيقاف
    (أو اتنقلوا لأدوار تانية) الشاشة كانت تفتح للنت كله ويعمل حد حساب رئيس
    قسم. دلوقتي: فيه حسابات = مفيش شاشة إعداد.
    """
    return not User.objects.exists()


# Django 5.2 غيّر نص «كلمة السر قصيرة» ومافيش ترجمة عربية ليه في كتالوجه،
# فبنكتبه بالعربي هنا بدل ما يظهر إنجليزي في شاشة عربية.
_TOO_SHORT = re.compile(
    r"This password is too short\. It must contain at least (\d+) characters?\."
)


def _arabic_password_message(text):
    return _TOO_SHORT.sub(
        lambda found: (
            "كلمة المرور هذه قصيرة جدا. "
            f"يجب أن تتكون من {found.group(1)} حروف على الأقل."
        ),
        text,
    )


def _check_password(password, user=None):
    try:
        validate_password(password, user)
    except ValidationError as error:
        return " · ".join(_arabic_password_message(item) for item in error.messages)
    return ""


def setup(request):
    """أول حساب: بيشتغل مرة واحدة بس، ولحد ما يبقى فيه أي حساب."""
    if not _needs_setup():
        return redirect("dcp:login")

    error = ""
    form = {"full_name": "", "username": ""}
    if request.method == "POST":
        full_name = (request.POST.get("full_name") or "").strip()
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        confirm = request.POST.get("confirm") or ""
        form = {"full_name": full_name, "username": username}

        missing = []
        if not full_name:
            missing.append("الاسم")
        if not username:
            missing.append("اسم المستخدم")
        if not password:
            missing.append("كلمة السر")
        if password and password != confirm:
            missing.append("تأكيد كلمة السر (مش مطابق)")

        if missing:
            error = "ناقص: " + "، ".join(missing)
        elif User.objects.filter(username__iexact=username).exists():
            error = "اسم المستخدم ده موجود."
        else:
            problem = _check_password(password)
            if problem:
                error = problem
            else:
                user = User.objects.create_user(
                    username=username, password=password,
                    first_name=full_name, role=User.ROLE_DEPARTMENT_HEAD,
                )
                login(request, user, backend="django.contrib.auth.backends.ModelBackend")
                security.record(
                    request, AuditEvent.KIND_SETUP,
                    f"أول حساب: {user.username}",
                )
                messages.success(
                    request,
                    "تم. انت دلوقتي رئيس القسم، وتقدر تعمل باقي الحسابات من شاشة المستخدمين.",
                )
                return redirect("dcp:home")

    return render(request, "accounts/setup.html", {"error": error, "form": form})


@login_required(login_url="dcp:login")
def users(request):
    if not request.user.can("admin.users", "view"):
        raise Http404("لا يوجد شيء هنا.")

    rows = User.objects.order_by("-is_active", "first_name", "username")
    return render(request, "accounts/users.html", {"rows": rows})


@login_required(login_url="dcp:login")
def user_new(request):
    """صفحة مستقلة لحساب جديد."""
    if not request.user.can("admin.users", "edit"):
        raise Http404("لا يوجد شيء هنا.")

    form = {
        "full_name": "", "username": "", "role": User.ROLE_SPECIALIST,
        "shift_group": "", "can_enter_notices": False,
    }

    if request.method == "POST":
        form = {
            "full_name": (request.POST.get("full_name") or "").strip(),
            "username": (request.POST.get("username") or "").strip(),
            "role": (request.POST.get("role") or User.ROLE_SPECIALIST).strip(),
            "shift_group": (request.POST.get("shift_group") or "").strip(),
            "can_enter_notices": bool(request.POST.get("can_enter_notices")),
        }
        password = request.POST.get("password") or ""

        missing = []
        if not form["full_name"]:
            missing.append("الاسم")
        if not form["username"]:
            missing.append("اسم المستخدم")
        if form["role"] not in dict(User.ROLE_CHOICES):
            missing.append("الدور")
        if not password:
            missing.append("كلمة السر")

        problems = []
        if missing:
            problems.append("ناقص: " + "، ".join(missing))
        if form["username"] and User.objects.filter(username__iexact=form["username"]).exists():
            problems.append("اسم المستخدم ده موجود.")
        if password:
            problem = _check_password(password)
            if problem:
                problems.append(problem)

        if problems:
            for item in problems:
                messages.error(request, item)
        else:
            created = User.objects.create_user(
                username=form["username"], password=password,
                first_name=form["full_name"], role=form["role"],
                shift_group=form["shift_group"],
                can_enter_notices=form["can_enter_notices"],
            )
            save_perms(request, created)
            security.require_change(created)
            security.record(
                request, AuditEvent.KIND_USER,
                f"حساب جديد: {created.username} ({created.role_label})",
            )
            messages.success(request, f"الحساب {form['full_name']} اتضاف.")
            return redirect("accounts:users")

    ensure_auto_sections()
    return render(request, "accounts/user_form.html", {
        "mode": "new",
        "form": form,
        "roles": User.ROLE_CHOICES,
        "shift_groups": User.SHIFT_GROUP_CHOICES,
        "groups": form_groups(),
        "granted": granted_set(None),
    })


@login_required(login_url="dcp:login")
def edit_user(request, user_id):
    """صفحة مستقلة لكل حساب: الاسم واسم المستخدم والدور والوردية والصلاحيات
    وكلمة السر والحالة."""
    if not request.user.can("admin.users", "edit"):
        raise Http404("لا يوجد شيء هنا.")

    target = get_object_or_404(User, pk=user_id)

    form = {
        "full_name": target.first_name,
        "username": target.username,
        "role": target.role,
        "shift_group": target.shift_group,
        "can_enter_notices": target.can_enter_notices,
        "is_active": target.is_active,
    }

    if request.method == "POST":
        form = {
            "full_name": (request.POST.get("full_name") or "").strip(),
            "username": (request.POST.get("username") or "").strip(),
            "role": (request.POST.get("role") or User.ROLE_SPECIALIST).strip(),
            "shift_group": (request.POST.get("shift_group") or "").strip(),
            "can_enter_notices": bool(request.POST.get("can_enter_notices")),
            "is_active": bool(request.POST.get("is_active")),
        }
        password = request.POST.get("password") or ""

        missing = []
        if not form["full_name"]:
            missing.append("الاسم")
        if not form["username"]:
            missing.append("اسم المستخدم")
        if form["role"] not in dict(User.ROLE_CHOICES):
            missing.append("الدور")
        if target.pk == request.user.pk and not form["is_active"]:
            missing.append("مش هتقدر توقف حسابك انت")

        problems = []
        if missing:
            problems.append("ناقص: " + "، ".join(missing))
        if form["username"] and User.objects.filter(
            username__iexact=form["username"]
        ).exclude(pk=target.pk).exists():
            problems.append("اسم المستخدم ده موجود.")
        if password:
            problem = _check_password(password, target)
            if problem:
                problems.append(problem)

        if problems:
            for item in problems:
                messages.error(request, item)
        else:
            changed = ["first_name", "username", "role", "shift_group", "can_enter_notices", "is_active"]
            target.first_name = form["full_name"]
            target.username = form["username"]
            target.role = form["role"]
            target.shift_group = form["shift_group"]
            target.can_enter_notices = form["can_enter_notices"]
            target.is_active = form["is_active"]
            if password:
                target.set_password(password)
                changed.append("password")
            target.save(update_fields=changed)
            save_perms(request, target)
            if password:
                security.require_change(target)
            security.record(
                request, AuditEvent.KIND_USER,
                f"تعديل حساب: {target.username} ({target.role_label})"
                + (" + كلمة سر" if password else "")
                + (" + صلاحيات" if request.POST.getlist("perm") else ""),
            )
            if password and target.pk == request.user.pk:
                update_session_auth_hash(request, target)
            messages.success(request, f"بيانات {form['full_name']} اتحدثت.")
            return redirect("accounts:users")

    ensure_auto_sections()
    return render(request, "accounts/user_form.html", {
        "mode": "edit",
        "target": target,
        "form": form,
        "roles": User.ROLE_CHOICES,
        "shift_groups": User.SHIFT_GROUP_CHOICES,
        "groups": form_groups(),
        "granted": granted_set(target),
    })


@login_required(login_url="dcp:login")
@require_POST
def set_password(request, user_id):
    if not request.user.can("admin.users", "edit"):
        raise Http404("لا يوجد شيء هنا.")

    target = get_object_or_404(User, pk=user_id)
    password = request.POST.get("password") or ""
    if not password:
        messages.error(request, f"{target.first_name or target.username}: ناقص كلمة السر.")
    else:
        problem = _check_password(password, target)
        if problem:
            messages.error(request, problem)
        else:
            target.set_password(password)
            target.save(update_fields=["password"])
            security.require_change(target)
            security.record(
                request, AuditEvent.KIND_USER,
                f"كلمة سر جديدة: {target.username}",
            )
            messages.success(request, f"كلمة سر {target.first_name or target.username} اتغيرت.")
    return redirect("accounts:users")


@login_required(login_url="dcp:login")
@require_POST
def toggle_user(request, user_id):
    if not request.user.can("admin.users", "edit"):
        raise Http404("لا يوجد شيء هنا.")

    target = get_object_or_404(User, pk=user_id)
    if target.pk == request.user.pk:
        messages.error(request, "مش هتقدر توقف حسابك انت.")
    else:
        target.is_active = not target.is_active
        target.save(update_fields=["is_active"])
        security.record(
            request, AuditEvent.KIND_USER,
            f"{'تفعيل' if target.is_active else 'إيقاف'} حساب: {target.username}",
        )
        messages.success(
            request,
            f"{target.first_name or target.username}: "
            + ("اتفعّل." if target.is_active else "اتوقف."),
        )
    return redirect("accounts:users")


@login_required(login_url="dcp:login")
def own_password(request):
    error = ""
    if request.method == "POST":
        current = request.POST.get("current") or ""
        password = request.POST.get("password") or ""
        confirm = request.POST.get("confirm") or ""
        if not request.user.check_password(current):
            error = "كلمة السر الحالية غلط."
        elif password != confirm:
            error = "تأكيد كلمة السر مش مطابق."
        else:
            problem = _check_password(password, request.user)
            if problem:
                error = problem
            else:
                request.user.set_password(password)
                request.user.save(update_fields=["password"])
                update_session_auth_hash(request, request.user)
                security.clear_change(request.user)
                messages.success(request, "كلمة السر اتغيرت.")
                return redirect("dcp:home")
    return render(request, "accounts/password.html", {"error": error})
