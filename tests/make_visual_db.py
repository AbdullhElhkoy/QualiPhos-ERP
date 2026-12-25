"""Create the screenshot database: migrations plus the frozen fixture data."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tests.settings_visual")

import django  # noqa: E402

django.setup()

from django.core.management import call_command  # noqa: E402

from tests.fixtures_data import build_fixtures  # noqa: E402
from tests.support import frozen_time  # noqa: E402

if __name__ == "__main__":
    call_command("migrate", verbosity=0, interactive=False)
    with frozen_time():
        build_fixtures()
    print("visual database ready")
