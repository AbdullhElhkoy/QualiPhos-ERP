"""Shift reading for GCC — imported read-only from the DCP rotation.

The rotation is one source of truth: DCP's ``dcp.rotation`` module computes the
shift group and slot from the clock and touches no table. GCC imports it and
never changes it.

What is *not* reusable as-is is the edit window: ``dcp.rotation.can_edit`` and
``deadline_for`` take a DCP report. GCC keeps the same rules here, against its
own ``gcc.ShiftReport``.
"""

from datetime import timedelta

from django.utils.translation import gettext_lazy as _

from dcp import rotation as dcp_rotation

ROTATION = dcp_rotation.ROTATION
SHIFT_HOURS = dcp_rotation.SHIFT_HOURS
shift_at = dcp_rotation.shift_at
shift_bounds = dcp_rotation.shift_bounds
grace_for = dcp_rotation.grace_for

SHIFT_CHOICES = [
    (1, _("أولى")),
    (2, _("ثانية")),
    (3, _("ثالثة")),
]
GROUP_CHOICES = [(group, group) for group in sorted(set(ROTATION))]


def current_shift(moment=None):
    """The shift the clock is in right now, as a plain dict."""
    return shift_at(moment)


def report_key(moment=None):
    """(date, shift_no, shift_group) for the shift at ``moment``."""
    shift = current_shift(moment)
    start = shift["start"]
    from django.utils import timezone

    return timezone.localtime(start).date(), shift["slot"], shift["group"]


def can_edit(user, report, moment=None):
    """Same window rule as DCP: managing roles always, others until the grace ends."""
    if getattr(user, "can_manage", False):
        return True, ""
    if report is None:
        return False, _("مفيش وردية.")
    deadline = deadline_for(user, report)
    if deadline is None:
        return True, ""
    moment = moment or timezone.now()
    if moment <= deadline:
        return True, ""
    return False, _("وقت التعديل خلص.")


def deadline_for(user, report):
    """The end of the edit window for this user on this report."""
    from django.utils import timezone

    if getattr(user, "can_manage", False):
        return None
    if report is None:
        return None
    start, end = shift_bounds(report.date, report.shift_no)
    grace = grace_for(user)
    if grace is None:
        return None
    return end + timedelta(minutes=grace)
