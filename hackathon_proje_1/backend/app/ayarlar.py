"""Ortak ayarlar. Değerler .env dosyasından (proje kökü) okunur."""
import os
from pathlib import Path

from dotenv import load_dotenv

KOK = Path(__file__).resolve().parents[2]          # hackathon_proje_1/
load_dotenv(KOK / ".env")



def _yol(ad, varsayilan):
    """.env'deki göreli yollar proje köküne göre çözülür."""
    p = Path(os.getenv(ad, varsayilan))
    return p if p.is_absolute() else KOK / p


MODEL_YOLU = _yol("MODEL_YOLU", "models/best.pt")
YOLO_GUVEN = float(os.getenv("YOLO_GUVEN", "0.30"))
DERINLIK_AKTIF = os.getenv("DERINLIK_AKTIF", "1") == "1"
DERINLIK_MODELI = os.getenv("DERINLIK_MODELI", "depth-anything/Depth-Anything-V2-Small-hf")
YUKLEME_KLASORU = _yol("YUKLEME_KLASORU", "backend/yuklemeler")
# Belediye paneli anahtarı. Boşsa panel korumasız çalışır (yalnızca geliştirme için).
PANEL_ANAHTARI = os.getenv("PANEL_ANAHTARI", "").strip()
# Kamyon / saha kameralarının haftalık tarama betiği bu anahtarla gönderir. Boşsa kamera ucu kapalıdır.
KAMERA_ANAHTARI = os.getenv("KAMERA_ANAHTARI", "").strip()
# Kamera karelerinde kimse bakmadığı için yalnızca bu güvenin üstündeki tespitler iş açar.
KAMERA_GUVEN = float(os.getenv("KAMERA_GUVEN", "0.50"))
CORS_ADRESLERI = [a.strip() for a in os.getenv("CORS_ADRESLERI", "http://localhost:5173").split(",")]

YUKLEME_KLASORU.mkdir(parents=True, exist_ok=True)
