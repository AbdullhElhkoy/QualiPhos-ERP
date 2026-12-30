"""Settings for the screenshot baseline: same app, a real SQLite file.

The screenshot run starts its own server process (with the clock frozen) and
drives it with a browser, so it needs a database file instead of the in-memory
test database.  Nothing here changes the app.
"""

import os

os.environ.setdefault("DJANGO_DEBUG", "0")
# مفتاح للاختبار بس: الإعدادات بترفض تشتغل من غيره بره وضع التطوير.
os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-key-not-used-anywhere")

from config.settings import *  # noqa: F401,F403,E402

# DEBUG stays on for the screenshot server only: runserver serves static files
# from the app when DEBUG is on, and without them every page renders unstyled.
DEBUG = True
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
ALLOWED_HOSTS = ["*"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("QP_VISUAL_DB", "/tmp/qp-visual/db.sqlite3"),
    }
}
