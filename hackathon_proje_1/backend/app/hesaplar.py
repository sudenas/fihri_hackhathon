"""Vatandaş ve personel hesapları: şifre özeti, oturum belirteci, veritabanı işlemleri.

Şifre: hashlib.scrypt (n=2^14, r=8, p=1), 16 bayt rastgele tuz. Belirteç: JSON gövde + HMAC-SHA256 imza
(OTURUM_ANAHTARI), süresi dolunca geçersiz. Ek kütüphane gerekmez.
"""
import base64
import hashlib
import hmac
import json
import secrets
import threading
import time

from . import ayarlar, moduller

VATANDAS_SURE = 30 * 24 * 3600   # 30 gün
PERSONEL_SURE = 12 * 3600        # 12 saat
DENEME_SINIRI, KILIT_SN = 5, 300  # 5 hatalı giriş -> 5 dakika kilit


class HesapHatasi(Exception):
    def __init__(self, kod, mesaj):
        super().__init__(mesaj)
        self.kod, self.mesaj = kod, mesaj


# ---------------- şifre ----------------
def sifre_ozetle(sifre):
    tuz = secrets.token_bytes(16)
    oz = hashlib.scrypt(sifre.encode(), salt=tuz, n=2 ** 14, r=8, p=1, dklen=32)
    return f"scrypt${tuz.hex()}${oz.hex()}"


def sifre_dogru(sifre, kayit):
    try:
        _, tuz, oz = kayit.split("$")
        yeni = hashlib.scrypt(sifre.encode(), salt=bytes.fromhex(tuz), n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(yeni.hex(), oz)
    except (ValueError, AttributeError):
        return False


# ---------------- belirteç ----------------
def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _b64c(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def belirtec_uret(tur, kid, sure, **ek):
    govde = _b64(json.dumps({"t": tur, "i": kid, "e": int(time.time()) + sure, **ek}, ensure_ascii=False).encode())
    imza = _b64(hmac.new(ayarlar.OTURUM_ANAHTARI.encode(), govde.encode(), hashlib.sha256).digest())
    return f"{govde}.{imza}"


def belirtec_coz(belirtec, tur):
    try:
        govde, imza = belirtec.split(".")
        dogru = _b64(hmac.new(ayarlar.OTURUM_ANAHTARI.encode(), govde.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(imza, dogru):
            return None
        v = json.loads(_b64c(govde))
    except (ValueError, AttributeError):
        return None
    return v if v.get("t") == tur and v.get("e", 0) > time.time() else None


# ---------------- kaba kuvvet koruması ----------------
_denemeler, _kilit = {}, threading.Lock()


def _deneme_kontrol(anahtar):
    with _kilit:
        n, zaman = _denemeler.get(anahtar, (0, 0))
        if n >= DENEME_SINIRI and time.time() - zaman < KILIT_SN:
            raise HesapHatasi(429, "Çok fazla hatalı deneme. Lütfen birkaç dakika sonra tekrar deneyin.")


def _deneme_yaz(anahtar, basarili):
    with _kilit:
        if basarili:
            _denemeler.pop(anahtar, None)
        else:
            n, _ = _denemeler.get(anahtar, (0, 0))
            _denemeler[anahtar] = (n + 1, time.time())


# ---------------- veritabanı ----------------
def _baglanti():
    if moduller.baglan is None:
        raise HesapHatasi(503, "Hesap sistemi şu an kullanılamıyor (veritabanı yok).")
    return moduller.baglan()


def vatandas_kaydet(ad, kimlik, sifre):
    conn = _baglanti()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT 1 FROM vatandaslar WHERE kimlik = %s", (kimlik,))
            if cur.fetchone():
                raise HesapHatasi(409, "Bu telefon / e-posta ile zaten bir hesap var. Giriş yapın.")
            cur.execute("INSERT INTO vatandaslar (ad, kimlik, sifre_hash) VALUES (%s, %s, %s) RETURNING id",
                        (ad, kimlik, sifre_ozetle(sifre)))
            vid = cur.fetchone()[0]
    finally:
        conn.close()
    return {"id": vid, "ad": ad, "kimlik": kimlik}


def vatandas_giris(kimlik, sifre):
    _deneme_kontrol(f"v:{kimlik}")
    conn = _baglanti()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT id, ad, sifre_hash FROM vatandaslar WHERE kimlik = %s", (kimlik,))
            satir = cur.fetchone()
    finally:
        conn.close()
    dogru = bool(satir) and sifre_dogru(sifre, satir[2])
    _deneme_yaz(f"v:{kimlik}", dogru)
    if not dogru:
        raise HesapHatasi(401, "Telefon / e-posta ya da şifre hatalı.")
    return {"id": satir[0], "ad": satir[1], "kimlik": kimlik}


def vatandas_getir(vid):
    conn = _baglanti()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT id, ad, kimlik FROM vatandaslar WHERE id = %s", (vid,))
            s = cur.fetchone()
    finally:
        conn.close()
    return {"id": s[0], "ad": s[1], "kimlik": s[2]} if s else None


def vatandas_ihbarlari(vid, limit=50):
    """Vatandaşın kendi ihbarları ve güncel durumları (puan, iç uyarı ya da başkasının verisi yok)."""
    conn = _baglanti()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT i.olusturma_zamani, i.sinif, k.birim, k.durum, k.cozulme_zamani, i.aciklama,
                       k.bildirim_sayisi, i.foto_yolu
                FROM ihbarlar i JOIN kumeler k ON k.id = i.kume_id
                WHERE i.vatandas_id = %(v)s
                UNION ALL
                SELECT u.olusturma_zamani, u.sinif, NULL,
                       CASE u.inceleme_durumu WHEN 'reddedildi' THEN 'reddedildi' ELSE 'inceleme' END,
                       u.karar_zamani, u.aciklama, 1, u.foto_yolu
                FROM kumelenmeyen_ihbarlar u
                WHERE u.vatandas_id = %(v)s AND u.inceleme_durumu IN ('bekliyor', 'reddedildi')
                ORDER BY 1 DESC LIMIT %(n)s
                """, {"v": vid, "n": limit})
            satirlar = cur.fetchall()
    finally:
        conn.close()
    return [{"zaman": z.isoformat(), "sinif": s, "birim": b, "durum": d,
             "cozulme_zamani": c.isoformat() if c else None, "aciklama": a, "ayni_yeri_bildiren": n,
             "foto": (f or "").rsplit("/", 1)[-1] or None}
            for z, s, b, d, c, a, n, f in satirlar]


def vatandas_fotosu_mu(vid, dosya):
    conn = _baglanti()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("""SELECT 1 FROM ihbarlar WHERE vatandas_id = %(v)s AND foto_yolu LIKE %(f)s
                           UNION ALL SELECT 1 FROM kumelenmeyen_ihbarlar WHERE vatandas_id = %(v)s
                           AND foto_yolu LIKE %(f)s LIMIT 1""", {"v": vid, "f": f"%/{dosya}"})
            return cur.fetchone() is not None
    finally:
        conn.close()


def personel_giris(kullanici, sifre):
    _deneme_kontrol(f"p:{kullanici}")
    conn = _baglanti()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT id, ad, birim, rol, sifre_hash FROM personel WHERE kullanici_adi = %s", (kullanici,))
            s = cur.fetchone()
    finally:
        conn.close()
    dogru = bool(s) and sifre_dogru(sifre, s[4])
    _deneme_yaz(f"p:{kullanici}", dogru)
    if not dogru:
        raise HesapHatasi(401, "Kullanıcı adı ya da şifre hatalı.")
    return {"id": s[0], "kullanici_adi": kullanici, "ad": s[1], "birim": s[2], "rol": s[3]}


def personel_ekle(kullanici, ad, sifre, birim=None, rol="birim"):
    conn = _baglanti()
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                """INSERT INTO personel (kullanici_adi, ad, birim, rol, sifre_hash) VALUES (%s, %s, %s, %s, %s)
                   ON CONFLICT (kullanici_adi) DO UPDATE SET ad = EXCLUDED.ad, birim = EXCLUDED.birim,
                   rol = EXCLUDED.rol, sifre_hash = EXCLUDED.sifre_hash""",
                (kullanici, ad, birim, rol, sifre_ozetle(sifre)))
    finally:
        conn.close()


def maskele(kimlik):
    if "@" in kimlik:
        ad, alan = kimlik.split("@", 1)
        return f"{ad[:1]}***@{alan}"
    return f"{kimlik[:5]}*** ** {kimlik[-2:]}"
