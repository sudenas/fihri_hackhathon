"""Kişi 2 (isteğe bağlı) - Sahte / tekrar ihbar kontrolü.

  kontrol(foto_yolu, enlem, boylam, onceki_hashler) -> {
      "konum_dogrulama": "uyumlu" | "uyumsuz" | "dogrulanamadi",
      "exif_mesafe_m": float | None,
      "foto_tarihi": "2026:12:12 10:31:05" | None,
      "eski_foto": bool,          # 7 günden eski çekim
      "tekrar_foto": bool,        # aynı/çok benzer foto daha önce gönderilmiş
      "foto_hash": "a1b2...",     # Kişi 3 veritabanına kaydeder
  }

Not: WhatsApp gibi uygulamalar EXIF'i siler. EXIF yoksa ihbar cezalandırılmaz,
yalnızca "dogrulanamadi" denir. Bağımlılık: yalnız Pillow.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta

from PIL import Image

KONUM_ESIK_M = 200      # EXIF konumu ile gönderilen konum arası izin verilen fark
TEKRAR_ESIK = 6         # 64 bitlik hash'te en fazla bu kadar bit farkı = aynı foto
ESKI_GUN = 7


def _gps_derece(deger, yon):
    d, m, s = (float(x) for x in deger)
    v = d + m / 60 + s / 3600
    return -v if yon in ("S", "W") else v


def exif_oku(foto_yolu):
    """(enlem, boylam, tarih_str) — olmayanlar None."""
    try:
        exif = Image.open(foto_yolu).getexif()
    except Exception:
        return None, None, None
    tarih = exif.get_ifd(0x8769).get(36867) or exif.get(306)  # DateTimeOriginal / DateTime
    gps = exif.get_ifd(0x8825)
    try:
        enlem = _gps_derece(gps[2], gps[1])
        boylam = _gps_derece(gps[4], gps[3])
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        enlem = boylam = None
    return enlem, boylam, tarih


def mesafe_m(e1, b1, e2, b2):
    r = 6371000
    p1, p2 = math.radians(e1), math.radians(e2)
    dp, dl = p2 - p1, math.radians(b2 - b1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def foto_hash(foto_yolu) -> str:
    """dHash (algısal hash): yeniden boyutlandırma/sıkıştırmaya dayanıklı 64 bit."""
    img = Image.open(foto_yolu).convert("L").resize((9, 8), Image.LANCZOS)
    px = list(img.getdata())
    bitler = [px[r * 9 + c] > px[r * 9 + c + 1] for r in range(8) for c in range(8)]
    return f"{sum(1 << i for i, b in enumerate(bitler) if b):016x}"


def hash_farki(h1: str, h2: str) -> int:
    return bin(int(h1, 16) ^ int(h2, 16)).count("1")


def kontrol(foto_yolu, enlem, boylam, onceki_hashler=()):
    e, b, tarih = exif_oku(foto_yolu)
    if e is None or enlem is None:
        durum, mesafe = "dogrulanamadi", None
    else:
        mesafe = round(mesafe_m(e, b, enlem, boylam), 1)
        durum = "uyumlu" if mesafe <= KONUM_ESIK_M else "uyumsuz"

    eski = False
    if tarih:
        try:
            eski = datetime.now() - datetime.strptime(str(tarih), "%Y:%m:%d %H:%M:%S") > timedelta(days=ESKI_GUN)
        except ValueError:
            pass

    h = foto_hash(foto_yolu)
    tekrar = any(hash_farki(h, o) <= TEKRAR_ESIK for o in onceki_hashler if o)
    return {"konum_dogrulama": durum, "exif_mesafe_m": mesafe, "foto_tarihi": tarih,
            "eski_foto": eski, "tekrar_foto": tekrar, "foto_hash": h}


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(kontrol(sys.argv[1], float(sys.argv[2]), float(sys.argv[3])),
                     ensure_ascii=False, indent=2))
