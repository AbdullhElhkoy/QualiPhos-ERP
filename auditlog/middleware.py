"""ميدلوير علامة كلمة السر: بيمنع الحساب من أي شاشة لحد ما يغيّر كلمة سره.

مطفي افتراضيًا بمتغير DJANGO_FORCE_PASSWORD_CHANGE. لما يتفتح، الحساب بيتحوّل
على /account/password/ وبس، وباقي الشاشات بتستنى.
"""

from django.conf import settings
from django.shortcuts import redirect

from auditlog import services

# الشاشات اللي لازم تفضل مفتوحة وهو مطلوب منه يغيّر كلمة السر.
OPEN_NAMES = {
    "own_password", "logout", "login", "setup",
    "pwa_manifest", "pwa_service_worker", "pwa_assetlinks", "set_language",
}


class PasswordChangeMiddleware:
    """process_view مش __call__: الـresolver_match بيبقى متظبط ساعتها."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if not getattr(settings, "FORCE_PASSWORD_CHANGE", False):
            return None
        user = getattr(request, "user", None)
        if user is None or not getattr(user, "is_authenticated", False):
            return None
        match = request.resolver_match
        name = (match.url_name if match is not None else "") or ""
        if name in OPEN_NAMES:
            return None
        static_url = settings.STATIC_URL or "/static/"
        if request.path.startswith(static_url):
            return None
        if services.is_change_required(user):
            return redirect("accounts:own_password")
        return None
