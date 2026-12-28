"""رسالة كلمة السر القصيرة بالعربي مش إنجليزي (Django 5.2 غيّر نصها)."""

from django.test import SimpleTestCase

from accounts.views import _check_password


class PasswordMessageTests(SimpleTestCase):
    def test_the_short_password_message_is_arabic(self):
        text = _check_password("1234567")
        self.assertIn("كلمة المرور هذه قصيرة جدا. يجب أن تتكون من 8 حروف على الأقل.", text)
        self.assertNotIn("This password is too short", text)
