"""آخر الحركات الأمنية على الشاشة: نسخ احتياطية، وحسابات، وأقفال دخول."""

from django.core.management.base import BaseCommand
from django.utils import timezone

from auditlog.models import AuditEvent, LoginAttempt


class Command(BaseCommand):
    help = "يعرض آخر الحركات الأمنية ومحاولات الدخول المقفولة."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=30)

    def handle(self, *args, **options):
        limit = options["limit"]
        self.stdout.write(self.style.MIGRATE_HEADING("آخر الحركات"))
        for event in AuditEvent.objects.order_by("-created_at", "-pk")[:limit]:
            when = timezone.localtime(event.created_at).strftime("%Y-%m-%d %H:%M")
            self.stdout.write(
                f"{when}  {event.get_kind_display():<16}  "
                f"{event.actor_label or '—':<20}  {event.ip or '—':<16}  {event.detail}"
            )
        locked = LoginAttempt.objects.exclude(locked_until=None).filter(
            locked_until__gt=timezone.now()
        )
        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING(f"مقفول دلوقتي: {locked.count()}"))
        for row in locked:
            self.stdout.write(f"  {row.key}  لحد {timezone.localtime(row.locked_until):%H:%M}")
