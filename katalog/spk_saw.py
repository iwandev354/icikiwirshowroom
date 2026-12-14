"""Perhitungan Sistem Pengambilan Keputusan (SPK) metode SAW (Simple Additive Weighting)."""

from dataclasses import dataclass

from django.utils import timezone


@dataclass(frozen=True)
class KriteriaSAW:
    kode: str
    key: str
    nama: str
    tipe: str  # "cost" atau "benefit"
    bobot_default: float
    satuan: str


KRITERIA_SAW = (
    KriteriaSAW("C1", "harga", "Harga", "cost", 35.0, "Rp"),
    KriteriaSAW("C2", "kilometer", "Jarak Tempuh", "cost", 25.0, "km"),
    KriteriaSAW("C3", "tahun", "Tahun", "benefit", 25.0, "thn"),
    KriteriaSAW("C4", "pajak", "Sisa Pajak", "benefit", 15.0, "hari"),
)

PRESET_BOBOT = {
    "seimbang": {
        "label": "Seimbang (Default)",
        "bobot": {"harga": 35, "kilometer": 25, "tahun": 25, "pajak": 15},
    },
    "hemat": {
        "label": "Hemat Budget",
        "bobot": {"harga": 55, "kilometer": 20, "tahun": 15, "pajak": 10},
    },
    "kualitas": {
        "label": "Tahun Muda & KM Rendah",
        "bobot": {"harga": 15, "kilometer": 40, "tahun": 35, "pajak": 10},
    },
}


def normalisasi_bobot(bobot_input=None):
    """Normalisasi bobot kriteria sehingga totalnya = 1.0."""
    mentah = {}
    for k in KRITERIA_SAW:
        nilai = None if bobot_input is None else bobot_input.get(k.key)
        try:
            angka = float(nilai)
        except (TypeError, ValueError):
            angka = k.bobot_default
        mentah[k.key] = max(0.0, angka)

    total = sum(mentah.values())
    if total <= 0:
        mentah = {k.key: k.bobot_default for k in KRITERIA_SAW}
        total = sum(mentah.values())

    normal = {key: val / total for key, val in mentah.items()}
    return mentah, normal


def _sisa_hari_pajak(kendaraan, hari_ini):
    if not kendaraan.pajak_sampai:
        return 0
    return max((kendaraan.pajak_sampai - hari_ini).days, 0)


def _nilai_kriteria(kendaraan, hari_ini):
    return {
        "harga": int(kendaraan.harga),
        "kilometer": int(kendaraan.kilometer),
        "tahun": int(kendaraan.tahun),
        "pajak": _sisa_hari_pajak(kendaraan, hari_ini),
    }


def _format_nilai(key, nilai, kendaraan):
    if key == "harga":
        return kendaraan.harga_rp
    if key == "kilometer":
        return kendaraan.kilometer_fmt
    if key == "tahun":
        return str(nilai)
    if key == "pajak":
        if not kendaraan.pajak_sampai:
            return "Belum diisi (0 hr)"
        return f"{nilai} hari" if nilai > 0 else "Mati (0 hr)"
    return str(nilai)


def _normalisasi_sel(nilai, ekstrem, tipe, semua_nilai):
    """Hitung nilai ternormalisasi r_ij untuk satu sel matriks."""
    if tipe == "benefit":
        return (nilai / ekstrem) if ekstrem > 0 else 0.0

    # Kriteria cost: min(x) / x_ij. Jika ada nilai 0 (misal km = 0), beri floor 1 agar tidak dibagi 0.
    if ekstrem <= 0:
        min_positif = min(max(v, 1) for v in semua_nilai)
        return min_positif / max(nilai, 1)
    return ekstrem / nilai


def hitung_saw(kendaraan_list, bobot_input=None, hari_ini=None):
    """Jalankan perhitungan SAW pada daftar kendaraan dan kembalikan ranking beserta matriksnya."""
    alternatif = list(kendaraan_list)
    hari_ini = hari_ini or timezone.localdate()
    bobot_mentah, bobot_normal = normalisasi_bobot(bobot_input)

    if not alternatif:
        info_kriteria = [
            {
                "kode": k.kode,
                "key": k.key,
                "nama": k.nama,
                "tipe": k.tipe,
                "tipe_label": "Cost" if k.tipe == "cost" else "Benefit",
                "bobot_input": round(bobot_mentah[k.key], 2),
                "bobot_normal": round(bobot_normal[k.key], 4),
                "bobot_persen": round(bobot_normal[k.key] * 100, 1),
                "ekstrem": None,
            }
            for k in KRITERIA_SAW
        ]
        return {"kriteria": info_kriteria, "hasil": [], "total_bobot_input": round(sum(bobot_mentah.values()), 2)}

    matriks_x = [_nilai_kriteria(k, hari_ini) for k in alternatif]

    ekstrem_per_kriteria = {}
    semua_per_kriteria = {}
    for k in KRITERIA_SAW:
        kolom = [baris[k.key] for baris in matriks_x]
        semua_per_kriteria[k.key] = kolom
        ekstrem_per_kriteria[k.key] = min(kolom) if k.tipe == "cost" else max(kolom)

    info_kriteria = [
        {
            "kode": k.kode,
            "key": k.key,
            "nama": k.nama,
            "tipe": k.tipe,
            "tipe_label": "Cost" if k.tipe == "cost" else "Benefit",
            "bobot_input": round(bobot_mentah[k.key], 2),
            "bobot_normal": round(bobot_normal[k.key], 4),
            "bobot_persen": round(bobot_normal[k.key] * 100, 1),
            "ekstrem": ekstrem_per_kriteria[k.key],
        }
        for k in KRITERIA_SAW
    ]

    hasil = []
    for kendaraan, nilai_x in zip(alternatif, matriks_x):
        sel_asli = []
        sel_normal = []
        skor_total = 0.0

        for k in KRITERIA_SAW:
            x_ij = nilai_x[k.key]
            r_ij = _normalisasi_sel(x_ij, ekstrem_per_kriteria[k.key], k.tipe, semua_per_kriteria[k.key])
            w_j = bobot_normal[k.key]
            skor_total += w_j * r_ij

            sel_asli.append({"key": k.key, "angka": x_ij, "teks": _format_nilai(k.key, x_ij, kendaraan)})
            sel_normal.append({"key": k.key, "nilai": round(r_ij, 4), "kontribusi": round(w_j * r_ij, 4)})

        hasil.append(
            {
                "kendaraan": kendaraan,
                "sel_asli": sel_asli,
                "sel_normal": sel_normal,
                "skor": round(skor_total, 4),
                "persen_skor": round(skor_total * 100, 1),
            }
        )

    hasil.sort(key=lambda item: (-item["skor"], -item["kendaraan"].tahun, item["kendaraan"].harga, item["kendaraan"].id))
    for idx, item in enumerate(hasil, start=1):
        item["peringkat"] = idx

    return {
        "kriteria": info_kriteria,
        "hasil": hasil,
        "total_bobot_input": round(sum(bobot_mentah.values()), 2),
    }
