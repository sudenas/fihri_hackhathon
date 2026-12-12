"""Adım 9: Kişi 1'in API uçları için sorgu fonksiyonları.

GET /kumeler?birim=...   -> kumeleri_listele(birim)
GET /kume/{id}           -> kume_detay(id)
GET /yogun-bolgeler      -> yogun_bolgeler.yogun_bolgeler(birim)  (GeoJSON)

Dönen değerler doğrudan JSON'a çevrilebilir (zamanlar ISO 8601 metin).
"""
import json

if __package__:  # paket olarak yüklenince eksik bağımlılık gerçek adıyla görünsün (#6)
    from . import karbon
    from .veritabani import baglan
else:  # gis/ içinden çalıştırılınca
    import karbon
    from veritabani import baglan

_KUME_ALANLARI = """
    id, kategori, sinif, birim, ST_Y(merkez::geometry) AS enlem, ST_X(merkez::geometry) AS boylam,
    bildirim_sayisi, hasar_siddeti_puani, aciliyet_puani, kritik_yakinlik_puani,
    oncelik_skoru, oncelik_seviyesi, tadilat_talimati, kok_neden_uyarilari, durum,
    olusturma_zamani, guncelleme_zamani, cozulme_zamani, cozum_notu, onceki_kume_id,
    (SELECT o.cozulme_zamani FROM kumeler o WHERE o.id = kumeler.onceki_kume_id) AS onceki_cozulme_zamani,
    (SELECT count(*) FROM ihbarlar i WHERE i.kume_id = kumeler.id
        AND (i.telefon IS NOT NULL OR i.eposta IS NOT NULL)
        AND i.bildirim_izni AND i.bildirim_gonderildi IS NULL)::int AS telefon_sayisi,
    (SELECT count(*) FROM ihbarlar i WHERE i.kume_id = kumeler.id AND i.kaynak <> 'vatandas')::int
        AS kamera_ihbar_sayisi,
    ARRAY(SELECT DISTINCT i.kaynak FROM ihbarlar i WHERE i.kume_id = kumeler.id ORDER BY 1) AS kaynaklar
"""  # telefon numarasının kendisi hiçbir panel çıktısına girmez (KVKK), yalnızca sayısı


def _sozluk(cur, satir):
    d = dict(zip([c.name for c in cur.description], satir))
    for anahtar, deger in d.items():
        if hasattr(deger, "isoformat"):
            d[anahtar] = deger.isoformat()
    return d


def _kume_sozlugu(cur, satir):
    d = _sozluk(cur, satir)
    d["kume_id"] = d["id"]  # backend'in sahte modülüyle aynı anahtar
    return d


def kumeleri_listele(birim=None, durum="acik"):
    """Kümeleri öncelik skoruna göre (yüksekten düşüğe) listeler.

    birim: None ise tüm birimler. durum: 'acik', 'kapali' ya da None (hepsi).
    """
    with baglan() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {_KUME_ALANLARI}
            FROM kumeler
            WHERE (%(birim)s IS NULL OR birim = %(birim)s)
              AND (%(durum)s IS NULL OR durum = %(durum)s)
            ORDER BY CASE WHEN %(durum)s = 'kapali' THEN cozulme_zamani END DESC NULLS LAST,
                     oncelik_skoru DESC, bildirim_sayisi DESC, guncelleme_zamani DESC
            """,
            {"birim": birim, "durum": durum},
        )
        sonuc = [_kume_sozlugu(cur, s) for s in cur.fetchall()]
    conn.close()
    return sonuc


def kume_detay(kume_id):
    """Küme + ihbarları + en yakın kritik nokta + karbon (çukurlarda). Küme yoksa None."""
    with baglan() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT {_KUME_ALANLARI} FROM kumeler WHERE id = %s", (kume_id,))
        satir = cur.fetchone()
        if satir is None:
            return None
        kume = _kume_sozlugu(cur, satir)

        cur.execute(
            """
            SELECT id, foto_yolu, aciklama, sinif, guven, bbox, alan_orani, tadilat_talimati,
                   hasar_siddeti_puani, aciliyet_puani, risk_ifadeleri, celiski,
                   celiski_aciklama, derinlik, sahte_kontrol,
                   ((telefon IS NOT NULL OR eposta IS NOT NULL) AND bildirim_izni) AS telefon_var, bildirim_gonderildi,
                   kaynak, kaynak_id, cekim_zamani,
                   ST_Y(konum::geometry) AS enlem, ST_X(konum::geometry) AS boylam, olusturma_zamani
            FROM ihbarlar WHERE kume_id = %s ORDER BY olusturma_zamani, id
            """,
            (kume_id,),
        )
        kume["ihbarlar"] = [_sozluk(cur, s) for s in cur.fetchall()]
        for ihbar in kume["ihbarlar"]:
            ihbar["foto_url"] = ihbar["foto_yolu"]  # backend/panel bu adı kullanır

        cur.execute(
            """
            SELECT k.tur, k.ad, ROUND(ST_Distance(k.geom, c.merkez))::int AS mesafe_m
            FROM kritik_noktalar k, kumeler c
            WHERE c.id = %s AND k.tur <> 'ana_yol' AND ST_DWithin(k.geom, c.merkez, 500)
            ORDER BY ST_Distance(k.geom, c.merkez)
            LIMIT 1
            """,
            (kume_id,),
        )
        en_yakin = cur.fetchone()
        kume["en_yakin_kritik_nokta"] = _sozluk(cur, en_yakin) if en_yakin else None
    conn.close()
    # Karbon (iklim görevi C): kümedeki en büyük derinlik ölçümü (Kişi 1 derinlik modeli) ya da varsayılan alan
    olcumler = [i["derinlik"]["malzeme_kg"] for i in kume["ihbarlar"]
                if isinstance(i.get("derinlik"), dict) and isinstance(i["derinlik"].get("malzeme_kg"), (int, float))]
    kume["karbon"] = karbon.kume_karbonu(kume["sinif"], max(olcumler) if olcumler else None)
    return kume


def kritik_noktalar(yollar_dahil=False):
    """Kritik noktalar GeoJSON FeatureCollection olarak (varsayılan: yalnızca hastane/okul/itfaiye)."""
    with baglan() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT tur, ad, ST_AsGeoJSON(geom) FROM kritik_noktalar
            WHERE %s OR tur <> 'ana_yol'
            """,
            (yollar_dahil,),
        )
        ozellikler = [{"type": "Feature", "properties": {"tur": tur, "ad": ad}, "geometry": json.loads(g)}
                      for tur, ad, g in cur.fetchall()]
    conn.close()
    return {"type": "FeatureCollection", "features": ozellikler}


if __name__ == "__main__":
    liste = kumeleri_listele()
    print(f"{len(liste)} açık küme; en öncelikli:")
    if liste:
        print(json.dumps(kume_detay(liste[0]["id"]), ensure_ascii=False, indent=2))
