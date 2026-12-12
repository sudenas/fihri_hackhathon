"""cukur_karar.py karar kuralı testleri (model gerektirmez)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from cukur_karar import (  # noqa: E402
    ANINDA_BILDIRIM, BIRIM, CLASSES, R_DERIN, R_ORTA, SIDDET, TALIMAT, alan_sinifi, karar,
)

W, H = 1000, 1000  # alan oranı = kutu alanı / 1e6


def kutu(oran):
    """Verilen alan oranında kare kutu (xyxy)."""
    k = (oran * W * H) ** 0.5
    return [0.0, 0.0, k, k]


@pytest.mark.parametrize("oran,beklenen", [
    (0.0, 0), (R_ORTA - 1e-6, 0), (R_ORTA, 1), (R_DERIN - 1e-6, 1), (R_DERIN, 2), (0.9, 2),
])
def test_alan_sinifi_esikler(oran, beklenen):
    assert alan_sinifi(oran) == beklenen


def test_her_sinifin_birimi_ve_puani_var():
    for c in CLASSES:
        assert c in BIRIM and c in SIDDET
        assert 0 <= SIDDET[c] <= 40
    for c in CLASSES[:3]:
        assert c in TALIMAT
    assert ANINDA_BILDIRIM <= set(CLASSES)


def test_uyumlu_cukur():
    d = karar(1, 0.8, kutu(0.02), W, H)
    assert d["sinif"] == "cukur_orta"
    assert d["dogrulama"] == "uyumlu"
    assert d["tadilat_talimati"] == TALIMAT["cukur_orta"]


def test_alan_daha_agirsa_yukseltilir():
    d = karar(0, 0.8, kutu(0.10), W, H)
    assert d["sinif"] == "cukur_derin_cokme"
    assert d["dogrulama"].startswith("uyumsuz")
    assert d["aninda_bildirim"] is True
    assert d["hasar_siddeti_puani"] == SIDDET["cukur_derin_cokme"]


def test_alan_daha_hafifse_model_korunur():
    d = karar(2, 0.8, kutu(0.001), W, H)
    assert d["sinif"] == "cukur_derin_cokme"
    assert d["dogrulama"].startswith("uyumsuz")


@pytest.mark.parametrize("sid", [3, 4, 5])
def test_cukur_disi_siniflar(sid):
    d = karar(sid, 0.5, kutu(0.5), W, H)
    ad = CLASSES[sid]
    assert d["sinif"] == ad
    assert "tadilat_talimati" not in d and "dogrulama" not in d
    assert d["birim"] == BIRIM[ad]
    assert d["aninda_bildirim"] == (ad in ANINDA_BILDIRIM)


def test_bozuk_kutu_negatif_alan_vermez():
    d = karar(0, 0.5, [10, 10, 5, 5], W, H)
    assert d["alan_orani"] == 0.0
