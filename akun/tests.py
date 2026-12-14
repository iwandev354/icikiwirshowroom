from django.conf import settings
from django.contrib.auth.models import User
from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse

from akun.views import MasukAdmin, MasukPembeli, daftar


class LoginRedirectTests(SimpleTestCase):
    def test_login_redirect_url_ke_beranda(self):
        self.assertEqual(settings.LOGIN_REDIRECT_URL, "katalog:beranda")

    def test_masuk_pembeli_dan_admin_default_ke_beranda(self):
        rf = RequestFactory()
        for view_cls in (MasukPembeli, MasukAdmin):
            view = view_cls()
            view.request = rf.get("/masuk/")
            self.assertEqual(view.get_success_url(), reverse("katalog:beranda"))

    def test_daftar_authenticated_redirect_ke_beranda(self):
        req = RequestFactory().get("/daftar/")
        req.user = User(username="pembeli_test")
        resp = daftar(req)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse("katalog:beranda"))
