"""Belediye paneli için dönemlik (varsayılan haftalık) analiz ve kümeye girmeyen ihbarların kaydı.

kumelenmeyen_kaydet(kayit)                   -> None
    Elenen / incelemeye düşen ihbarı kumelenmeyen_ihbarlar tablosuna yazar (ihbar_no tekrar gelirse günceller).
kumelenmeyen_listele(durum="bekliyor")       -> [dict]   en yeni önce
kumelenmeyen_karar(ihbar_no, durum)          -> bool     bekliyor -> onaylandi | reddedildi | kapandi
analiz(gun=7)                                -> dict     sözleşme: SOZLESME.md "Haftalık analiz"
"""
import json
from datetime import datetime, timedelta, timezone

if __package__:
    from .veritabani import baglan
else:
    from veritabani import baglan

TR = timezone(timedelta(hours=3))
YZ_NEDENLERI = ("yapay_zeka", "yapay_zeka_suphesi")


def kumelenmeyen_kaydet(k):
    with baglan() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO kumelenmeyen_ihbarlar (ihbar_no, neden, kaynak, sinif, aciklama, foto_yolu, yz_kontrol,
                                               vatandas_id, konum)
            VALUES (%(no)s, %(neden)s, %(kaynak)s, %(sinif)s, %(aciklama)s, %(foto)s, %(yz)s, %(vid)s,
                    ST_SetSRID(ST_MakePoint(%(b)s, %(e)s), 4326)::geography)
            ON CONFLICT (ihbar_no) DO UPDATE SET neden = EXCLUDED.neden, yz_kontrol = EXCLUDED.yz_kontrol
            """,
            {"no": k["ihbar_no"], "neden": k["neden"], "kaynak": k.get("kaynak") or "vatandas",
             "sinif": k.get("sinif"), "aciklama": k.get("aciklama"), "foto": k.get("foto_yolu"),
             "yz": json.dumps(k["yz_kontrol"]) if k.get("yz_kontrol") else None,
             "vid": k.get("vatandas_id"), "e": k["enlem"], "b": k["boylam"]})


def kumelenmeyen_listele(durum="bekliyor"):
    with baglan() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT ihbar_no, neden, kaynak, sinif, aciklama, foto_yolu, yz_kontrol, inceleme_durumu,
                   ST_Y(konum::geometry) AS enlem, ST_X(konum::geometry) AS boylam,
                   olusturma_zamani, karar_zamani
            FROM kumelenmeyen_ihbarlar
            WHERE (%(d)s::text IS NULL OR inceleme_durumu = %(d)s)
            ORDER BY olusturma_zamani DESC LIMIT 500
            """, {"d": durum})
        alanlar = [c.name for c in cur.description]
        satirlar = [dict(zip(alanlar, r)) for r in cur.fetchall()]
    for s in satirlar:
        for z in ("olusturma_zamani", "karar_zamani"):
            if s[z] is not None:
                s[z] = s[z].isoformat()
    return satirlar


def kumelenmeyen_karar(ihbar_no, durum):
    with baglan() as conn, conn.cursor() as cur:
        cur.execute(
            """
            UPDATE kumelenmeyen_ihbarlar SET inceleme_durumu = %(d)s, karar_zamani = now()
            WHERE ihbar_no = %(no)s AND inceleme_durumu = 'bekliyor'
            """, {"d": durum, "no": ihbar_no})
        return cur.rowcount == 1


def analiz(gun=7):
    """Son `gun` gün: kaç ihbar geldi, kaç iş açıldı/çözüldü, şu an kaç iş açık, kaç ihbar elendi."""
    p = {"g": gun}
    with baglan() as conn, conn.cursor() as cur:
        def tek(sql):
            cur.execute(sql, p)
            return cur.fetchone()

        def cok(sql):
            cur.execute(sql, p)
            alanlar = [c.name for c in cur.description]
            return [dict(zip(alanlar, r)) for r in cur.fetchall()]

        donem = "now() - make_interval(days => %(g)s)"
        (kumeli,) = tek(f"SELECT count(*) FROM ihbarlar WHERE olusturma_zamani >= {donem}")
        nedenler = {r["neden"]: r["n"] for r in cok(f"""SELECT neden, count(*) AS n FROM kumelenmeyen_ihbarlar
                                                      WHERE olusturma_zamani >= {donem} GROUP BY neden""")}
        kaynaklar = {r["kaynak"]: r["n"] for r in cok(f"""
            SELECT kaynak, count(*) AS n FROM (
                SELECT kaynak FROM ihbarlar WHERE olusturma_zamani >= {donem}
                UNION ALL SELECT kaynak FROM kumelenmeyen_ihbarlar
                    WHERE olusturma_zamani >= {donem} AND inceleme_durumu <> 'onaylandi') t
            GROUP BY kaynak""")}
        yeni_is, cozulen_is, ort_saat = tek(f"""
            SELECT count(*) FILTER (WHERE olusturma_zamani >= {donem}),
                   count(*) FILTER (WHERE cozulme_zamani >= {donem}),
                   round(avg(EXTRACT(EPOCH FROM cozulme_zamani - olusturma_zamani) / 3600.0)
                         FILTER (WHERE cozulme_zamani >= {donem})::numeric, 1)
            FROM kumeler""")
        acik = {r["seviye"]: r["n"] for r in cok("""
            SELECT oncelik_seviyesi AS seviye, count(*) AS n FROM kumeler WHERE durum = 'acik'
            GROUP BY oncelik_seviyesi""")}
        birimler = cok(f"""
            SELECT birim,
                   count(*) FILTER (WHERE olusturma_zamani >= {donem}) AS yeni_is,
                   count(*) FILTER (WHERE cozulme_zamani >= {donem})   AS cozulen_is,
                   count(*) FILTER (WHERE durum = 'acik')              AS acik_is,
                   count(*) FILTER (WHERE durum = 'acik' AND oncelik_seviyesi = 'P1') AS acil_acik,
                   round(avg(EXTRACT(EPOCH FROM cozulme_zamani - olusturma_zamani) / 3600.0)
                         FILTER (WHERE cozulme_zamani >= {donem})::numeric, 1) AS ortalama_cozum_saat
            FROM kumeler GROUP BY birim ORDER BY acik_is DESC, birim""")
        gunluk = cok("""
            WITH gunler AS (
                SELECT generate_series((now() AT TIME ZONE 'Europe/Istanbul')::date - (%(g)s - 1),
                                       (now() AT TIME ZONE 'Europe/Istanbul')::date, interval '1 day')::date AS tarih)
            SELECT g.tarih,
                   (SELECT count(*) FROM ihbarlar i
                     WHERE (i.olusturma_zamani AT TIME ZONE 'Europe/Istanbul')::date = g.tarih)
                 + (SELECT count(*) FROM kumelenmeyen_ihbarlar u
                     WHERE (u.olusturma_zamani AT TIME ZONE 'Europe/Istanbul')::date = g.tarih
                       AND u.inceleme_durumu <> 'onaylandi') AS gelen,
                   (SELECT count(*) FROM kumeler k
                     WHERE (k.cozulme_zamani AT TIME ZONE 'Europe/Istanbul')::date = g.tarih) AS cozulen,
                   (SELECT count(*) FROM kumelenmeyen_ihbarlar u
                     WHERE (u.olusturma_zamani AT TIME ZONE 'Europe/Istanbul')::date = g.tarih
                       AND u.neden IN ('yapay_zeka', 'yapay_zeka_suphesi')) AS yapay_zeka
            FROM gunler g ORDER BY g.tarih""")
        # onaylanıp işe dönüşen ihbar ihbarlar tablosunda zaten sayılıyor; gelen sayısına ikinci kez girmesin
        (kumelenmeyen,) = tek(f"""SELECT count(*) FROM kumelenmeyen_ihbarlar
                                 WHERE olusturma_zamani >= {donem} AND inceleme_durumu <> 'onaylandi'""")
        bekleyen = tek("SELECT count(*) FROM kumelenmeyen_ihbarlar WHERE inceleme_durumu = 'bekliyor'")[0]
        (yz_gecen,) = tek(f"""SELECT count(*) FROM ihbarlar WHERE olusturma_zamani >= {donem}
                              AND sahte_kontrol -> 'yapay_zeka' ->> 'karar' = 'supheli'""")

    for r in gunluk:
        r["tarih"] = r["tarih"].isoformat()
    for b in birimler:
        b["ortalama_cozum_saat"] = float(b["ortalama_cozum_saat"]) if b["ortalama_cozum_saat"] is not None else None
    simdi = datetime.now(TR)
    return {
        "donem": {"gun": gun, "baslangic": (simdi - timedelta(days=gun)).isoformat(), "bitis": simdi.isoformat()},
        "ozet": {
            "gelen_ihbar": kumeli + kumelenmeyen,
            "vatandas_ihbari": kaynaklar.get("vatandas", 0),
            "kamera_tespiti": sum(v for k, v in kaynaklar.items() if k != "vatandas"),
            "ise_donusen_ihbar": kumeli,
            "yeni_is": yeni_is,
            "cozulen_is": cozulen_is,
            "acik_is": sum(acik.values()),
            "acik_is_oncelik": {"P1": acik.get("P1", 0), "P2": acik.get("P2", 0), "P3": acik.get("P3", 0)},
            "ortalama_cozum_saat": float(ort_saat) if ort_saat is not None else None,
            "yapay_zeka_elenen": nedenler.get("yapay_zeka", 0),
            "yapay_zeka_suphesi": nedenler.get("yapay_zeka_suphesi", 0),
            "inceleme_bekleyen": bekleyen,
        },
        "kaynaklar": kaynaklar,
        "kumelenmeyen_nedenleri": nedenler,
        "birimler": birimler,
        "gunluk": gunluk,
        "not": None if not yz_gecen else f"{yz_gecen} ihbar incelemede onaylanıp işe dönüştürüldü (yapay zekâ şüphesi vardı).",
    }
