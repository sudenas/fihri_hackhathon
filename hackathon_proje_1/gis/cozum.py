"""Düzeltildi akışı (Kişi 3 katmanı): kümeyi çözüldü olarak kapatma ve yakında düzeltilmiş küme arama.

kumeyi_coz(kume_id, cozum_notu)            -> dict | None
bildirim_gonderildi_isaretle(ihbar_idleri)  -> None
yakinda_duzeltilmis(sinif, enlem, boylam)   -> dict | None

Telefon numarası yalnızca kumeyi_coz'un dönüşünde (bildirim göndermek için) yer alır;
panel sorguları (sorgular.py) telefonu hiç okumaz.
"""
if __package__:
    from .kumeleme import KATEGORI, TEKILLESTIRME_YARICAPI_M
    from .veritabani import baglan
else:
    from kumeleme import KATEGORI, TEKILLESTIRME_YARICAPI_M
    from veritabani import baglan

YAKIN_DUZELTME_GUN = 14


def kumeyi_coz(kume_id, cozum_notu=None):
    """Kümeyi kapatır (durum='kapali', cozulme_zamani=now()).

    Dönüş: {"kume_id", "cozulme_zamani", "zaten_kapaliydi", "sinif", "birim",
            "bildirilecekler": [{"ihbar_id", "telefon"}]}  ya da küme yoksa None.
    bildirilecekler: telefon bırakıp izin veren ve henüz bildirim almamış ihbarlar.
    """
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("SELECT durum, cozulme_zamani FROM kumeler WHERE id = %s FOR UPDATE", (kume_id,))
        satir = cur.fetchone()
        if satir is None:
            bildirilecekler = None
        else:
            zaten = satir[0] == "kapali"
            cur.execute(
                """
                UPDATE kumeler SET durum = 'kapali',
                       cozulme_zamani = COALESCE(cozulme_zamani, now()),
                       cozum_notu = COALESCE(%s, cozum_notu),
                       guncelleme_zamani = now()
                WHERE id = %s
                RETURNING cozulme_zamani, sinif, birim
                """,
                (cozum_notu or None, kume_id),
            )
            cozulme, sinif, birim = cur.fetchone()
            cur.execute(
                """
                SELECT id, telefon FROM ihbarlar
                WHERE kume_id = %s AND bildirim_izni AND telefon IS NOT NULL AND bildirim_gonderildi IS NULL
                ORDER BY id
                """,
                (kume_id,),
            )
            bildirilecekler = [{"ihbar_id": i, "telefon": t} for i, t in cur.fetchall()]
    conn.close()
    if bildirilecekler is None:  # küme yok: bağlantı with bloğu bitince kapatılır (#19 düzeltmesi)
        return None
    return {"kume_id": kume_id, "cozulme_zamani": cozulme.isoformat(), "zaten_kapaliydi": zaten,
            "sinif": sinif, "birim": birim, "bildirilecekler": bildirilecekler}


def bildirim_gonderildi_isaretle(ihbar_idleri):
    if not ihbar_idleri:
        return
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("UPDATE ihbarlar SET bildirim_gonderildi = now() WHERE id = ANY(%s)", (list(ihbar_idleri),))
    conn.close()


def yakinda_duzeltilmis(sinif, enlem, boylam, gun=YAKIN_DUZELTME_GUN, yaricap_m=TEKILLESTIRME_YARICAPI_M):
    """Aynı kategoride, yaricap_m içinde, son `gun` günde düzeltilmiş en yeni kümeyi bulur.

    Aynı noktada zaten açık bir küme varsa None döner (yeni ihbar o kümeye eklenir).
    Dönüş: {"kume_id", "cozulme_zamani", "sinif", "mesafe_m"} ya da None.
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
              -- aynı noktada zaten açık iş varsa (ör. yeniden bozulma bildirilmiş) soru sorulmaz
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
