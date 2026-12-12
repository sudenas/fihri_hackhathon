"""Adım 7: Yoğun arıza bölgeleri (DBSCAN, haversine).

DBSCAN açık kümelerin merkezleri üzerinde çalışır: aynı arızaya gelen tekrar bildirimler zaten
tek kümede olduğundan, bir bölge "en az MIN_ARIZA farklı arıza" anlamına gelir.
Panel için GeoJSON FeatureCollection döner; her bölge, içindeki noktaların dışbükey zarfının
TAMPON_M metre genişletilmiş hâlidir (Polygon).
"""
import json

import numpy as np
from sklearn.cluster import DBSCAN

if __package__:  # paket olarak yüklenince eksik bağımlılık gerçek adıyla görünsün (#6)
    from .veritabani import baglan
else:  # gis/ içinden çalıştırılınca
    from veritabani import baglan

DUNYA_YARICAPI_M = 6_371_000
YARICAP_M = 75     # iki arıza bu mesafedeyse komşu sayılır
MIN_ARIZA = 3      # bir bölge için en az bu kadar farklı arıza (küme)
TAMPON_M = 20      # bölge poligonunun noktalardan taşma payı


def yogun_bolgeler(birim=None, yaricap_m=YARICAP_M, min_ariza=MIN_ARIZA):
    """Açık kümelerde yoğun arıza bölgelerini bulur, GeoJSON FeatureCollection (dict) döndürür.

    birim verilirse yalnızca o birimin kümeleri kullanılır.
    """
    with baglan() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, ST_Y(merkez::geometry), ST_X(merkez::geometry)
            FROM kumeler
            WHERE durum = 'acik' AND (%(birim)s IS NULL OR birim = %(birim)s)
            """,
            {"birim": birim},
        )
        satirlar = cur.fetchall()
        if len(satirlar) < min_ariza:
            return {"type": "FeatureCollection", "features": []}

        kume_idler = np.array([s[0] for s in satirlar])
        koordinatlar = np.radians([[s[1], s[2]] for s in satirlar])  # haversine: [enlem, boylam] radyan
        etiketler = DBSCAN(
            eps=yaricap_m / DUNYA_YARICAPI_M, min_samples=min_ariza,
            metric="haversine", algorithm="ball_tree",
        ).fit_predict(koordinatlar)

        ozellikler = []
        for etiket in sorted(set(etiketler) - {-1}):
            idler = kume_idler[etiketler == etiket].tolist()
            cur.execute(
                """
                SELECT ST_AsGeoJSON(ST_Buffer(ST_ConvexHull(ST_Collect(merkez::geometry))::geography,
                                              %(tampon)s)),
                       ST_Y(ST_Centroid(ST_Collect(merkez::geometry))),
                       ST_X(ST_Centroid(ST_Collect(merkez::geometry))),
                       SUM(bildirim_sayisi), MAX(oncelik_skoru),
                       COUNT(*) FILTER (WHERE oncelik_seviyesi = 'P1'),
                       jsonb_object_agg(kategori, n)
                FROM kumeler
                JOIN (SELECT kategori AS k2, COUNT(*) AS n FROM kumeler
                      WHERE id = ANY(%(idler)s) GROUP BY kategori) say ON say.k2 = kumeler.kategori
                WHERE id = ANY(%(idler)s)
                """,
                {"tampon": TAMPON_M, "idler": idler},
            )
            geom, m_enlem, m_boylam, bildirim, en_yuksek, p1, kategoriler = cur.fetchone()
            ozellikler.append({
                "type": "Feature",
                "geometry": json.loads(geom),
                "properties": {
                    "bolge_id": int(etiket) + 1,
                    "ariza_sayisi": len(idler),
                    "bildirim_sayisi": int(bildirim),
                    "en_yuksek_oncelik_skoru": en_yuksek,
                    "p1_sayisi": p1,
                    "kategoriler": kategoriler,
                    "merkez": [m_boylam, m_enlem],
                    "kume_idler": idler,
                },
            })
    conn.close()
    ozellikler.sort(key=lambda f: (-f["properties"]["ariza_sayisi"], -f["properties"]["en_yuksek_oncelik_skoru"]))
    return {"type": "FeatureCollection", "features": ozellikler}


if __name__ == "__main__":
    print(json.dumps(yogun_bolgeler(), ensure_ascii=False, indent=2))
