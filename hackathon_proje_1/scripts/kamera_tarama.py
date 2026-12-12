"""Haftalık kamera taraması: kamyon ve saha kameralarının görüntülerini backend'e gönderir.

Kamyon kamerası (video + GPS izi):
    python scripts/kamera_tarama.py kamyon --kaynak-id "Kamyon 12" \
        --video tur.mp4 --gps tur_gps.csv --aralik 2 --baslangic "2026-12-08T09:00:00+03:00"
    tur_gps.csv sütunları: saniye,enlem,boylam   (videonun başından itibaren saniye)

Kamyon kamerası (fotoğraf klasörü + konum listesi):
    python scripts/kamera_tarama.py kamyon --kaynak-id "Kamyon 12" --klasor kareler/ --konumlar konumlar.csv
    konumlar.csv sütunları: dosya,enlem,boylam[,zaman]

Saha kamerası (sabit konum; tenis kortu, voleybol sahası ...):
    python scripts/kamera_tarama.py saha --kaynak-id "Tenis Kortu K1" --klasor saha_k1/ --konum 41.2051,32.6270

Anahtar: KAMERA_ANAHTARI ortam değişkeni ya da proje kökündeki .env. Yalnızca belediye içi kullanım.
Haftalık çalıştırmak için Windows Görev Zamanlayıcı ya da cron kullanılabilir.
"""
import argparse
import csv
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
UZANTILAR = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


def anahtar_oku():
    a = os.getenv("KAMERA_ANAHTARI", "").strip()
    env = KOK / ".env"
    if not a and env.exists():
        for satir in env.read_text(encoding="utf-8").splitlines():
            if satir.startswith("KAMERA_ANAHTARI="):
                a = satir.split("=", 1)[1].strip()
    if not a:
        sys.exit("KAMERA_ANAHTARI bulunamadı (ortam değişkeni ya da .env).")
    return a


def klasor_kareleri(klasor, konumlar, sabit_konum):
    """(ad, bayt, mime, enlem, boylam, zaman) üretir."""
    tablo = {}
    if konumlar:
        with open(konumlar, encoding="utf-8") as f:
            for s in csv.DictReader(f):
                tablo[s["dosya"]] = (float(s["enlem"]), float(s["boylam"]), s.get("zaman") or None)
    for p in sorted(Path(klasor).iterdir()):
        mime = UZANTILAR.get(p.suffix.lower())
        if mime is None:
            continue
        if sabit_konum:
            enlem, boylam, zaman = *sabit_konum, None
        elif p.name in tablo:
            enlem, boylam, zaman = tablo[p.name]
        else:
            print(f"  atlandı (konum yok): {p.name}")
            continue
        if zaman is None:
            zaman = datetime.fromtimestamp(p.stat().st_mtime).astimezone().isoformat()
        yield p.name, p.read_bytes(), mime, enlem, boylam, zaman


def gps_oku(yol):
    with open(yol, encoding="utf-8") as f:
        iz = sorted((float(s["saniye"]), float(s["enlem"]), float(s["boylam"])) for s in csv.DictReader(f))
    if len(iz) < 2:
        sys.exit("GPS izinde en az iki nokta olmalı.")
    return iz


def gps_ara(iz, t):
    """t saniyedeki konumu iki GPS noktası arasında doğrusal olarak bulur."""
    if t <= iz[0][0]:
        return iz[0][1:]
    for (t0, e0, b0), (t1, e1, b1) in zip(iz, iz[1:]):
        if t0 <= t <= t1:
            r = (t - t0) / (t1 - t0) if t1 > t0 else 0
            return e0 + (e1 - e0) * r, b0 + (b1 - b0) * r
    return iz[-1][1:]


def video_kareleri(video, gps, aralik, baslangic):
    import cv2  # yalnızca video modunda gerekir

    iz = gps_oku(gps)
    v = cv2.VideoCapture(str(video))
    if not v.isOpened():
        sys.exit(f"Video açılamadı: {video}")
    fps = v.get(cv2.CAP_PROP_FPS) or 25
    adim = max(1, round(fps * aralik))
    bas = datetime.fromisoformat(baslangic) if baslangic else datetime.now().astimezone()
    n = 0
    while True:
        ok, kare = v.read()
        if not ok:
            break
        if n % adim == 0:
            t = n / fps
            enlem, boylam = gps_ara(iz, t)
            ok2, jpg = cv2.imencode(".jpg", kare, [cv2.IMWRITE_JPEG_QUALITY, 90])
            if ok2:
                yield f"t={t:.1f}s", jpg.tobytes(), "image/jpeg", enlem, boylam, (bas + timedelta(seconds=t)).isoformat()
        n += 1
    v.release()


def main():
    ap = argparse.ArgumentParser(description="Haftalık kamera taraması (kamyon / saha).")
    ap.add_argument("kaynak", choices=["kamyon", "saha"])
    ap.add_argument("--kaynak-id", required=True, help='Ör. "Kamyon 12" ya da "Tenis Kortu K1"')
    ap.add_argument("--klasor", help="Fotoğraf klasörü")
    ap.add_argument("--konumlar", help="Klasör için CSV: dosya,enlem,boylam[,zaman]")
    ap.add_argument("--konum", help="Sabit kamera konumu: enlem,boylam")
    ap.add_argument("--video", help="Kamyon videosu")
    ap.add_argument("--gps", help="Video için GPS izi CSV: saniye,enlem,boylam")
    ap.add_argument("--aralik", type=float, default=2.0, help="Videodan kaç saniyede bir kare alınacağı")
    ap.add_argument("--baslangic", help="Videonun başladığı an (ISO 8601)")
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    a = ap.parse_args()

    if a.video:
        if not a.gps:
            ap.error("--video ile --gps gerekir.")
        kareler = video_kareleri(a.video, a.gps, a.aralik, a.baslangic)
    elif a.klasor:
        sabit = tuple(float(x) for x in a.konum.split(",")) if a.konum else None
        if not sabit and not a.konumlar:
            ap.error("--klasor ile --konum (sabit kamera) ya da --konumlar (CSV) gerekir.")
        kareler = klasor_kareleri(a.klasor, a.konumlar, sabit)
    else:
        ap.error("--video ya da --klasor verin.")

    import httpx

    basliklar = {"X-Kamera-Anahtari": anahtar_oku()}
    sayac = {}
    with httpx.Client(timeout=120) as c:
        for ad, veri, mime, enlem, boylam, zaman in kareler:
            r = c.post(f"{a.api}/kamera/kare", headers=basliklar,
                       files={"foto": (f"{ad}.jpg", veri, mime)},
                       data={"enlem": enlem, "boylam": boylam, "kaynak": a.kaynak,
                             "kaynak_id": a.kaynak_id, "cekim_zamani": zaman})
            if r.status_code != 200:
                print(f"  HATA {ad}: {r.status_code} {r.text[:120]}")
                sayac["hata"] = sayac.get("hata", 0) + 1
                continue
            j = r.json()
            sayac[j["durum"]] = sayac.get(j["durum"], 0) + 1
            if j["durum"] == "eklendi":
                ek = " · yeniden bozulma" if j.get("yeniden_bozulma") else ""
                print(f"  + {ad}: {j['sinif']} (%{j['guven'] * 100:.0f}) -> küme {j['kume_id']}{ek}")
    print("\nÖzet:", ", ".join(f"{k}: {v}" for k, v in sorted(sayac.items())) or "kare yok")


if __name__ == "__main__":
    main()
