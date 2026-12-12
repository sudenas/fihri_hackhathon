"""Demo geçmişi: son 8 haftada gelen ve düzeltilen işler (vatandaş uygulamasındaki "Başarılar" grafikleri için).

Önce demo_verisi.py çalıştırılır (tabloları boşaltır, bugünün açık işlerini yükler), sonra bu betik:
    python demo_verisi.py && python demo_gecmis.py

Eklenen kayıtların hepsi KURGUSALDIR: Karabük merkezde rastgele noktalar, geçmiş tarihli, çoğu kapalı.
Çözüm süreleri haftadan haftaya kısalır (ekiplerin hızlandığı senaryo). Mevcut açık işlere dokunmaz.
Aynı tohumla her çalıştırmada aynı veri üretilir.
"""
import random
from datetime import datetime, timedelta, timezone

from demo_verisi import ANINDA_BILDIRIM, SINIF_BILGISI, demo_derinlik
from kumeleme import kaydet_ve_kumele
from veritabani import baglan

TOHUM = 31
HAFTA = 8
GUNLUK_ORTALAMA = 3.2           # günde ortalama gelen iş
ILK_HAFTA_SAAT, SON_HAFTA_SAAT = 58.0, 22.0   # ortalama çözüm süresi, en eski -> en yeni hafta
KAPANMA_ORANI = 0.9             # 3 günden eski işlerin kapanmış olma olasılığı
# Karabük merkez (demo_verisi ile aynı bölge); kümeler birbirine karışmasın diye geniş kutu
ENLEM, BOYLAM = (41.185, 41.225), (32.600, 32.655)
SINIF_AGIRLIK = {"cukur_yuzeysel": 26, "cukur_orta": 18, "cukur_derin_cokme": 5, "su_arizasi": 16,
                 "tikali_mazgal": 8, "elektrik_arizasi": 12, "kaldirim_tabela_hasari": 15}


def yukle():
    r = random.Random(TOHUM)
    simdi = datetime.now(timezone.utc)
    siniflar, agirlik = zip(*SINIF_AGIRLIK.items())
    eklenen = kapatilan = 0
    for gun_once in range(HAFTA * 7, 0, -1):
        for _ in range(max(0, round(r.gauss(GUNLUK_ORTALAMA, 1.2)))):
            sinif = r.choices(siniflar, agirlik)[0]
            hasar, talimat, ornek = SINIF_BILGISI[sinif]
            gelis = simdi - timedelta(days=gun_once, hours=r.uniform(0, 14))
            sonuc = kaydet_ve_kumele({
                "sinif": sinif, "enlem": r.uniform(*ENLEM), "boylam": r.uniform(*BOYLAM),
                "aciklama": ornek, "foto_yolu": None, "tadilat_talimati": talimat,
                "hasar_siddeti_puani": hasar, "aciliyet_puani": r.randint(2, 9),
                "aninda_bildirim": sinif in ANINDA_BILDIRIM, "derinlik": demo_derinlik(sinif),
                "kaynak": "kamera_kamyon" if r.random() < 0.12 else "vatandas",
            })
            eklenen += 1
            # hafta ilerledikçe çözüm hızlanır; acil sınıflar daha hızlı
            ilerleme = 1 - gun_once / (HAFTA * 7)
            ort = ILK_HAFTA_SAAT + (SON_HAFTA_SAAT - ILK_HAFTA_SAAT) * ilerleme
            if sinif in ANINDA_BILDIRIM:
                ort *= 0.45
            sure = timedelta(hours=max(2.0, r.gauss(ort, ort * 0.3)))
            kapat = gun_once > 3 and r.random() < KAPANMA_ORANI and gelis + sure < simdi
            with baglan() as conn, conn.cursor() as cur:
                cur.execute("UPDATE ihbarlar SET olusturma_zamani = %s WHERE kume_id = %s", (gelis, sonuc["kume_id"]))
                if kapat:
                    cur.execute("""UPDATE kumeler SET olusturma_zamani = %s, guncelleme_zamani = %s, durum = 'kapali',
                                   cozulme_zamani = %s, cozum_notu = 'Demo: ekip onarımı tamamladı' WHERE id = %s""",
                                (gelis, gelis + sure, gelis + sure, sonuc["kume_id"]))
                    kapatilan += 1
                else:
                    cur.execute("UPDATE kumeler SET olusturma_zamani = %s WHERE id = %s", (gelis, sonuc["kume_id"]))
            conn.close()
    return eklenen, kapatilan


if __name__ == "__main__":
    eklenen, kapatilan = yukle()
    print(f"Demo geçmişi: {eklenen} ihbar eklendi, {kapatilan} iş düzeltildi olarak kapatıldı.")
