"""Kamera incelemesi (kamyon / saha kameraları, haftalık toplu tarama) için GIS yardımcıları.

ayni_kaynak_yakinda_var(kaynak_id, sinif, enlem, boylam, gun=7) -> bool
    Aynı kamera aynı arızayı her geçişte yeniden görür. Aynı kaynaktan, aynı kategoride,
    15 m içindeki açık kümeye son `gun` günde zaten ihbar düştüyse True: yeni ihbar eklenmez,
    böylece bildirim sayısı ve öncelik skoru tek bir kamyonun her gün geçmesiyle şişmez.
"""
if __package__:
    from .kumeleme import KATEGORI, TEKILLESTIRME_YARICAPI_M
    from .veritabani import baglan
else:
    from kumeleme import KATEGORI, TEKILLESTIRME_YARICAPI_M
    from veritabani import baglan

AYNI_KAYNAK_GUN = 7


def ayni_kaynak_yakinda_var(kaynak_id, sinif, enlem, boylam, gun=AYNI_KAYNAK_GUN,
                            yaricap_m=TEKILLESTIRME_YARICAPI_M):
    kategori = KATEGORI.get(sinif)
    if kategori is None or not kaynak_id:
        return False
    with baglan() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM ihbarlar i JOIN kumeler k ON k.id = i.kume_id
                WHERE i.kaynak_id = %(kid)s AND k.kategori = %(kat)s AND k.durum = 'acik'
                  AND i.olusturma_zamani >= now() - make_interval(days => %(g)s)
                  AND ST_DWithin(k.merkez, ST_SetSRID(ST_MakePoint(%(b)s, %(e)s), 4326)::geography, %(r)s))
            """,
            {"kid": kaynak_id, "kat": kategori, "g": gun, "b": boylam, "e": enlem, "r": yaricap_m},
        )
        var = cur.fetchone()[0]
    conn.close()
    return bool(var)
