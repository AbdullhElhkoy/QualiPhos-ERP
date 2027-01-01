"""The scenario list and the live URLconf must agree in both directions."""

from django.test import SimpleTestCase
from django.urls import Resolver404, get_resolver, resolve
from django.urls.resolvers import URLPattern, URLResolver

from tests.scenarios import GET_PATHS


def url_names():
    names = []

    def walk(resolver, namespace=""):
        for pattern in resolver.url_patterns:
            if isinstance(pattern, URLResolver):
                inner = pattern.namespace or ""
                walk(pattern, f"{namespace}:{inner}" if namespace and inner else (inner or namespace))
            elif isinstance(pattern, URLPattern) and pattern.name:
                names.append(f"{namespace}:{pattern.name}" if namespace else pattern.name)

    walk(get_resolver())
    return set(names)


class UrlListTests(SimpleTestCase):
    def test_every_scenario_path_resolves(self):
        missing = []
        for key, path in GET_PATHS:
            try:
                resolve(path.split("?")[0])
            except Resolver404:
                missing.append(f"{key} -> {path}")
        self.assertEqual(missing, [], "scenario paths that do not resolve")

    def test_every_named_url_has_a_scenario(self):
        """Every named route is exercised by at least one scenario path."""
        covered = set()
        for _key, path in GET_PATHS:
            match = resolve(path.split("?")[0])
            if match.namespace:
                covered.add(f"{match.namespace}:{match.url_name}")
            else:
                covered.add(match.url_name)
        # POST-only routes; covered by test_post_flows.py instead.
        post_only = {
            "dcp:preparation_delete",
            "set_language",
            "dcp:sales_notices_seen",
            "dcp:sales_notice_open",
            "portal:backup_download",
            "portal:backup_excel",
            "pa:pa_row_save",
            "pa:pa_row_extra",
            "pa:pa_commit",
            "pa:pa_load",
        }
        # ``dcp:home`` still exists in dcp/urls.py and still reverses to "/",
        # but "/" is the plant chooser now, so no scenario path reaches it.
        # Exempt until the user decides whether dcp:home moves to /dcp/.
        unreachable = {"dcp:home"}
        # GCC is a separate app with its own tests (gcc/tests); its pages are
        # not part of the DCP scenario matrix.
        missing = sorted(
            name for name in (url_names() - covered - post_only - unreachable)
            if not name.startswith("gcc:")
        )
        self.assertEqual(missing, [], "named URLs with no GET scenario")
