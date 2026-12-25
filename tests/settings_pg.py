"""Test settings on PostgreSQL: the SQLite test settings with another engine.

The refactor has to pass on both engines.  Everything else - frozen clock, fast
password hasher, no TLS redirect - comes from ``settings_test`` unchanged.
"""

from tests.settings_test import *  # noqa: F401,F403

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "qualiphos",
        "USER": "postgres",
        "PASSWORD": "",
        "HOST": "127.0.0.1",
        "PORT": "5433",
    }
}
