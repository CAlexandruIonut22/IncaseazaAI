import os
import secrets
import subprocess

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings

from .models import Company, User


@override_settings(DEMO_DATE="2027-03-10", LOCAL=False)
class BrowserTests(StaticLiveServerTestCase):
    def test_browser(self):
        password = secrets.token_urlsafe(24)
        for width in (1440, 390):
            User.objects.create_user(
                username=f"test{width}",
                company=Company.objects.create(name=f"Studio {width}"),
                manager=True,
                password=password,
            )
        subprocess.run(
            ["node", "browser/test.cjs", self.live_server_url],
            check=True,
            env={**os.environ, "TEST_PASS": password},
        )
