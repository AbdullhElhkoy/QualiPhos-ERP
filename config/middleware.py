"""لغة الواجهة: العربي هي الافتراضي، والتبديل بيتم من زرار اللغة بس.

Django الافتراضي بياخد لغة المتصفح (Accept-Language)، وده بيقلب الواجهة
لإنجليزي لأي حد متصفحه إنجليزي. هنا بنتجاهل لغة المتصفح: اللغة بتتحدد من
اختيار المستخدم (session/cookie)، وإلا العربي.
"""

import hmac

from django.conf import settings
from django.http import Http404
from django.middleware.locale import LocaleMiddleware
from django.utils import translation


class ArabicDefaultLocaleMiddleware(LocaleMiddleware):
    """نفس LocaleMiddleware، بس من غير Accept-Language."""

    def process_request(self, request):
        language = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME)
        if language not in dict(settings.LANGUAGES):
            language = settings.LANGUAGE_CODE
        translation.activate(language)
        request.LANGUAGE_CODE = translation.get_language()


class OriginSecretMiddleware:
    """الوكيل على Cloudflare هو الباب الوحيد للتطبيق.

    لما ORIGIN_SHARED_SECRET يتضبط، كل طلب لازم يجيب الهيدر اللي الوكيل
    بيحطه. الطلبات اللي جاية على الأصل على onrender من غير الهيدر بترجع 404،
    فأي قاعدة على الوكيل (حجب، تحديد معدل) ما ينفعش تتلف منها.

    فحص صحة Render بيفتح /login/ من غير الهيدر، فهو مسموح — بس GET/HEAD.
    الضبط فاضي = الميدلوير مابيعملش حاجة، فالتركيب بيتم على مرحلتين من غير
    ما الموقع يقع.
    """

    HEADER = "HTTP_X_ORIGIN_SECRET"
    SAFE_METHODS = ("GET", "HEAD", "OPTIONS")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        secret = (getattr(settings, "ORIGIN_SHARED_SECRET", "") or "").strip()
        if not secret:
            return self.get_response(request)
        given = (request.META.get(self.HEADER) or "").strip()
        if given and hmac.compare_digest(given, secret):
            return self.get_response(request)
        open_paths = tuple(getattr(settings, "ORIGIN_OPEN_PATHS", ()) or ())
        if request.method in self.SAFE_METHODS and request.path in open_paths:
            return self.get_response(request)
        raise Http404("الصفحة مش موجودة.")


class SecurityHeadersMiddleware:
    """هيدرز الحماية: سياسة المحتوى، ومنع التضمين، ومنع تخمين النوع."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        policy = (getattr(settings, "CONTENT_SECURITY_POLICY", "") or "").strip()
        if policy and "Content-Security-Policy" not in response:
            response["Content-Security-Policy"] = policy
        if "Permissions-Policy" not in response:
            response["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response
