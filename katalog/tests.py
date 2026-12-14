from datetime import date, timedelta
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, SimpleTestCase

from katalog.models import Jenis, Kendaraan, Merek
from katalog.spk_saw import hitung_saw, normalisasi_bobot
from katalog.views import rekomendasi


class SpkSawTests(SimpleTestCase):
    def _buat_unit(self, pk, judul, harga, kilometer, tahun, sisa_hari_pajak):
        hari_ini = date(2026, 12, 14)
        pajak = None if sisa_hari_pajak is None else hari_ini + timedelta(days=sisa_hari_pajak)
        merek = Merek(id=1, nama="Honda", jenis=Jenis.MOTOR)
        return Kendaraan(
            id=pk,
            judul=judul,
            slug=f"unit-{pk}",
            jenis=Jenis.MOTOR,
            merek=merek,
            tahun=tahun,
            harga=harga,
            kilometer=kilometer,
            pajak_sampai=pajak,
            status=Kendaraan.Status.TERSEDIA,
        )

    def test_normalisasi_bobot_menghasilkan_total_satu(self):
        _, normal = normalisasi_bobot({"harga": 2, "kilometer": 2, "tahun": 4, "pajak": 2})
        self.assertAlmostEqual(sum(normal.values()), 1.0, places=6)
        self.assertAlmostEqual(normal["tahun"], 0.4, places=6)

    def test_normalisasi_bobot_nol_fallback_ke_default(self):
        _, normal = normalisasi_bobot({"harga": 0, "kilometer": 0, "tahun": 0, "pajak": 0})
        self.assertAlmostEqual(normal["harga"], 0.35, places=6)

    def test_hitung_saw_ranking_dan_matriks(self):
        hari_ini = date(2026, 12, 14)
        a = self._buat_unit(1, "Unit Murah KM Rendah", harga=10_000_000, kilometer=10_000, tahun=2022, sisa_hari_pajak=300)
        b = self._buat_unit(2, "Unit Mahal KM Tinggi", harga=20_000_000, kilometer=40_000, tahun=2018, sisa_hari_pajak=150)

        hasil_saw = hitung_saw(
            [b, a],
            bobot_input={"harga": 40, "kilometer": 30, "tahun": 20, "pajak": 10},
            hari_ini=hari_ini,
        )
        hasil = hasil_saw["hasil"]
        self.assertEqual(len(hasil), 2)
        self.assertEqual(hasil[0]["kendaraan"].judul, "Unit Murah KM Rendah")
        self.assertEqual(hasil[0]["peringkat"], 1)
        self.assertAlmostEqual(hasil[0]["skor"], 1.0, places=4)
        self.assertEqual(hasil[1]["peringkat"], 2)
        # Skor B = 0.4*(10/20) + 0.3*(10/40) + 0.2*(2018/2022) + 0.1*(150/300)
        harapan_b = 0.4 * 0.5 + 0.3 * 0.25 + 0.2 * (2018 / 2022) + 0.1 * 0.5
        self.assertAlmostEqual(hasil[1]["skor"], round(harapan_b, 4), places=4)

    def test_hitung_saw_aman_saat_kosong_atau_pajak_kosong(self):
        kosong = hitung_saw([])
        self.assertEqual(kosong["hasil"], [])

        hari_ini = date(2026, 12, 14)
        u1 = self._buat_unit(1, "Unit Pajak Kosong", harga=15_000_000, kilometer=0, tahun=2020, sisa_hari_pajak=None)
        u2 = self._buat_unit(2, "Unit Pajak Mati", harga=15_000_000, kilometer=20_000, tahun=2020, sisa_hari_pajak=-10)
        res = hitung_saw([u1, u2], hari_ini=hari_ini)
        self.assertEqual(len(res["hasil"]), 2)
        self.assertEqual(res["hasil"][0]["kendaraan"].id, 1)

    @patch("katalog.views.Kendaraan.objects")
    def test_view_rekomendasi_merender_template_dan_hasil(self, mock_objects):
        u1 = self._buat_unit(1, "Honda Vario 125", harga=14_500_000, kilometer=28_000, tahun=2020, sisa_hari_pajak=200)
        u2 = self._buat_unit(2, "Yamaha NMAX 155", harga=21_000_000, kilometer=35_000, tahun=2019, sisa_hari_pajak=100)

        qs = MagicMock()
        qs.filter.return_value = qs
        qs.order_by.return_value = [u1, u2]
        mock_objects.select_related.return_value.filter.return_value = qs

        req = RequestFactory().get("/rekomendasi/", {"jenis": "motor", "preset": "hemat"})
        req.user = AnonymousUser()
        resp = rekomendasi(req)

        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        self.assertIn("Honda Vario 125", html)
        self.assertIn("Matriks Ternormalisasi", html)
