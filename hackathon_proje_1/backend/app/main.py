"""Altyapı Arıza İhbar API'si (Kişi 1).

İki taraf var:
  Vatandaş  -> POST /ihbar               (korumasız; kısa onay döner, iç ayrıntı vermez)
  Belediye  -> /panel/...                (X-Panel-Anahtari başlığı ister)

Çalıştırma (proje kökünden):
  .venv\\Scripts\\python -m uvicorn backend.app.main:app --reload --port 8000
Belgeler: http://localhost:8000/docs  (panel uçları için sağ üstte "Authorize")
"""
import logging
import secrets
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Security, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security import APIKeyHeader

from . import ayarlar, derinlik, goruntu, moduller

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("api")

@asynccontextmanager
async def omur(_app):
    """Modeller sunucu açılırken BİR KEZ yüklenir; ilk ihbar beklemez."""
    try:
        goruntu.model()
        log.info("YOLO modeli yüklendi: %s", ayarlar.MODEL_YOLU)
    except FileNotFoundError as e:
        log.error("%s", e)
    if ayarlar.DERINLIK_AKTIF and derinlik._model() is not None:
        log.info("Derinlik modeli yüklendi: %s", ayarlar.DERINLIK_MODELI)
    try:  # aciliyet modülü (BERTurk varsa) ilk çağrıda yüklenir; burada ısıtılır
        kaynak = moduller.aciliyet("ısınma", None).get("kaynak", moduller.ACILIYET_KAYNAK)
        log.info("Aciliyet modülü hazır: %s (%s)", moduller.ACILIYET_KAYNAK, kaynak)
    except Exception:
        log.exception("Aciliyet modülü ısıtılamadı")
    yield


app = FastAPI(title="Altyapı Arıza İhbar API", version="0.3.0", lifespan=omur)
app.add_middleware(CORSMiddleware, allow_origins=ayarlar.CORS_ADRESLERI,
                   allow_methods=["GET", "POST"], allow_headers=["*"])

IZINLI_TURLER = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
MAKS_BOYUT = 15 * 1024 * 1024
KATEGORI_ADI = {"cukur": "Yol çukuru", "su_arizasi": "Su arızası",
                "elektrik_arizasi": "Elektrik / aydınlatma arızası",
                "kaldirim_tabela_hasari": "Kaldırım / tabela hasarı"}

# Vatandaşın gönderdiği tam analiz sonuçları (panel ayrıntısı için). Kişi 3'ün DB'si gelince oraya taşınabilir.
_analizler = {}

# ---------------- panel koruması ----------------
_anahtar_basligi = APIKeyHeader(name="X-Panel-Anahtari", auto_error=False)
if not ayarlar.PANEL_ANAHTARI:
    log.warning("PANEL_ANAHTARI ayarlanmamış: panel uçları KORUMASIZ (yalnızca geliştirme için).")


def panel_yetkisi(anahtar: str | None = Security(_anahtar_basligi)):
    if not ayarlar.PANEL_ANAHTARI:
        return
    if not anahtar or not secrets.compare_digest(anahtar, ayarlar.PANEL_ANAHTARI):
        raise HTTPException(401, "Panel anahtarı eksik ya da yanlış.")


# ---------------- ortak ----------------
@app.get("/saglik")
def saglik():
    return {"durum": "ok", "model_var": ayarlar.MODEL_YOLU.exists(),
            "derinlik_aktif": ayarlar.DERINLIK_AKTIF, "panel_korumali": bool(ayarlar.PANEL_ANAHTARI),
            "aciliyet_kaynak": moduller.ACILIYET_KAYNAK, "gis_kaynak": moduller.GIS_KAYNAK}


# ---------------- vatandaş ----------------
@app.post("/ihbar", tags=["vatandaş"])
def ihbar_olustur(foto: UploadFile = File(...),
                  aciklama: str = Form("", max_length=1000),
                  enlem: float = Form(..., ge=-90, le=90),
                  boylam: float = Form(..., ge=-180, le=180)):
    """Vatandaş ihbarı. Yanıt yalnızca onay bilgisidir; skor, küme, derinlik panelde görünür."""
    uzanti = IZINLI_TURLER.get(foto.content_type or "")
    if uzanti is None:
        raise HTTPException(415, "Fotoğraf JPEG, PNG ya da WEBP olmalı.")
    veri = foto.file.read(MAKS_BOYUT + 1)
    if len(veri) > MAKS_BOYUT:
        raise HTTPException(413, "Fotoğraf 15 MB'tan büyük olamaz.")

    ihbar_id = uuid.uuid4().hex[:12]
    yol = ayarlar.YUKLEME_KLASORU / f"{ihbar_id}{uzanti}"
    yol.write_bytes(veri)
    foto_url = f"/panel/foto/{yol.name}"

    try:
        g = goruntu.analiz_goruntu(yol)
    except FileNotFoundError as e:
        log.error("%s", e)
        raise HTTPException(503, "Sistem şu an ihbar alamıyor, lütfen daha sonra deneyin.")
    except Exception:
        log.exception("Görüntü analizi başarısız")
        raise HTTPException(422, "Fotoğraf işlenemedi. Lütfen başka bir fotoğraf deneyin.")

    ana = g["ana_tespit"]
    a = moduller.aciliyet(aciklama, ana["sinif"] if ana else None)
    zaman = datetime.now(timezone.utc).isoformat()
    kume = None
    if ana is not None:
        ihbar = {"ihbar_id": ihbar_id, "zaman": zaman, "enlem": enlem, "boylam": boylam,
                 "aciklama": aciklama, "foto_url": foto_url,
                 "sinif": ana["sinif"], "ana_kategori": ana["ana_kategori"], "birim": ana["birim"],
                 "guven": ana["guven"], "bbox": ana["bbox"], "alan_orani": ana["alan_orani"],
                 "goruntu_boyutu": g["boyut"],
                 "hasar_siddeti_puani": ana["hasar_siddeti_puani"],
                 "aninda_bildirim": ana["aninda_bildirim"],
                 "tadilat_talimati": ana.get("tadilat_talimati"), "derinlik": ana.get("derinlik"),
                 "aciliyet_puani": a["aciliyet_puani"], "risk_ifadeleri": a.get("risk_ifadeleri", []),
                 "celiski": a["celiski"],
                 "celiski_aciklama": a.get("celiski_aciklama", "")}
        kume = moduller.kaydet_ve_kumele(ihbar)

    _analizler[ihbar_id] = {"ihbar_id": ihbar_id, "zaman": zaman, "enlem": enlem, "boylam": boylam,
                            "aciklama": aciklama, "foto_url": foto_url, "goruntu": g,
                            "aciliyet": a, "kume": kume}

    if ana is None:
        return {"ihbar_no": ihbar_id, "durum": "inceleme",
                "mesaj": "İhbarınız alındı. Fotoğrafta arıza otomatik tespit edilemedi; ekiplerimiz elle inceleyecek."}
    return {"ihbar_no": ihbar_id, "durum": "iletildi",
            "kategori": KATEGORI_ADI.get(ana["ana_kategori"], ana["ana_kategori"]),
            "birim": ana["birim"],
            "mesaj": f"İhbarınız alındı ve {ana['birim']}'ne iletildi. Teşekkür ederiz."}


# ---------------- belediye paneli ----------------
@app.get("/panel/kumeler", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def kumeler(birim: str | None = Query(None, description="Örn. 'Fen İşleri Müdürlüğü'. Boşsa tüm birimler."),
            durum: Literal["acik", "kapali"] | None = Query("acik")):
    """Olay kümeleri, öncelik skoruna göre sıralı. Her kümede skor_bilesenleri ve foto_url bulunur."""
    return moduller.kumeleri_listele(birim, durum)


@app.get("/panel/kume/{kume_id}", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def kume(kume_id: int):
    """İş emri kartı: kümenin tüm bilgileri ve bağlı ihbarlar."""
    k = moduller.kume_getir(kume_id)
    if k is None:
        raise HTTPException(404, "Küme bulunamadı.")
    return k


@app.get("/panel/yogun-bolgeler", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def yogun_bolgeler(birim: str | None = None):
    """Yoğun arıza bölgeleri (GeoJSON Polygon), Kişi 3'ün DBSCAN'i."""
    return moduller.yogun_bolgeler(birim)


@app.get("/panel/kritik-noktalar", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def kritik_noktalar(yollar_dahil: bool = False):
    """Hastane, okul, itfaiye (isteğe bağlı ana yollar), GeoJSON."""
    return moduller.kritik_noktalar(yollar_dahil)


@app.get("/panel/harita", include_in_schema=False)
def harita():
    """Kişi 3'ün harita önizlemesi. Sayfa açılır; veri istekleri panel anahtarı ister."""
    yol = ayarlar.KOK / "gis" / "harita.html"
    if not yol.is_file():
        raise HTTPException(404, "gis/harita.html yok.")
    return FileResponse(yol)


@app.get("/panel/ihbar/{ihbar_id}", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def ihbar_ayrinti(ihbar_id: str):
    """Tek ihbarın tam analizi: tüm tespitler, derinlik, aciliyet, küme sonucu."""
    k = _analizler.get(ihbar_id)
    if k is None:
        raise HTTPException(404, "İhbar bulunamadı.")
    return k


@app.get("/panel/foto/{dosya}", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
def foto_getir(dosya: str):
    """İhbar fotoğrafı. Panel bunu başlıkla fetch edip blob URL olarak gösterir."""
    yol = (ayarlar.YUKLEME_KLASORU / dosya).resolve()
    if yol.parent != ayarlar.YUKLEME_KLASORU.resolve() or not yol.is_file():
        raise HTTPException(404, "Fotoğraf bulunamadı.")
    return FileResponse(yol)
