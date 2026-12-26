"""POST flows: every write route, submitted for real, with the database compared.

Each scenario runs in its own test (so each starts from the same fixture data)
and records: the role that submitted, the response chain, the user-facing
messages, the full HTML (CSRF normalised) and a row-level diff of every app
table against the pristine fixture state.
"""

from django.contrib.messages import get_messages
from django.db import connection
from django.test import TestCase

from tests.fixtures_data import build_fixtures
from tests.forms import payload, pick_form
from tests.post_scenarios import REPLAY_ROLES, all_scenarios
from tests.support import (
    client_for,
    diff_dumps,
    dump_db,
    frozen_time,
    normalize_text,
    reset_sequences,
    seed_random,
    store_or_compare,
)

import hashlib
import os


# The sales lists run SalesNotification.objects.filter(kind=...) with no
# order_by, so on PostgreSQL the row order follows whatever the database
# returns and a full run shows a different order than an isolated one.  That is
# a pre-existing bug (REFACTOR_NOTES.md section 10) and it is not fixed here, so
# PostgreSQL keeps its own POST goldens, recorded from the pre-split code.  The
# comparison stays byte-exact; only the reference differs per engine.
GOLDEN_PREFIX = os.environ.get("QP_POST_GOLDEN") or (
    "post_pg" if connection.vendor == "postgresql" else "post"
)


class PostFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with frozen_time():
            seed_random()
            cls.fx = build_fixtures()
        cls.baseline = dump_db()

    def setUp(self):
        # Ids written by a scenario have to come out the same in every test:
        # PostgreSQL sequences are not rolled back with the transaction, SQLite
        # ones are, so without this the second test in the class writes ids the
        # first one already used up.
        reset_sequences()

    # -- helpers ---------------------------------------------------------
    def _client(self, role, language="ar"):
        user = None if role in (None, "anon") else self.fx["users"][role]
        return client_for(user, language=language)

    def _snapshot(self, scenario, role, response, mode):
        body = response.content.decode("utf-8", "replace")
        normalised = normalize_text(body)
        return {
            "scenario": scenario.key,
            "path": scenario.path,
            "mode": mode,
            "role": role,
            "status": response.status_code,
            "redirect_chain": [
                normalize_text(str(item[0])) for item in getattr(response, "redirect_chain", [])
            ],
            "messages": [str(message) for message in get_messages(response.wsgi_request)],
            "html_sha256": hashlib.sha256(normalised.encode("utf-8")).hexdigest(),
            "body": normalised,
            "db": diff_dumps(self.baseline, dump_db()),
        }

    def _run(self, scenario):
        with frozen_time():
            seed_random()
            if scenario.mode == "data":
                client = self._client(scenario.role)
                response = client.post(scenario.path, scenario.data or {}, follow=True)
                snapshot = self._snapshot(scenario, scenario.role, response, "data")
            elif scenario.mode == "steps":
                client = self._client(scenario.role)
                trail = []
                response = None
                for step in scenario.steps:
                    if step[0] == "get":
                        response = client.get(step[1])
                    else:
                        response = client.post(step[1], step[2], follow=True)
                    trail.append({"step": step[0], "path": step[1], "status": response.status_code})
                snapshot = self._snapshot(scenario, scenario.role, response, "steps")
                snapshot["trail"] = trail
            elif scenario.mode == "empty":
                client = self._client(scenario.role)
                response = client.post(scenario.path, {}, follow=True)
                snapshot = self._snapshot(scenario, scenario.role, response, "empty")
            else:
                snapshot = self._replay(scenario)
        store_or_compare(f"{GOLDEN_PREFIX}/{scenario.key}", snapshot)

    def _replay(self, scenario):
        """Submit the form the page renders, filled with what is already on it."""
        for role in REPLAY_ROLES:
            client = self._client(role)
            page = client.get(scenario.path)
            if page.status_code != 200:
                continue
            form = pick_form(page.content.decode("utf-8", "replace"), scenario.path)
            if form is None:
                continue
            data = payload(form)
            client = self._client(role)
            response = client.post(form["action"] or scenario.path, data, follow=True)
            return self._snapshot(scenario, role, response, "replay")
        return {
            "scenario": scenario.key,
            "path": scenario.path,
            "mode": "replay",
            "role": None,
            "status": None,
            "redirect_chain": [],
            "messages": [],
            "html_sha256": None,
            "body": "",
            "db": {},
            "note": "no role could open a POST form on this page",
        }


def _make_test(scenario):
    def test(self):
        self._run(scenario)

    test.__doc__ = f"{scenario.mode} {scenario.path} ({scenario.key})"
    return test


for _scenario in all_scenarios():
    setattr(PostFlowTests, f"test_{_scenario.key}", _make_test(_scenario))
