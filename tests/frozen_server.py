"""Run the dev server with the clock frozen at the fixture instant.

The screenshot run needs a server whose "now" never moves, otherwise every
page that prints a time or a shift would differ between runs.  Freezing happens
in this process, so the whole Django app (views, templates, reports) sees the
same instant as the test fixtures.
"""

import os
import sys

import time_machine

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tests.settings_visual")

from tests.support import FROZEN_NOW  # noqa: E402

if __name__ == "__main__":
    port = sys.argv[1] if len(sys.argv) > 1 else "8811"
    with time_machine.travel(FROZEN_NOW, tick=False):
        from django.core.management import execute_from_command_line

        execute_from_command_line([
            "manage.py", "runserver", f"127.0.0.1:{port}", "--noreload",
        ])
