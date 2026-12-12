"""Kişi 3 modülü: ihbarı kaydeder ve 15 m içindeki aynı türden açık kümeyle birleştirir.

Sözleşme: kaydet_ve_kumele(ihbar) -> dict
Backend (backend/app/moduller.py) buradan şunları içe aktarır:
    kaydet_ve_kumele, kumeleri_listele, kume_getir
Her ihbardan sonra kümenin kritik yakınlık puanı, kök neden uyarıları ve öncelik skoru
yeniden hesaplanıp kumeler tablosuna yazılır.
"""
import json

# Paket olarak yüklenince (backend) eksik bağımlılık (ör. psycopg2) gerçek adıyla görünsün (#6)
if __package__:
    from .veritabani import baglan
    from .sorgular import kume_detay, kumeleri_listele
else:  # gis/ içinden çalıştırılınca
    from veritabani import baglan
    from sorgular import kume_detay, kumeleri_listele

# Backend (backend/app/moduller.py) bu üç adı buradan içe aktarır
__all__ = ["kaydet_ve_kumele", "kumeleri_listele", "kume_getir"]

TEKILLESTIRME_YARICAPI_M = 15

# YOLO sınıfı (ve vatandaşın seçtiği tikali_mazgal) -> ana kategori
KATEGORI = {
    "cukur_yuzeysel": "cukur",
    "cukur_orta": "cukur",
    "cukur_derin_cokme": "cukur",
    "su_arizasi": "su",
    "elektrik_arizasi": "elektrik",
    "kaldirim_tabela_hasari": "kaldirim_tabela",
    "tikali_mazgal": "mazgal",  # YOLO'da yok; vatandaş seçer. Su arızasıyla tekilleşmez, kök neden sayılmaz
}

# Ana kategori -> sorumlu birim
BIRIM = {
    "cukur": "Fen İşleri Müdürlüğü",
    "kaldirim_tabela": "Fen İşleri Müdürlüğü",
    "su": "Su ve Kanalizasyon İdaresi",
    "mazgal": "Su ve Kanalizasyon İdaresi",
    "elektrik": "Elektrik / Aydınlatma Birimi",
}


# Kritik nokta yakınlık eşikleri: (en fazla metre, puan). Ana yol daha düşük ağırlıklı.
YAKINLIK_ESIKLERI = {
    "nokta": [(50, 20), (150, 15), (300, 10), (500, 5)],   # hastane, okul, itfaiye
    "ana_yol": [(15, 10), (50, 5)],
}


def _esik_puani(mesafe, esikler):
    for sinir, puan in esikler:
        if mesafe <= sinir:
            return puan
    return 0


def _kritik_yakinlik(cur, kume_id):
    """Küme merkezine en yakın kritik nokta ve ana yola göre 0-20 puan hesaplar, kümeye yazar."""
    cur.execute(
        """
        SELECT (k.tur = 'ana_yol') AS yol_mu, MIN(ST_Distance(k.geom, c.merkez))
        FROM kritik_noktalar k, kumeler c
        WHERE c.id = %s AND ST_DWithin(k.geom, c.merkez, 500)
        GROUP BY yol_mu
        """,
        (kume_id,),
    )
    puan = 0
    for yol_mu, mesafe in cur.fetchall():
        esikler = YAKINLIK_ESIKLERI["ana_yol" if yol_mu else "nokta"]
        puan = max(puan, _esik_puani(mesafe, esikler))
    cur.execute("UPDATE kumeler SET kritik_yakinlik_puani = %s WHERE id = %s", (puan, kume_id))
    return puan


KOK_NEDEN_YARICAPI_M = 20


def _kok_neden_guncelle(cur, kume_id):
    """Çukur kümesinin 20 m içinde açık su kümesi varsa uyarı yazar; uyarı listesini döndürür."""
    cur.execute(
        """
        SELECT ROUND(ST_Distance(s.merkez, c.merkez))::int
        FROM kumeler c JOIN kumeler s
          ON s.kategori = 'su' AND s.durum = 'acik'
         AND ST_DWithin(s.merkez, c.merkez, %s)
        WHERE c.id = %s AND c.kategori = 'cukur'
        ORDER BY ST_Distance(s.merkez, c.merkez)
        LIMIT 1
        """,
        (KOK_NEDEN_YARICAPI_M, kume_id),
    )
    satir = cur.fetchone()
    uyarilar = [f"Önce SKİ kontrolü: {satir[0]} m yakında açık su arızası"] if satir else []
    cur.execute("UPDATE kumeler SET kok_neden_uyarilari = %s WHERE id = %s", (uyarilar, kume_id))
    return uyarilar


def _komsu_cukurlari_guncelle(cur, su_kume_id):
    """Yeni/kaymış su kümesinin 20 m içindeki açık çukur kümelerinin uyarısını yeniler."""
    cur.execute(
        """
        SELECT c.id FROM kumeler c, kumeler s
        WHERE s.id = %s AND c.kategori = 'cukur' AND c.durum = 'acik'
          AND ST_DWithin(c.merkez, s.merkez, %s)
        """,
        (su_kume_id, KOK_NEDEN_YARICAPI_M),
    )
    return [c for (c,) in cur.fetchall() if _kok_neden_guncelle(cur, c)]


# Her durumda bildirim gönderilecek sınıflar (skordan bağımsız)
HER_ZAMAN_BILDIR = {"elektrik_arizasi", "cukur_derin_cokme"}


def tekrar_puani(bildirim_sayisi):
    """Tekrar eden bildirim puanı (0-25): her ek bildirim +5."""
    return min(25, max(0, (bildirim_sayisi - 1) * 5))


def oncelik_seviyesi(skor, sinif=None):
    """P1 >= 75, P2 50-74, P3 < 50. HER_ZAMAN_BILDIR sınıfları en az P2 (#20): anında bildirim
    giden bir iş panelde "Planlı" görünmesin."""
    seviye = "P1" if skor >= 75 else "P2" if skor >= 50 else "P3"
    return "P2" if seviye == "P3" and sinif in HER_ZAMAN_BILDIR else seviye


def _oncelik_guncelle(cur, kume_id):
    """hasar (0-40) + tekrar (0-25) + kritik yakınlık (0-20) + aciliyet (0-15) -> 0-100; kümeye yazar."""
    cur.execute(
        "SELECT sinif, bildirim_sayisi, hasar_siddeti_puani, kritik_yakinlik_puani, aciliyet_puani "
        "FROM kumeler WHERE id = %s",
        (kume_id,),
    )
    sinif, n, hasar, yakinlik, aciliyet = cur.fetchone()
    skor = (min(40, max(0, hasar)) + tekrar_puani(n)
            + min(20, max(0, yakinlik)) + min(15, max(0, aciliyet)))
    seviye = oncelik_seviyesi(skor, sinif)
    cur.execute(
        "UPDATE kumeler SET oncelik_skoru = %s, oncelik_seviyesi = %s WHERE id = %s",
        (skor, seviye, kume_id),
    )
    return skor, seviye, skor >= 75 or sinif in HER_ZAMAN_BILDIR


def _yakin_acik_kume(cur, kategori, enlem, boylam):
    """Aynı kategoride, 15 m içindeki en yakın açık kümeyi bulur (yoksa None)."""
    cur.execute(
        """
        SELECT id, bildirim_sayisi, hasar_siddeti_puani
        FROM kumeler
        WHERE kategori = %s
          AND durum = 'acik'
          AND ST_DWithin(merkez, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, %s)
        ORDER BY ST_Distance(merkez, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography)
        LIMIT 1
        FOR UPDATE
        """,
        (kategori, boylam, enlem, TEKILLESTIRME_YARICAPI_M, boylam, enlem),
    )
    return cur.fetchone()


def _yeni_kume_ac(cur, ihbar, kategori, birim):
    cur.execute(
        """
        INSERT INTO kumeler (kategori, sinif, birim, merkez, bildirim_sayisi,
                             hasar_siddeti_puani, aciliyet_puani, tadilat_talimati, onceki_kume_id)
        VALUES (%s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, 1, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            kategori,
            ihbar["sinif"],
            birim,
            ihbar["boylam"],
            ihbar["enlem"],
            ihbar.get("hasar_siddeti_puani", 0),
            ihbar.get("aciliyet_puani", 0),
            ihbar.get("tadilat_talimati"),
            ihbar.get("onceki_kume_id"),
        ),
    )
    return cur.fetchone()[0]


def _kumeye_ekle(cur, kume_id, eski_sayi, eski_hasar, ihbar):
    """Sayacı 1 artırır, merkezi ağırlıklı ortalamayla kaydırır, en ağır hasarı korur."""
    n = eski_sayi
    yeni_hasar = ihbar.get("hasar_siddeti_puani", 0)
    daha_agir = yeni_hasar > eski_hasar
    cur.execute(
        """
        UPDATE kumeler SET
            bildirim_sayisi = bildirim_sayisi + 1,
            merkez = ST_SetSRID(ST_MakePoint(
                        (ST_X(merkez::geometry) * %(n)s + %(boylam)s) / (%(n)s + 1),
                        (ST_Y(merkez::geometry) * %(n)s + %(enlem)s) / (%(n)s + 1)
                     ), 4326)::geography,
            hasar_siddeti_puani = GREATEST(hasar_siddeti_puani, %(hasar)s),
            aciliyet_puani      = GREATEST(aciliyet_puani, %(aciliyet)s),
            sinif            = CASE WHEN %(daha_agir)s THEN %(sinif)s ELSE sinif END,
            tadilat_talimati = CASE WHEN %(daha_agir)s THEN %(talimat)s ELSE tadilat_talimati END,
            guncelleme_zamani = now()
        WHERE id = %(id)s
        RETURNING bildirim_sayisi
        """,
        {
            "n": n,
            "boylam": ihbar["boylam"],
            "enlem": ihbar["enlem"],
            "hasar": yeni_hasar,
            "aciliyet": ihbar.get("aciliyet_puani", 0),
            "daha_agir": daha_agir,
            "sinif": ihbar["sinif"],
            "talimat": ihbar.get("tadilat_talimati"),
            "id": kume_id,
        },
    )
    return cur.fetchone()[0]


def _ihbari_kaydet(cur, kume_id, ihbar):
    cur.execute(
        """
        INSERT INTO ihbarlar (kume_id, foto_yolu, aciklama, sinif, guven, bbox, alan_orani,
                              tadilat_talimati, hasar_siddeti_puani, aciliyet_puani,
                              risk_ifadeleri, celiski, celiski_aciklama, derinlik, sahte_kontrol,
                              telefon, eposta, bildirim_izni, kaynak, kaynak_id, cekim_zamani, vatandas_id, konum)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography)
        RETURNING id
        """,
        (
            kume_id,
            ihbar.get("foto_yolu") or ihbar.get("foto_url"),
            ihbar.get("aciklama"),
            ihbar["sinif"],
            ihbar.get("guven"),
            json.dumps(ihbar["bbox"]) if ihbar.get("bbox") is not None else None,
            ihbar.get("alan_orani"),
            ihbar.get("tadilat_talimati"),
            ihbar.get("hasar_siddeti_puani", 0),
            ihbar.get("aciliyet_puani", 0),
            ihbar.get("risk_ifadeleri", []),
            ihbar.get("celiski", False),
            ihbar.get("celiski_aciklama") or None,
            json.dumps(ihbar["derinlik"]) if ihbar.get("derinlik") else None,
            json.dumps(ihbar["sahte_kontrol"]) if ihbar.get("sahte_kontrol") else None,
            ihbar.get("telefon") if ihbar.get("bildirim_izni") else None,
            ihbar.get("eposta") if ihbar.get("bildirim_izni") else None,
            bool(ihbar.get("bildirim_izni") and (ihbar.get("telefon") or ihbar.get("eposta"))),
            ihbar.get("kaynak") or "vatandas",
            ihbar.get("kaynak_id"),
            ihbar.get("cekim_zamani"),
            ihbar.get("vatandas_id"),
            ihbar["boylam"],
            ihbar["enlem"],
        ),
    )
    return cur.fetchone()[0]


def kume_getir(kume_id):
    """Backend uyumluluğu: sorgular.kume_detay ile aynı (küme yoksa None)."""
    return kume_detay(kume_id)


def kaydet_ve_kumele(ihbar):
    """İhbarı kaydeder; 15 m içinde aynı türden açık küme varsa ona bağlar.

    ihbar sözlüğünde en az şunlar olmalı: sinif, enlem, boylam.
    İsteğe bağlı: aciklama, foto_yolu, guven, bbox, alan_orani, tadilat_talimati,
    hasar_siddeti_puani (0-40), aciliyet_puani (0-15), risk_ifadeleri, celiski.
    """
    kategori = KATEGORI.get(ihbar["sinif"])
    if kategori is None:
        raise ValueError(f"Bilinmeyen sınıf: {ihbar['sinif']}")
    birim = BIRIM[kategori]

    with baglan() as conn:
        with conn.cursor() as cur:
            bulunan = _yakin_acik_kume(cur, kategori, ihbar["enlem"], ihbar["boylam"])
            if bulunan:
                kume_id, eski_sayi, eski_hasar = bulunan
                bildirim_sayisi = _kumeye_ekle(cur, kume_id, eski_sayi, eski_hasar, ihbar)
                yeni_mi = False
            else:
                kume_id = _yeni_kume_ac(cur, ihbar, kategori, birim)
                bildirim_sayisi = 1
                yeni_mi = True
            _ihbari_kaydet(cur, kume_id, ihbar)
            kritik_yakinlik_puani = _kritik_yakinlik(cur, kume_id)
            kok_neden_uyarilari = _kok_neden_guncelle(cur, kume_id)
            if kategori == "su":
                _komsu_cukurlari_guncelle(cur, kume_id)
            oncelik_skoru, seviye, bildirim_gonder = _oncelik_guncelle(cur, kume_id)
    conn.close()

    return {
        "kume_id": kume_id,
        "yeni_mi": yeni_mi,
        "bildirim_sayisi": bildirim_sayisi,
        "kritik_yakinlik_puani": kritik_yakinlik_puani,
        "kok_neden_uyarilari": kok_neden_uyarilari,
        "oncelik_skoru": oncelik_skoru,
        "oncelik_seviyesi": seviye,
        "birim": birim,
        "bildirim_gonder": bool(bildirim_gonder or ihbar.get("aninda_bildirim")),
    }
