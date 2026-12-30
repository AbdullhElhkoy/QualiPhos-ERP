"""إعدادات QualiPhos ERP — تطبيق مستقل.

مفيش أي اعتماد على مشروع الـERP: قاعدة بيانات لوحدها، مستخدمين لوحدهم،
وملفات التصميم جوه التطبيق نفسه.
"""

import os
from pathlib import Path
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent.parent


def _env(name, default=""):
    return os.environ.get(name, default).strip()


DEBUG = _env("DJANGO_DEBUG", "0") == "1"

# المفتاح من البيئة. مفيش قيمة احتياطية بره وضع التطوير: التطبيق بيقف بدل
# ما يشتغل بمفتاح معروف حد يعمله جلسات مزوّرة. قبل كده كان بيقف بس لو
# DATABASE_URL موجود، فمتغير ناقص على السيرفر كان بيفتحه بمفتاح معروف.
SECRET_KEY = _env("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("DJANGO_SECRET_KEY is missing")
    SECRET_KEY = "dev-only-insecure-key-change-me"

# نفس فكرة المفتاح: قايمة مضبوطة افتراضيًا، مش "*".
_DEFAULT_HOSTS = ",".join((
    "dcp-evergrow.onrender.com",
    "qualiphos-erp.onrender.com",
    "qualiphos-proxy.abdullhelkholy149.workers.dev",
    "localhost",
    "127.0.0.1",
    "[::1]",
))
ALLOWED_HOSTS = [h for h in _env("DJANGO_ALLOWED_HOSTS", _DEFAULT_HOSTS).split(",") if h]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
    "dcp",
    "gcc",
    "pa",
    "portal",
    "auditlog",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # الباب: لو ORIGIN_SHARED_SECRET مضبوط، أي طلب من غير هيدر الوكيل بيرجع 404.
    "config.middleware.OriginSecretMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "config.middleware.ArabicDefaultLocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "config.middleware.SecurityHeadersMiddleware",
    "auditlog.middleware.PasswordChangeMiddleware",
    "gcc.middleware.PlantMiddleware",
    "accounts.permissions.PermissionMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "dcp.context_processors.theme",
                "dcp.context_processors.sales_notices",
                "dcp.context_processors.chat_unread",
                "dcp.context_processors.nav",
                "dcp.context.ui_language",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


def _database():
    url = _env("DATABASE_URL")
    if not url:
        return {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": str(BASE_DIR / "local.sqlite3"),
        }
    parsed = urlparse(url)
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(parsed.path.lstrip("/")),
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "",
        "PORT": str(parsed.port or ""),
        "OPTIONS": {"sslmode": "require"} if "sslmode=require" in url else {},
        "CONN_MAX_AGE": 60,
    }


DATABASES = {"default": _database()}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ar"

LANGUAGES = [
    ("ar", "العربية"),
    ("en", "English"),
]

LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "Africa/Cairo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"

CSRF_TRUSTED_ORIGINS = [
    origin for origin in _env("DJANGO_CSRF_TRUSTED_ORIGINS").split(",") if origin
]
# الرابط اللي التطبيق شغال عليه، حتى لو المتغير مش مضبوط على السيرفر.
for _origin in (
    "https://dcp-evergrow.onrender.com",
    "https://qualiphos-erp.onrender.com",
    # الوكيل على Cloudflare Workers — بيوصل للبرنامج من شبكات بتحجب onrender.com
    "https://qualiphos-proxy.abdullhelkholy149.workers.dev",
):
    if _origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(_origin)

# صفحة عربي مفهومة بدل صفحة CSRF الجافة
CSRF_FAILURE_VIEW = "dcp.errors.csrf_failure"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SAMESITE = "Lax"

# Render بيقفل TLS قبله، فبنثق في الهيدر
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = _env("DJANGO_SECURE_SSL_REDIRECT", "1") == "1"
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False
    SECURE_HSTS_PRELOAD = False

SESSION_COOKIE_AGE = 60 * 60 * 12
SESSION_EXPIRE_AT_BROWSER_CLOSE = False

# --- الأمان -------------------------------------------------------------------

# سياسة المحتوى: بتمنع السكربتات من بره، وتمنع الصفحة إنها تتحط في إطار.
# الـ'inline' لازمة لأن الشاشات فيها سكربت وستايل جوه الصفحة نفسها.
CONTENT_SECURITY_POLICY = _env("DJANGO_CSP", (
    "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; "
    "form-action 'self'; img-src 'self' data: blob:; font-src 'self' data:; "
    "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
    "connect-src 'self'; manifest-src 'self'; worker-src 'self'"
))

# سر مشترك بين الوكيل على Cloudflare والتطبيق. فاضي = مقفول (مفيش فحص)،
# ولما يتضبط في الاتنين، الأصل على onrender ما يبقاش باب تاني.
ORIGIN_SHARED_SECRET = _env("ORIGIN_SHARED_SECRET")
# فحص صحة Render بيمر على /login/ من غير الهيدر، فهو مسموح بـGET/HEAD بس.
ORIGIN_OPEN_PATHS = ("/login/",)

# عدّاد الدخول: ٥ محاولات غلط، وبعدها قفل ١٥ دقيقة بيفتح لوحده.
LOGIN_MAX_FAILURES = int(_env("LOGIN_MAX_FAILURES", "5"))
LOGIN_LOCK_MINUTES = int(_env("LOGIN_LOCK_MINUTES", "15"))
LOGIN_WINDOW_MINUTES = int(_env("LOGIN_WINDOW_MINUTES", "15"))

# علامة «لازم تغيّر كلمة السر» بعد ما الأدمن يعملها. مطفية افتراضيًا: لو
# اتفتحت، كل حساب جديد أو متصفّر كلمة سره بيتحول على شاشة كلمة السر أول دخول.
FORCE_PASSWORD_CHANGE = _env("DJANGO_FORCE_PASSWORD_CHANGE", "0") == "1"
