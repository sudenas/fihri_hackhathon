"""KentGözü mekânsal katman API'si (Kişi 3).

Çalıştırma:  uvicorn api:app --reload --port 8000     (gis/ klasöründe)
Belgeler:    http://localhost:8000/docs
Harita:      http://localhost:8000/harita

Kişi 1 için: POST /ihbar, YOLO + BERTurk sonuçları hazır gelmiş ihbarı alır. Model çağrısı bu ucun
önüne eklenebilir ya da bu uygulama kendi API'nize router olarak alınabilir:
    from api import router as gis_router; app.include_router(gis_router)
"""
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

if __package__:  # paket olarak yüklenince eksik bağımlılık gerçek adıyla görünsün (#6)
    from .kumeleme import kaydet_ve_kumele
    from .sorgular import kritik_noktalar, kume_detay, kumeleri_listele
    from .yogun_bolgeler import yogun_bolgeler
else:  # gis/ içinden çalıştırılınca (uvicorn api:app)
    from kumeleme import kaydet_ve_kumele
    from sorgular import kritik_noktalar, kume_detay, kumeleri_listele
    from yogun_bolgeler import yogun_bolgeler

Sinif = Literal["cukur_yuzeysel", "cukur_orta", "cukur_derin_cokme",
                "su_arizasi", "elektrik_arizasi", "kaldirim_tabela_hasari", "tikali_mazgal"]
Birim = Literal["Fen İşleri Müdürlüğü", "Su ve Kanalizasyon İdaresi", "Elektrik / Aydınlatma Birimi"]


class IhbarGirdi(BaseModel):
    """Modellerden geçmiş ihbar. Zorunlu: sinif, enlem, boylam."""
    sinif: Sinif
    enlem: float = Field(ge=-90, le=90)
    boylam: float = Field(ge=-180, le=180)
    aciklama: Optional[str] = None
    foto_yolu: Optional[str] = None
    guven: Optional[float] = Field(None, ge=0, le=1, description="YOLO güven skoru")
    bbox: Optional[list[float]] = Field(None, min_length=4, max_length=4, description="[x1, y1, x2, y2]")
    alan_orani: Optional[float] = Field(None, ge=0, le=1)
    tadilat_talimati: Optional[str] = None
    hasar_siddeti_puani: int = Field(0, ge=0, le=40)
    aciliyet_puani: int = Field(0, ge=0, le=15, description="BERTurk aciliyet puanı")
    risk_ifadeleri: list[str] = []
    celiski: bool = Field(False, description="Fotoğraf ile metin çelişiyor mu")
    celiski_aciklama: Optional[str] = Field(None, description="Çelişkinin nedeni (Kişi 2)")
    derinlik: Optional[dict] = Field(None, description="Göreli derinlik + malzeme tahmini (Kişi 1)")
    sahte_kontrol: Optional[dict] = Field(None, description="EXIF konum/tarih + tekrar fotoğraf kontrolü (Kişi 2)")
    telefon: Optional[str] = Field(None, max_length=20, description="+905XXXXXXXXX; yalnızca bildirim_izni ile saklanır")
    bildirim_izni: bool = Field(False, description="Düzeltilince SMS için izin")
    onceki_kume_id: Optional[int] = Field(None, description="Yeniden bozulma: daha önce düzeltilmiş küme")
    kaynak: Literal["vatandas", "kamera_kamyon", "kamera_saha"] = "vatandas"
    kaynak_id: Optional[str] = Field(None, max_length=100, description="Kamera adı, ör. 'Kamyon 12'")
    cekim_zamani: Optional[str] = Field(None, description="Kamera karesinin çekildiği an (ISO 8601)")

    model_config = {"json_schema_extra": {"example": {
        "sinif": "cukur_derin_cokme", "enlem": 41.2089, "boylam": 32.6190,
        "aciklama": "Hastane önünde yol çöktü, çok tehlikeli!", "foto_yolu": "uploads/abc.jpg",
        "guven": 0.91, "bbox": [120, 200, 480, 460], "alan_orani": 0.31,
        "tadilat_talimati": "Zemin Etüdü / Altyapı Kontrolü + Sıcak Asfalt",
        "hasar_siddeti_puani": 38, "aciliyet_puani": 14,
        "risk_ifadeleri": ["çok tehlikeli"], "celiski": False,
    }}}


class KumelemeSonucu(BaseModel):
    """kaydet_ve_kumele sözleşmesi."""
    kume_id: int
    yeni_mi: bool
    bildirim_sayisi: int
    kritik_yakinlik_puani: int
    kok_neden_uyarilari: list[str]
    oncelik_skoru: int
    oncelik_seviyesi: Literal["P1", "P2", "P3"]
    birim: str
    bildirim_gonder: bool


router = APIRouter()


@router.post("/ihbar", response_model=KumelemeSonucu, tags=["ihbar"])
def ihbar_kaydet(ihbar: IhbarGirdi):
    """İhbarı kaydeder, 15 m içindeki aynı türden kümeyle birleştirir, öncelik skorunu hesaplar."""
    return kaydet_ve_kumele(ihbar.model_dump())


@router.get("/kumeler", tags=["panel"])
def kumeler(birim: Optional[Birim] = None,
            durum: Optional[Literal["acik", "kapali"]] = "acik"):
    """Kümeleri öncelik skoruna göre (yüksekten düşüğe) listeler."""
    return kumeleri_listele(birim, durum)


@router.get("/kume/{kume_id}", tags=["panel"])
def kume(kume_id: int):
    """Küme detayı: ihbarlar, kök neden uyarıları, en yakın kritik nokta."""
    sonuc = kume_detay(kume_id)
    if sonuc is None:
        raise HTTPException(status_code=404, detail=f"Küme bulunamadı: {kume_id}")
    return sonuc


@router.get("/yogun-bolgeler", tags=["panel"])
def yogun(birim: Optional[Birim] = None):
    """Yoğun arıza bölgeleri (GeoJSON FeatureCollection)."""
    return yogun_bolgeler(birim)


@router.get("/kritik-noktalar", tags=["panel"])
def kritik(yollar_dahil: bool = False):
    """Hastane, okul, itfaiye (isteğe bağlı ana yollar) GeoJSON olarak."""
    return kritik_noktalar(yollar_dahil)


@router.get("/harita", include_in_schema=False)
def harita():
    """Demo harita önizlemesi."""
    return FileResponse(Path(__file__).with_name("harita.html"))


@router.get("/saglik", tags=["sistem"])
def saglik():
    return {"durum": "ok"}


app = FastAPI(title="KentGözü Mekânsal Katman", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(router)
