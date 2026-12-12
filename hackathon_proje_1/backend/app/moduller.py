"""Kişi 2 ve Kişi 3'ün modüllerini bağlar; yoksa sahte sürümleri kullanır.

Beklenen dosyalar (proje kökünde):
  nlp/aciliyet.py   -> aciliyet(aciklama, yolo_sinif) -> dict
  gis/kumeleme.py   -> kaydet_ve_kumele(ihbar) -> dict
                       kumeleri_listele(birim=None) -> list[dict]
                       kume_getir(kume_id) -> dict | None
"""
import logging
import sys

from . import ayarlar, sahte

log = logging.getLogger("moduller")
sys.path.insert(0, str(ayarlar.KOK))

try:
    from nlp.aciliyet import aciliyet  # type: ignore
    ACILIYET_KAYNAK = "nlp/aciliyet.py"
except ImportError:
    aciliyet = sahte.aciliyet
    ACILIYET_KAYNAK = "sahte"

try:
    from gis.kumeleme import kaydet_ve_kumele, kume_getir, kumeleri_listele  # type: ignore
    GIS_KAYNAK = "gis/kumeleme.py"
except ImportError:
    kaydet_ve_kumele, kumeleri_listele, kume_getir = (
        sahte.kaydet_ve_kumele, sahte.kumeleri_listele, sahte.kume_getir)
    GIS_KAYNAK = "sahte"

log.info("Aciliyet: %s | GIS: %s", ACILIYET_KAYNAK, GIS_KAYNAK)
