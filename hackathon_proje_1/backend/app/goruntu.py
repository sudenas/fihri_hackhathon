"""analiz_goruntu(foto) -> sözleşmedeki JSON (Kişi 1).

YOLO11s (best.pt) tespit eder -> scripts/cukur_karar.py tadilat/birim/şiddet ekler
-> çukurlar için derinlik.py göreli derinlik + malzeme ekler.
"""
import sys
import threading

from PIL import Image, ImageOps

from . import ayarlar, derinlik

sys.path.insert(0, str(ayarlar.KOK / "scripts"))
from cukur_karar import karar, vatandas_karari  # noqa: E402

_model = None
_kilit = threading.RLock()  # model() aynı kilidi içeriden tekrar alır


def model():
    global _model
    with _kilit:
        if _model is None:
            if not ayarlar.MODEL_YOLU.exists():
                raise FileNotFoundError(
                    f"Model bulunamadı: {ayarlar.MODEL_YOLU}. best.pt'yi Drive'dan indirip models/ klasörüne koyun.")
            from ultralytics import YOLO
            _model = YOLO(str(ayarlar.MODEL_YOLU))
    return _model


def ana_kategori(sinif):
    return "cukur" if sinif.startswith("cukur") else sinif


def vatandas_secimi(foto_yolu, sinif):
    """Vatandaşın formda seçtiği sınıf (ör. tikali_mazgal). YOLO çalışmaz; fotoğraf yalnızca kanıt (boyutu okunur)."""
    img = ImageOps.exif_transpose(Image.open(foto_yolu))
    k = vatandas_karari(sinif)
    k["bbox"] = k.pop("bbox_xyxy")
    k["ana_kategori"] = ana_kategori(sinif)
    return {"boyut": list(img.size), "tespit_sayisi": 0, "ana_tespit": k, "tespitler": [],
            "sinif_kaynagi": "vatandas_secimi"}


def analiz_goruntu(foto_yolu):
    img = ImageOps.exif_transpose(Image.open(foto_yolu)).convert("RGB")
    w, h = img.size
    with _kilit:
        r = model().predict(img, conf=ayarlar.YOLO_GUVEN, verbose=False)[0]

    tespitler = []
    for b in r.boxes:
        k = karar(int(b.cls), float(b.conf), b.xyxy[0].tolist(), w, h)
        k["bbox"] = k.pop("bbox_xyxy")
        k["ana_kategori"] = ana_kategori(k["sinif"])
        tespitler.append(k)

    # Derinlik yalnızca çukur varsa çalıştırılır (fotoğraf başına bir kez)
    if any(t["ana_kategori"] == "cukur" for t in tespitler):
        dmap = derinlik.harita(img)
        for t in tespitler:
            if t["ana_kategori"] == "cukur":
                t["derinlik"] = derinlik.cukur_derinligi(dmap, t["bbox"], t["alan_orani"])

    tespitler.sort(key=lambda d: (-d["hasar_siddeti_puani"], -d["guven"]))
    return {"boyut": [w, h], "tespit_sayisi": len(tespitler),
            "ana_tespit": tespitler[0] if tespitler else None, "tespitler": tespitler}
