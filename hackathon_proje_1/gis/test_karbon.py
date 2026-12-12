"""İklim görevi C testi: karbon hesabı (karbon.py). Veritabanı ve ağ gerekmez."""
from karbon import (DERINLIK_CM, FIRE, SICAK_KG_CO2E_TON, SOGUK_KG_CO2E_TON, YOGUNLUK, donem_karbonu,
                    kume_karbonu, malzeme_kg)

hata = 0


def kontrol(ad, kosul, detay=""):
    global hata
    hata += not kosul
    print(f"{'OK  ' if kosul else 'HATA'} {ad:52s} {detay}")


# Katsayılar görev dosyasıyla aynı
kontrol("Sıcak 62,5 / soğuk 37,5 kg CO2e/ton", (SICAK_KG_CO2E_TON, SOGUK_KG_CO2E_TON) == (62.5, 37.5),
        (SICAK_KG_CO2E_TON, SOGUK_KG_CO2E_TON))
kontrol("Yoğunluk, fire, derinlik backend/derinlik.py ile aynı",
        (YOGUNLUK, FIRE, DERINLIK_CM["cukur_yuzeysel"], DERINLIK_CM["cukur_orta"], DERINLIK_CM["cukur_derin_cokme"])
        == (2300, 1.15, 3, 6, 12))

# Çukur olmayan sınıflar
for s in ("su_arizasi", "elektrik_arizasi", "kaldirim_tabela_hasari", None):
    kontrol(f"kume_karbonu({s!r}) -> None", kume_karbonu(s) is None)

# Varsayılan alanla yüzeysel çukur: ~40 kg malzeme, ~1,5 kg CO2e; beklerse ~9,9 kg
y = kume_karbonu("cukur_yuzeysel")
kontrol("Yüzeysel: 40 kg, soğuk, 1,5 kg CO2e", (y["malzeme_kg"], y["yontem"], y["co2e_kg"]) == (40, "soguk", 1.5),
        (y["malzeme_kg"], y["yontem"], y["co2e_kg"]))
kontrol("Yüzeysel beklerse 9,9 / kazanç 8,4", (y["beklerse_co2e_kg"], y["erken_onarim_kazanci_kg"]) == (9.9, 8.4),
        (y["beklerse_co2e_kg"], y["erken_onarim_kazanci_kg"]))
kontrol("Ölçüm yok -> varsayılan alan", y["olcum"].startswith("varsayılan") and y["alan_m2"] == 0.5, y["olcum"])

# Derin çukurda kazanç 0
d = kume_karbonu("cukur_derin_cokme")
kontrol("Derin çökme: kazanç 0, sıcak", (d["erken_onarim_kazanci_kg"], d["yontem"]) == (0, "sicak"),
        (d["erken_onarim_kazanci_kg"], d["yontem"]))
kontrol("Derin çökme: co2e = beklerse", d["co2e_kg"] == d["beklerse_co2e_kg"], (d["co2e_kg"], d["beklerse_co2e_kg"]))

# Ölçüm varken alan ölçümden türetilir (orta çukur, 388 kg)
o = kume_karbonu("cukur_orta", 388)
alan = 388 / (6 / 100 * 2300 * 1.15)
kontrol("Orta, 388 kg: alan ölçümden (~2,44 m²)", abs(o["alan_m2"] - alan) < 0.01 and o["olcum"] == "derinlik modeli",
        (o["alan_m2"], o["olcum"]))
kontrol("Orta, 388 kg: 24,2 kg CO2e (sıcak)", (o["malzeme_kg"], o["co2e_kg"]) == (388, 24.2), (o["malzeme_kg"], o["co2e_kg"]))
beklenen = round(malzeme_kg("cukur_derin_cokme", alan) / 1000 * 62.5 - 388 / 1000 * 62.5, 1)
kontrol("Orta, 388 kg: kazanç = derin - şimdi", o["erken_onarim_kazanci_kg"] == beklenen, (o["erken_onarim_kazanci_kg"], beklenen))
kontrol("Ölçüm 0/None -> varsayılan alan", kume_karbonu("cukur_orta", 0)["olcum"].startswith("varsayılan"))

# Dönem toplamı: kapanan çukurların emisyonu + açık yüzeysel/orta çukurların kazancı
ozet = donem_karbonu([
    {"sinif": "cukur_yuzeysel", "durum": "kapali", "donemde_cozuldu": True, "malzeme_kg": None},     # 1,5
    {"sinif": "cukur_orta", "durum": "kapali", "donemde_cozuldu": True, "malzeme_kg": 388},          # 24,2
    {"sinif": "cukur_yuzeysel", "durum": "acik", "donemde_cozuldu": False, "malzeme_kg": None},      # kazanç 8,4
    {"sinif": "cukur_derin_cokme", "durum": "acik", "donemde_cozuldu": False, "malzeme_kg": None},   # sayılmaz
    {"sinif": "su_arizasi", "durum": "acik", "donemde_cozuldu": False, "malzeme_kg": None},          # atlanır
])
kontrol("Dönem: çözülen 25,7 kg (2 çukur)", (ozet["cozulen_cukur_co2e_kg"], ozet["cozulen_cukur_sayisi"]) == (25.7, 2),
        (ozet["cozulen_cukur_co2e_kg"], ozet["cozulen_cukur_sayisi"]))
kontrol("Dönem: açık kazanç 8,4 kg (1 çukur)",
        (ozet["acik_cukur_erken_onarim_kazanci_kg"], ozet["acik_cukur_sayisi"]) == (8.4, 1),
        (ozet["acik_cukur_erken_onarim_kazanci_kg"], ozet["acik_cukur_sayisi"]))
kontrol("Boş dönem sıfır", donem_karbonu([])["cozulen_cukur_co2e_kg"] == 0)

print("\nTÜM TESTLER GEÇTİ" if hata == 0 else f"\n{hata} TEST BAŞARISIZ")
raise SystemExit(1 if hata else 0)  # CI başarısızlığı görsün
