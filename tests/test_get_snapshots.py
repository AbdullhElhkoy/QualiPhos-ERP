"""GET snapshots: every route, for every role, language and theme.

The golden records status code, redirect target, content type, cookie names and
the full body with the CSRF token normalised out.  Bodies of the two reference
roles are also kept as readable ``.html`` files so a failure shows a diff.
"""

from django.test import TestCase

from tests.fixtures_data import build_fixtures
from tests.scenarios import GET_PATHS, HTML_GOLDEN_ROLES, ROLE_MATRIX
from tests.support import (
    client_for,
    frozen_time,
    response_snapshot,
    seed_random,
    store_or_compare,
)


class GetSnapshotTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()

    def _get(self, user, path, language, theme):
        client = client_for(user, language=language, theme=theme)
        response = client.get(path)
        return response_snapshot(response)

    def test_get_matrix(self):
        server_errors = []
        for role, language, theme in ROLE_MATRIX:
            user = None if role == "anon" else self.fx["users"][role]
            recorded = {}
            for key, path in GET_PATHS:
                with frozen_time():
                    seed_random()
                    snapshot = self._get(user, path, language, theme)
                body = snapshot.pop("body", None)
                if (role, language, theme) in HTML_GOLDEN_ROLES and body is not None:
                    store_or_compare(
                        f"get/html/{role}_{language}_{theme}/{key}", body + "\n", ".html"
                    )
                recorded[key] = snapshot
                if snapshot["status"] >= 500:
                    server_errors.append(f"{role}/{language}/{theme} {key}")
            store_or_compare(f"get/{role}_{language}_{theme}", recorded)
        # The 500s are part of the recorded baseline (see REFACTOR_NOTES.md);
        # this list makes a *new* one fail loudly.
        store_or_compare("get/known_server_errors", sorted(server_errors))
