"""İklim katmanı (Kişi 3): iklim/risk.py modellerini veritabanına, panele ve haftalık analize bağlar.

iklim_riski(senaryo=None)        -> dict   GET /panel/iklim (bozulma + sel riski, 1 saat önbellek)
saganak_oncesi_noktalar(limit)   -> [dict] sel uyarısında "yağmurdan önce açılacak mazgallar"
donem_verisi(gun)                -> dict   haftalık analiz için veritabanı kısmı (su ihbarları, karbon)
iklim_analizi(gun, donem=None)   -> dict   haftalık analizin "iklim" bölümü (sözleşme: SOZLESME.md)

Kurallar: öncelik skoru değişmez (iklim bilgisi yalnızca gösterilir); telefon vb. kişisel veri girmez;
ağ ya da model yoksa IklimHatasi (uç 503 döner) ya da analizde {"hata": ...}, çökme yok.

Modül içe aktarılırken yalnızca standart kütüphane yüklenir: iklim/risk.py (pandas, joblib, requests)
ve veritabanı ilk kullanımda yüklenir.
"""
import copy
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

if __package__:
    from . import karbon
else:
    import karbon

SURE_SN = 3600          # Open-Meteo her istekte çağrılmaz
HATA_SURE_SN = 60       # ağ yokken her panel isteği 20 sn beklemesin
YAGISLI_GUN_MM = 1.0
TR = timezone(timedelta(hours=3))

_onbellek = {}
_kilit = threading.Lock()


class IklimHatasi(Exception):
    """İklim verisi alınamadı (ağ yok, model dosyası yok, scikit-learn sürümü farklı, paket eksik)."""


def _risk():
    """iklim/risk.py modülü. Proje kökü yolda yoksa eklenir (gis/ içinden çalıştırma)."""
    kok = str(Path(__file__).resolve().parent.parent)
    if kok not in sys.path:
        sys.path.insert(0, kok)
    try:
        from iklim import risk
    except ImportError as e:
        raise IklimHatasi(f"iklim modülü yüklenemedi: {e}") from e
    return risk


def _onbellekten(anahtar, hesapla):
    """Sonucu SURE_SN, hatayı HATA_SURE_SN boyunca saklar. Kopya döner (çağıran değiştirebilir)."""
    simdi = time.time()
    with _kilit:
        k = _onbellek.get(anahtar)
    if k:
        zaman, deger, hata = k
        if hata is not None and simdi - zaman < HATA_SURE_SN:
            raise IklimHatasi(hata)
        if hata is None and simdi - zaman < SURE_SN:
            return copy.deepcopy(deger)
    try:
        deger = hesapla()
    except IklimHatasi as e:
        with _kilit:
            _onbellek[anahtar] = (simdi, None, str(e))
        raise
    with _kilit:
        _onbellek[anahtar] = (simdi, deger, None)
    return copy.deepcopy(deger)


def onbellegi_temizle():
    with _kilit:
        _onbellek.clear()


def iklim_riski(senaryo=None):
    """Karabük için bozulma + sel riski (iklim/risk.py > konum_riski). senaryo: None | "saganak"."""
    def hesapla():
        risk = _risk()
        try:
            return risk.konum_riski(senaryo=senaryo)
        except risk.RiskHatasi as e:
            raise IklimHatasi(str(e)) from e
    return _onbellekten(("risk", senaryo or "gercek"), hesapla)


def _hava_gunleri():
    """Open-Meteo günlük tablosu (son 92 gün + tahmin), JSON'a uygun satırlar olarak."""
    def hesapla():
        risk = _risk()
        try:
            gunluk, _ = risk.hava_getir(*risk.KARABUK)
        except risk.RiskHatasi as e:
            raise IklimHatasi(str(e)) from e
        alanlar = ["gun", "precipitation_sum", "temperature_2m_min", "temperature_2m_max"]
        return [{a: (None if v != v else v) for a, v in zip(alanlar, satir)}  # NaN -> None
                for satir in gunluk[alanlar].itertuples(index=False)]
    return _onbellekten(("hava",), hesapla)


# ---------------- B) sel uyarısı ----------------
def saganak_oncesi_noktalar(limit=20):
    """Açık su arızası kümeleri + 20 m içinde açık su arızası olan (kök neden uyarılı) kümeler.

    Önce su arızaları, sonra öncelik skoru. Telefon vb. kişisel veri içermez.
    """
    if __package__:
        from .veritabani import baglan
    else:
        from veritabani import baglan
    with baglan() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, sinif, birim, ST_Y(merkez::geometry), ST_X(merkez::geometry), bildirim_sayisi,
                   oncelik_skoru, oncelik_seviyesi, kok_neden_uyarilari, kategori = 'su'
            FROM kumeler
            WHERE durum = 'acik'
              AND (kategori = 'su' OR cardinality(kok_neden_uyarilari) > 0)
            ORDER BY (kategori = 'su') DESC, oncelik_skoru DESC, bildirim_sayisi DESC, id
            LIMIT %s
            """,
            (limit,),
        )
        satirlar = cur.fetchall()
    conn.close()
    return [{"kume_id": i, "sinif": s, "birim": b, "enlem": e, "boylam": bo, "bildirim_sayisi": n,
             "oncelik_skoru": sk, "oncelik_seviyesi": sv, "kok_neden_uyarilari": list(kn or []),
             "neden": "Açık su arızası / tıkalı mazgal" if su else "Yakında açık su arızası (kök neden)"}
            for i, s, b, e, bo, n, sk, sv, kn, su in satirlar]


# ---------------- D) haftalık analiz ----------------
def donem_verisi(gun=7):
    """Analizin veritabanı kısmı: dönemdeki her günün su arızası ihbar sayısı ve çukur kümelerinin karbonu.

    Dönüş: {"su_gunluk": {"YYYY-AA-GG": n}, "karbon_kumeleri": [{"sinif","durum","donemde_cozuldu","malzeme_kg"}]}
    """
    if __package__:
        from .veritabani import baglan
    else:
        from veritabani import baglan
    p = {"g": gun}
    with baglan() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT (i.olusturma_zamani AT TIME ZONE 'Europe/Istanbul')::date AS gun, count(*)
            FROM ihbarlar i JOIN kumeler k ON k.id = i.kume_id
            WHERE k.kategori = 'su'
              AND (i.olusturma_zamani AT TIME ZONE 'Europe/Istanbul')::date
                  >= (now() AT TIME ZONE 'Europe/Istanbul')::date - %(g)s
            GROUP BY 1
            """, p)
        su = {g.isoformat(): n for g, n in cur.fetchall()}
        cur.execute(
            """
            SELECT k.sinif, k.durum, COALESCE(k.cozulme_zamani >= now() - make_interval(days => %(g)s), false),
                   (SELECT max((i.derinlik ->> 'malzeme_kg')::numeric) FROM ihbarlar i
                     WHERE i.kume_id = k.id AND jsonb_typeof(i.derinlik -> 'malzeme_kg') = 'number')
            FROM kumeler k
            WHERE k.kategori = 'cukur'
              AND (k.durum = 'acik' OR k.cozulme_zamani >= now() - make_interval(days => %(g)s))
            """, p)
        kumeler = [{"sinif": s, "durum": d, "donemde_cozuldu": c, "malzeme_kg": float(m) if m is not None else None}
                   for s, d, c, m in cur.fetchall()]
    conn.close()
    return {"su_gunluk": su, "karbon_kumeleri": kumeler}


def _gecmis_gunler(hava, gun, bugun):
    """Dönemin geçmiş günleri: bugünden önceki `gun` gün (bugün yarım gün olduğu için dahil değil)."""
    bas = (bugun - timedelta(days=gun)).isoformat()
    son = bugun.isoformat()
    return [h for h in hava if bas <= str(h["gun"])[:10] < son]


def hava_ozeti(hava, gun, bugun):
    """hava: [{"gun", "precipitation_sum", "temperature_2m_min", "temperature_2m_max"}] (ağsız test edilebilir)."""
    gunler = _gecmis_gunler(hava, gun, bugun)
    yagis = [(str(h["gun"])[:10], h["precipitation_sum"] or 0.0) for h in gunler]
    dc = sum(1 for h in gunler if h["temperature_2m_min"] is not None and h["temperature_2m_max"] is not None
             and h["temperature_2m_min"] < 0 < h["temperature_2m_max"])
    en = max(yagis, key=lambda t: t[1]) if yagis else None
    return {"yagis_mm": round(sum(y for _, y in yagis), 1), "donma_cozulme_gunu": dc,
            "en_yagisli_gun": en[0] if en and en[1] > 0 else None, "gun_sayisi": len(gunler)}


def yagis_su_karsilastirmasi(hava, su_gunluk, gun, bugun):
    """Yağışlı (>= 1 mm) ve kuru günlerde günlük ortalama su arızası ihbarı."""
    yagisli, kuru = [], []
    for h in _gecmis_gunler(hava, gun, bugun):
        n = su_gunluk.get(str(h["gun"])[:10], 0)
        (yagisli if (h["precipitation_sum"] or 0) >= YAGISLI_GUN_MM else kuru).append(n)

    def ort(x):
        return round(sum(x) / len(x), 2) if x else None
    yo, ko = ort(yagisli), ort(kuru)
    return {"yagisli_gun": len(yagisli), "kuru_gun": len(kuru), "yagisli_gun_ort": yo, "kuru_gun_ort": ko,
            "kat": round(yo / ko, 1) if yo is not None and ko else None}


def iklim_analizi(gun=7, donem=None, bugun=None):
    """Haftalık analizin "iklim" bölümü. donem: donem_verisi() çıktısı (verilmezse veritabanından okunur).

    Ağ ya da model yoksa {"hata": ..., "karbon": ...} döner (karbon ağ gerektirmez); analiz çalışmaya devam eder.
    """
    if donem is None:
        donem = donem_verisi(gun)
    karbon_ozeti = karbon.donem_karbonu(donem.get("karbon_kumeleri", []))
    bugun = bugun or datetime.now(TR).date()
    try:
        hava = _hava_gunleri()
        r = iklim_riski()
    except IklimHatasi as e:
        return {"hata": "İklim verisi alınamadı", "ayrinti": str(e), "karbon": karbon_ozeti}
    return {
        "hava": hava_ozeti(hava, gun, bugun),
        "bozulma_bugun": {k: r["bozulma"]["bugun"][k] for k in ("seviye", "oran")},
        "sel_uyarisi_3_gun": r["sel"]["uc_gun_icinde_uyari"],
        "yagisli_gunlerde_su_arizasi": yagis_su_karsilastirmasi(hava, donem.get("su_gunluk", {}), gun, bugun),
        "karbon": karbon_ozeti,
        "kaynak": r.get("hava_kaynagi"),
    }


if __name__ == "__main__":
    import json
    try:
        s = iklim_riski()
        print("Bozulma bugün:", s["bozulma"]["bugun"], "| sel 3 gün uyarı:", s["sel"]["uc_gun_icinde_uyari"])
    except IklimHatasi as e:
        print("İklim verisi alınamadı:", e)
    print("Sağanak öncesi:", json.dumps(saganak_oncesi_noktalar(5), ensure_ascii=False)[:500])
    print("Analiz:", json.dumps(iklim_analizi(7), ensure_ascii=False, default=str)[:800])
