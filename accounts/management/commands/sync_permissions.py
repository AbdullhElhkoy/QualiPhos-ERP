"""تسجيل الشاشات الجديدة في الصلاحيات: أي route مش في الخريطة بياخد صلاحية مقفولة."""

from django.core.management.base import BaseCommand

from accounts.permissions import auto_sections, ensure_auto_sections, unmapped_names


class Command(BaseCommand):
    help = "يعمل صلاحية مقفولة لكل شاشة جديدة مش مسجلة في خريطة الصلاحيات."

    def handle(self, *args, **options):
        names = unmapped_names()
        if not names:
            self.stdout.write("كل الشاشات مسجلة.")
            return
        added = ensure_auto_sections()
        for key, label in auto_sections():
            self.stdout.write(f"{key} — {label}")
        self.stdout.write(self.style.SUCCESS(f"اتضاف {len(added)} مفتاح مقفول."))
