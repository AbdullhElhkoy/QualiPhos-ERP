"""Loading and returning the same ton at the same moment: only one may win."""

import threading

from django.db import connection
from django.test import TransactionTestCase
from django.db import connection
from unittest import skipUnless
from django.urls import reverse

from accounts.models import User
from gcc import models


@skipUnless(connection.vendor == "postgresql", "row locks are PostgreSQL-only here")
class LoadingVersusReturnTests(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="gcc-race", password="Passw0rd!2026")
        self.user.is_superuser = True
        self.user.save()
        self.plant, _ = models.Plant.objects.update_or_create(
            code="GCC1", defaults={"name_ar": "كلوريد الكالسيوم المحبب 1", "is_active": True})
        client = self.client_class()
        client.force_login(self.user)
        client.post(reverse("gcc:shift", args=["GCC1"]))
        client.post(reverse("gcc:production", args=["GCC1"]), {
            "row_number": ["901"], "row_weight": ["1000"], "row_batch": [""]})
        client.post(reverse("gcc:delivery", args=["GCC1"]), {"bags": "901"})
        client.post(reverse("gcc:preparation", args=["GCC1"]), {"bag": "901"})

    def _hit(self, name, payload, results, barrier):
        from django.test import Client

        client = Client()
        client.force_login(self.user)
        barrier.wait()
        try:
            response = client.post(reverse(f"gcc:{name}", args=["GCC1"]), payload, follow=True)
            results[name] = response.status_code
        finally:
            connection.close()

    def test_one_wins(self):
        barrier = threading.Barrier(2)
        results = {}
        threads = [
            threading.Thread(target=self._hit, args=("loading", {"bags": "901"}, results, barrier)),
            threading.Thread(target=self._hit, args=("returns_store", {"bag": "901"}, results, barrier)),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)

        loaded = models.LoadingLine.objects.all_plants().count()
        returned = models.WarehouseReturn.objects.all_plants().count()
        self.assertEqual(loaded + returned, 1,
                         f"الاتنين عدّوا: loading={loaded} return={returned} results={results}")
