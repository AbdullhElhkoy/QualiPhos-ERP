"""Test settings: the real settings, minus the bits that need a live deploy.

``config/settings.py`` is on the refactor's never-touch list, so this module
imports it unchanged and only relaxes what a local test run cannot provide
(TLS redirect and secure-only cookies), plus a fast password hasher.  The
database stays SQLite; ``DATABASE_URL`` is never read here.
"""

import os

os.environ.setdefault("DJANGO_DEBUG", "0")
# مفتاح للاختبار بس: الإعدادات بترفض تشتغل من غيره بره وضع التطوير.
os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-key-not-used-anywhere")

from config.settings import *  # noqa: F401,F403,E402

DEBUG = False
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
ALLOWED_HOSTS = ["*"]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": str(BASE_DIR / "test-local.sqlite3"),  # noqa: F405
        "TEST": {"NAME": ":memory:"},
    }
}
