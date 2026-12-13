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
# Yapay zekâ ile üretilmiş fotoğraf kontrolü. C2PA ve meta veri kontrolü her zaman açık;
# model boş bırakılırsa yalnızca bu ikisi çalışır. Eşiği aşan ihbar elenmez, incelemeye düşer.
# Model karşılaştırması (200 gerçek yol fotoğrafı + 60 yapay zekâ görseli): haywoodsloan eşik 0.90'da
# gerçek fotoğrafların %1'ini, Ateeqq 0.95'te %7'sini yapay saydı. Model ~780 MB bellek ister.
YZ_MODEL = os.getenv("YZ_MODEL", "haywoodsloan/ai-image-detector-deploy").strip()
YZ_ESIK = float(os.getenv("YZ_ESIK", "0.90"))
# Görünmez filigran kontrolü (Stable Diffusion + Adobe TrustMark)
YZ_FILIGRAN = os.getenv("YZ_FILIGRAN", "1") == "1"
# Fotoğraf ilgililik kontrolü (backend/app/ilgi_kontrol.py, CLIP): afiş, selfie, ekran görüntüsü gibi altyapıyla
# ilgisiz fotoğraflar iş açmaz. Olasılık ILGI_RED altındaysa ihbar kaydedilmez, ILGI_INCELEME altındaysa incelemeye
# düşer. Model boş bırakılırsa kontrol kapalıdır. Model ~600 MB indirilir, ~350 MB bellek ister.
ILGI_MODEL = os.getenv("ILGI_MODEL", "openai/clip-vit-base-patch32").strip()
ILGI_RED = float(os.getenv("ILGI_RED", "0.25"))
ILGI_INCELEME = float(os.getenv("ILGI_INCELEME", "0.60"))
CORS_ADRESLERI = [a.strip() for a in os.getenv("CORS_ADRESLERI", "http://localhost:5173,http://localhost,https://localhost,capacitor://localhost").split(",")]

YUKLEME_KLASORU.mkdir(parents=True, exist_ok=True)

# Fotoğrafta arıza bulunamazsa ihbar reddedilir (kaydedilmez, panele düşmez). "0" yapılırsa eski davranış:
# ihbar "inceleme bekleyen" listesine düşer.
UYGUNSUZ_FOTO_REDDET = os.getenv("UYGUNSUZ_FOTO_REDDET", "1") != "0"
# Karekodla açılan vatandaş uygulaması (frontend: npm run build:kamu). Varsa /uygulama/ altında yayınlanır.
BELEDIYE_PANELI = Path(os.getenv("BELEDIYE_PANELI", str(Path(__file__).resolve().parents[2] / "frontend" / "dist-belediye")))
VATANDAS_UYGULAMA = Path(os.getenv("VATANDAS_UYGULAMA", str(Path(__file__).resolve().parents[2] / "frontend" / "dist-kamu")))

# Oturum belirteçlerinin imza anahtarı. .env'de yoksa her açılışta rastgele üretilir (o zaman sunucu yeniden
# başlayınca herkesin oturumu düşer). Üretimde mutlaka .env / Azure ayarlarında sabit tutun.
OTURUM_ANAHTARI = os.getenv("OTURUM_ANAHTARI") or __import__("secrets").token_urlsafe(32)
# Açıklama (NLP) fotoğraftaki arızayla çelişirse: varsayılan (0) ekip kararı #34, iş açılmaz, ihbar belediye
# incelemesine düşer; "1" yapılırsa vatandaşa geri çevrilir, düzeltip yeniden gönderir.
CELISKI_REDDET = os.getenv("CELISKI_REDDET", "0") == "1"
