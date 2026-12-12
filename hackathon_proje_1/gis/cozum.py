"""Düzeltildi akışı (#20, Kişi 3 katmanı).

kumeyi_coz(kume_id, notu=None)          -> {"kume_id", "cozulme_zamani", "sinif", "birim", "telefonlar"} | None
sms_gonderildi(ihbar_idleri)            -> numaralar silinir (telefon = NULL), bildirim_gonderildi = now()
yakin_cozulen(sinif, enlem, boylam)     -> {"kume_id", "cozulme_zamani", "sinif", "mesafe_m"} | None
eski_telefonlari_sil(gun=30)            -> silinen numara sayısı

KVKK: telefon yalnızca kumeyi_coz'un dönüşünde (SMS göndermek için) yer alır; panel sorguları
(sorgular.py) numarayı okumaz, yalnızca telefon_sayisi / telefon_var döner.
"""
if __package__:
    from .kumeleme import KATEGORI, TEKILLESTIRME_YARICAPI_M
    from .veritabani import baglan
else:
    from kumeleme import KATEGORI, TEKILLESTIRME_YARICAPI_M
    from veritabani import baglan

YAKIN_COZULEN_GUN = 14
TELEFON_SAKLAMA_GUN = 30


class ZatenKapali(Exception):
    """Küme daha önce düzeltildi olarak işaretlenmiş."""


def kumeyi_coz(kume_id, notu=None):
    """Kümeyi kapatır (durum='kapali', cozulme_zamani=now()). Küme yoksa None, zaten kapalıysa ZatenKapali.

    telefonlar: [{"ihbar_id", "telefon", "eposta"}] izin vermiş ve henüz bildirim almamış vatandaşlar
    (her satırda telefon ya da e-postadan en az biri dolu).
    """
    # Bağlantı with bloğunun İÇİNDE kapatılmaz: blok çıkışında commit kapalı bağlantıda 500 verir (#19, #22)
    sonuc = None
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("SELECT durum FROM kumeler WHERE id = %s FOR UPDATE", (kume_id,))
        satir = cur.fetchone()
        durum = satir[0] if satir else None
        if durum == "acik":
            sonuc = _kapat(cur, kume_id, notu)
    conn.close()
    if durum == "kapali":
        raise ZatenKapali(kume_id)
    return sonuc  # küme yoksa None


def _kapat(cur, kume_id, notu):
    cur.execute(
        """
        UPDATE kumeler SET durum = 'kapali', cozulme_zamani = now(), cozum_notu = %s,
               guncelleme_zamani = now()
        WHERE id = %s
        RETURNING cozulme_zamani, sinif, birim
        """,
        (notu or None, kume_id),
    )
    cozulme, sinif, birim = cur.fetchone()
    cur.execute(
        """
        SELECT id, telefon, eposta FROM ihbarlar
        WHERE kume_id = %s AND bildirim_izni AND (telefon IS NOT NULL OR eposta IS NOT NULL)
          AND bildirim_gonderildi IS NULL
        ORDER BY id
        """,
        (kume_id,),
    )
    telefonlar = [{"ihbar_id": i, "telefon": t, "eposta": e} for i, t, e in cur.fetchall()]
    return {"kume_id": kume_id, "cozulme_zamani": cozulme.isoformat(), "sinif": sinif, "birim": birim,
            "telefonlar": telefonlar}


def sms_gonderildi(ihbar_idleri):
    """SMS kuyruğa alınan ihbarlarda numara silinir."""
    if not ihbar_idleri:
        return
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("UPDATE ihbarlar SET telefon = NULL, eposta = NULL, bildirim_gonderildi = now() WHERE id = ANY(%s)",
                    (list(ihbar_idleri),))
    conn.close()


def eski_telefonlari_sil(gun=TELEFON_SAKLAMA_GUN):
    """İş hiç kapanmazsa numara `gun` gün sonra silinir."""
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("UPDATE ihbarlar SET telefon = NULL, eposta = NULL WHERE (telefon IS NOT NULL OR eposta IS NOT NULL) "
                    "AND olusturma_zamani < now() - make_interval(days => %s)", (gun,))
        n = cur.rowcount
    conn.close()
    return n


def yakin_cozulen(sinif, enlem, boylam, gun=YAKIN_COZULEN_GUN, yaricap_m=TEKILLESTIRME_YARICAPI_M):
    """Aynı kategoride, yaricap_m içinde, son `gun` günde düzeltilmiş en yeni küme.

    Aynı noktada zaten açık bir küme varsa None döner (yeni ihbar o kümeye eklenir).
    """
    kategori = KATEGORI.get(sinif)
    if kategori is None:
        return None
    with baglan() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, cozulme_zamani, sinif,
                   ROUND(ST_Distance(merkez, ST_SetSRID(ST_MakePoint(%(b)s, %(e)s), 4326)::geography))::int
            FROM kumeler
            WHERE kategori = %(k)s AND durum = 'kapali' AND cozulme_zamani IS NOT NULL
              AND cozulme_zamani >= now() - make_interval(days => %(g)s)
              AND ST_DWithin(merkez, ST_SetSRID(ST_MakePoint(%(b)s, %(e)s), 4326)::geography, %(r)s)
              AND NOT EXISTS (
                  SELECT 1 FROM kumeler a
                  WHERE a.kategori = %(k)s AND a.durum = 'acik'
                    AND ST_DWithin(a.merkez, ST_SetSRID(ST_MakePoint(%(b)s, %(e)s), 4326)::geography, %(r)s))
            ORDER BY cozulme_zamani DESC
            LIMIT 1
            """,
            {"k": kategori, "b": boylam, "e": enlem, "g": gun, "r": yaricap_m},
        )
        satir = cur.fetchone()
    conn.close()
    if satir is None:
        return None
    return {"kume_id": satir[0], "cozulme_zamani": satir[1].isoformat(), "sinif": satir[2], "mesafe_m": satir[3]}
