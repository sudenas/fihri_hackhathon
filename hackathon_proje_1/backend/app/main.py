"""Altyapı Arıza İhbar API'si (Kişi 1).

Çalıştırma (proje kökünden):
  .venv\\Scripts\\python -m uvicorn backend.app.main:app --reload --port 8000
Belgeler: http://localhost:8000/docs
"""
import logging
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import ayarlar, goruntu, moduller

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("api")

app = FastAPI(title="Altyapı Arıza İhbar API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=ayarlar.CORS_ADRESLERI,
                   allow_methods=["*"], allow_headers=["*"])
app.mount("/fotolar", StaticFiles(directory=ayarlar.YUKLEME_KLASORU), name="fotolar")

IZINLI_TURLER = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
MAKS_BOYUT = 15 * 1024 * 1024


@app.get("/saglik")
def saglik():
    return {"durum": "ok", "model_var": ayarlar.MODEL_YOLU.exists(),
            "derinlik_aktif": ayarlar.DERINLIK_AKTIF,
            "aciliyet_kaynak": moduller.ACILIYET_KAYNAK, "gis_kaynak": moduller.GIS_KAYNAK}


@app.post("/ihbar")
def ihbar_olustur(foto: UploadFile = File(...),
                  aciklama: str = Form(""),
                  enlem: float = Form(..., ge=-90, le=90),
                  boylam: float = Form(..., ge=-180, le=180)):
    uzanti = IZINLI_TURLER.get(foto.content_type or "")
    if uzanti is None:
        raise HTTPException(415, "Fotoğraf JPEG, PNG ya da WEBP olmalı.")
    veri = foto.file.read(MAKS_BOYUT + 1)
    if len(veri) > MAKS_BOYUT:
        raise HTTPException(413, "Fotoğraf 15 MB'tan büyük olamaz.")

    ihbar_id = uuid.uuid4().hex[:12]
    yol = ayarlar.YUKLEME_KLASORU / f"{ihbar_id}{uzanti}"
    yol.write_bytes(veri)
    foto_url = f"/fotolar/{yol.name}"

    try:
        g = goruntu.analiz_goruntu(yol)
    except FileNotFoundError as e:
        raise HTTPException(503, str(e))
    except Exception as e:
        log.exception("Görüntü analizi başarısız")
        raise HTTPException(422, f"Fotoğraf işlenemedi: {e}")

    ana = g["ana_tespit"]
    a = moduller.aciliyet(aciklama, ana["sinif"] if ana else None)

    sonuc = {"ihbar_id": ihbar_id, "foto_url": foto_url, "goruntu": g, "aciliyet": a, "kume": None}
    if ana is None:
        sonuc["mesaj"] = "Fotoğrafta arıza tespit edilemedi; ihbar kümeye eklenmedi, elle inceleme önerilir."
        return sonuc

    ihbar = {"ihbar_id": ihbar_id, "zaman": datetime.now(timezone.utc).isoformat(),
             "enlem": enlem, "boylam": boylam, "aciklama": aciklama, "foto_url": foto_url,
             "sinif": ana["sinif"], "ana_kategori": ana["ana_kategori"], "birim": ana["birim"],
             "guven": ana["guven"], "bbox": ana["bbox"], "goruntu_boyutu": g["boyut"],
             "hasar_siddeti_puani": ana["hasar_siddeti_puani"],
             "aninda_bildirim": ana["aninda_bildirim"],
             "tadilat_talimati": ana.get("tadilat_talimati"), "derinlik": ana.get("derinlik"),
             "aciliyet_puani": a["aciliyet_puani"], "celiski": a["celiski"],
             "celiski_aciklama": a.get("celiski_aciklama", "")}
    sonuc["kume"] = moduller.kaydet_ve_kumele(ihbar)
    return sonuc


@app.get("/kumeler")
def kumeler(birim: str | None = Query(None, description="Örn. 'Fen İşleri Müdürlüğü'")):
    return moduller.kumeleri_listele(birim)


@app.get("/kume/{kume_id}")
def kume(kume_id: int):
    k = moduller.kume_getir(kume_id)
    if k is None:
        raise HTTPException(404, "Küme bulunamadı.")
    return k
