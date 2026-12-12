# Kişi 3: İklim katmanı görevleri (sel uyarısı, karbon hesabı, risk kartı, haftalık iklim analizi)

Amaç: projeyi COP31'in **iklim uyumu** gündemine bağlayan dört eksiği tamamlamak. Modeller hazır
(Kişi 1, `iklim/`); bu iş onları veritabanına, panele ve haftalık analize bağlamak.

| Görev | Ne | Süre |
|---|---|---|
| 0 | Hazırlık: modeller, paketler | 15 dk |
| A | `GET /panel/iklim`: bozulma + sel riski kartı | 1 sa |
| B | Sel uyarısı: "sağanaktan önce açılacak mazgallar" listesi | 1,5 sa |
| C | Karbon hesabı: küme başına CO₂ ve erken onarım kazancı | 2 sa |
| D | Haftalık analize `iklim` bölümü | 1 sa |
| E | Testler, `SOZLESME.md`, sahte modül | 1 sa |

Kurallar: öncelik skoru formülü **değişmez** (iklim bilgisi yalnızca gösterilir). Telefon vb. kişisel
veri bu uçlara girmez. Ağ yoksa uçlar çökmez, "iklim verisi alınamadı" döner.

---

## 0) Hazırlık

1. `main`'i çek. `iklim/` klasörü ve `models/` altına iki model gerekir:
   - `models/bozulma_risk.joblib`, `models/sel_risk.joblib`
   - Colab'dan (Drive: `hackathon_proje_1/models/`) ya da **yerelde yeniden eğit** (önerilen, ~3 dk,
     scikit-learn sürümü bilgisayarınla aynı olur):
     ```powershell
     pip install -r backend/requirements.txt
     python iklim/veri_indir.py
     cd iklim; python egit.py; python egit_sel.py; cd ..
     ```
2. Dene:
   ```powershell
   python -c "from iklim import risk; s=risk.konum_riski(); print(s['bozulma']['bugun'], s['sel']['uc_gun_icinde_uyari'])"
   python -c "from iklim import risk; s=risk.konum_riski(senaryo='saganak'); print(s['sel']['gunler'][:2])"
   ```
3. Modellerin ne yaptığı, verisi ve test sonuçları: `iklim/README.md`.

### `risk.konum_riski()` çıktısı (kullanacağın alanlar)

```json
{
  "bozulma": {
    "bugun": {"tarih": "2026-12-12", "oran": 0.77, "seviye": "dusuk"},
    "gunler": [{"tarih": "...", "oran": 0.81, "seviye": "orta"}, "... 16 gün"],
    "nedenler": {"donma_cozulme_gunu_14": 5, "islak_donma_cozulme_gunu_30": 7, "donlu_gun_30": 0,
                 "yagis_mm_30": 110.1, "kar_cm_30": 2.6, "ort_sicaklik_7": 1.0},
    "esik": {"orta": 0.78, "yuksek": 1.27}, "aciklama": "..."
  },
  "sel": {
    "gunler": [{"tarih": "...", "yagis_mm": 8.6, "saatlik_max_mm": 1.3, "oran": 0.92, "seviye": "dusuk"}],
    "en_kotu_gun": {"...": "..."}, "uc_gun_icinde_uyari": false, "esik": {"orta": 0.98, "yuksek": 2.79},
    "aciklama": "..."
  },
  "senaryo": null,
  "konum": {"enlem": 41.2061, "boylam": 32.6204}, "guncelleme": "...", "hava_kaynagi": "Open-Meteo ..."
}
```

- `seviye`: `dusuk | orta | yuksek`. `oran`: 1 = normal (bozulma: normal hafta, sel: normal gün).
- Hata: `risk.RiskHatasi` (model dosyası yok, ağ yok, sklearn sürümü farklı). Mesajı kullanıcıya gösterilebilir.
- `senaryo="saganak"`: demo için yarına 45 mm yağış yazar. Panelde **"Senaryo, gerçek tahmin değil"** yazmalı.

---

## A) `GET /panel/iklim` (risk kartı)

**Dosya:** yeni `gis/iklim_katmani.py` + `backend/app/main.py`'ye bir uç.

1. `gis/iklim_katmani.py`:
   ```python
   import time
   from iklim import risk

   _onbellek = {}          # Open-Meteo'yu her istekte çağırma
   SURE_SN = 3600

   def iklim_riski(senaryo=None):
       anahtar = senaryo or "gercek"
       k = _onbellek.get(anahtar)
       if k and time.time() - k[0] < SURE_SN:
           return k[1]
       sonuc = risk.konum_riski(senaryo=senaryo)   # RiskHatasi'nı çağırana bırak
       _onbellek[anahtar] = (time.time(), sonuc)
       return sonuc
   ```
2. `backend/app/main.py` (panel anahtarlı):
   ```python
   @app.get("/panel/iklim", tags=["panel"], dependencies=[Depends(panel_yetkisi)])
   def panel_iklim(senaryo: Literal["saganak"] | None = None):
       from gis import iklim_katmani
       from iklim.risk import RiskHatasi
       try:
           s = iklim_katmani.iklim_riski(senaryo)
       except RiskHatasi as e:
           raise HTTPException(503, f"İklim verisi alınamadı: {e}")
       s["sel"]["oncelikli_noktalar"] = iklim_katmani.saganak_oncesi_noktalar() if s["sel"]["uc_gun_icinde_uyari"] else []
       return s
   ```
   (`saganak_oncesi_noktalar` Görev B.)
3. Kabul: anahtarsız 401; ağ kapalıyken 503 (çökme yok); ikinci istek önbellekten (< 50 ms).

---

## B) Sel uyarısı: "sağanaktan önce açılacak mazgallar"

Fikir: sel modeli önümüzdeki 3 günde **orta/yüksek** derse, SKİ'nin açık su arızaları ve suyla ilgili
çukurlar "yağmurdan önce" listesine girer.

`gis/iklim_katmani.py`:
```python
try:                                   # sorgular.py ile aynı içe aktarma
    from .veritabani import baglan
except ImportError:
    from veritabani import baglan

def saganak_oncesi_noktalar(limit=20):
    """Açık su arızası kümeleri + 20 m içinde su arızası olan (kök neden uyarılı) çukurlar."""
    with baglan() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT id, sinif, birim, ST_Y(merkez::geometry), ST_X(merkez::geometry), bildirim_sayisi,
                   oncelik_skoru, oncelik_seviyesi, kok_neden_uyarilari
            FROM kumeler
            WHERE durum = 'acik'
              AND (kategori = 'su' OR cardinality(kok_neden_uyarilari) > 0)
            ORDER BY (kategori = 'su') DESC, oncelik_skoru DESC
            LIMIT %s""", (limit,))
        satirlar = cur.fetchall()
    conn.close()
    return [{"kume_id": i, "sinif": s, "birim": b, "enlem": e, "boylam": bo, "bildirim_sayisi": n,
             "oncelik_skoru": sk, "oncelik_seviyesi": sv,
             "neden": "Açık su arızası / tıkalı mazgal" if s == "su_arizasi" else "Yakında açık su arızası (kök neden)"}
            for i, s, b, e, bo, n, sk, sv, kn in satirlar]
```
(Tablo ve bağlantı adlarını kendi koduna göre düzelt: `veritabani.baglan`, `kumeler.kategori='su'`.)

Ek (isteğe bağlı): `kumeler` için `sel_oncesi` rozeti; skor değişmez.

Kabul:
- Gerçek tahmin kuruysa `oncelikli_noktalar: []`.
- `?senaryo=saganak` ile Karabük demo verisindeki su kümeleri (ör. Atatürk Bulvarı küme 3'ün yanındaki su
  arızası) listede çıkar.

---

## C) Karbon hesabı

**Dosya:** yeni `gis/karbon.py` (saf fonksiyonlar, DB'siz test edilebilir) + `sorgular.kume_detay` çıktısına ek.

### Katsayılar (kaynaklı; kodda yorum olarak yaz)

| Sabit | Değer | Kaynak / not |
|---|---|---|
| Sıcak asfalt, yüzey tabakası | **60 kg CO₂e / ton** | Heidelberg Materials, *Road to Net Zero: Asphalt* (asPECT): yüzey tabakası 60, binder 48, base 47 kg/t |
| Serme / uygulama | **2,5 kg CO₂e / ton** | Aynı kaynak: serme ~2–3 kg/t |
| Sektör ortalaması (karşılaştırma) | 52,2 kg CO₂e / ton | MPA (UK) sektör EPD'si 2024, A1–A3 |
| Soğuk asfalt yaması | **sıcak × 0,6 (varsayım)** | Yayımlanmış EPD yok. Derleme çalışmalar üretim emisyonunda %40–60 düşüş bildiriyor; alt sınır (%40) alındı. Panelde "varsayım" yazmalı. |
| Asfalt yoğunluğu, fire | 2300 kg/m³, %15 | `backend/app/derinlik.py` ile aynı |
| Derinlik (cm) | yüzeysel 3, orta 6, derin 12 | `backend/app/derinlik.py > DERINLIK_CM` |

Kaynak bağlantıları:
- https://www.heidelbergmaterials.co.uk/sites/default/files/2024-01/road-to-net-zero-asphalt-document.pdf
- https://mineralproducts.org/MPA/media/root/Publications/Asphalt/EPDS/MPA_Briefing_24MPA12_MPA_Asphalt_Environmental_Product_Declarations_for_use_in_the_UK.pdf

### Hesap

```python
SICAK_KG_CO2E_TON = 60.0 + 2.5          # üretim (yüzey tabakası) + serme
SOGUK_KG_CO2E_TON = SICAK_KG_CO2E_TON * 0.6   # VARSAYIM
YOGUNLUK, FIRE = 2300, 1.15
DERINLIK_CM = {"cukur_yuzeysel": 3, "cukur_orta": 6, "cukur_derin_cokme": 12}
VARSAYILAN_ALAN_M2 = 0.5                 # derinlik ölçümü yoksa
YONTEM = {"cukur_yuzeysel": "soguk", "cukur_orta": "sicak", "cukur_derin_cokme": "sicak"}

def malzeme_kg(sinif, alan_m2):
    return alan_m2 * DERINLIK_CM[sinif] / 100 * YOGUNLUK * FIRE

def kume_karbonu(sinif, malzeme_olcumu_kg=None):
    """Yalnız çukur sınıfları; diğerleri None döner."""
    if sinif not in DERINLIK_CM:
        return None
    kg = malzeme_olcumu_kg or malzeme_kg(sinif, VARSAYILAN_ALAN_M2)
    alan = kg / (DERINLIK_CM[sinif] / 100 * YOGUNLUK * FIRE)
    katsayi = SOGUK_KG_CO2E_TON if YONTEM[sinif] == "soguk" else SICAK_KG_CO2E_TON
    co2 = kg / 1000 * katsayi
    derin_olursa = malzeme_kg("cukur_derin_cokme", alan) / 1000 * SICAK_KG_CO2E_TON
    return {"malzeme_kg": round(kg), "yontem": YONTEM[sinif], "co2e_kg": round(co2, 1),
            "beklerse_co2e_kg": round(derin_olursa, 1),
            "erken_onarim_kazanci_kg": round(max(derin_olursa - co2, 0), 1),
            "olcum": "derinlik modeli" if malzeme_olcumu_kg else "varsayılan alan (0,5 m²)",
            "not": "Yaklaşık; katsayılar kaynaklı, soğuk asfalt katsayısı varsayım."}
```

- `malzeme_olcumu_kg`: kümedeki ihbarlardan **en büyük** `derinlik->>'malzeme_kg'` (Kişi 1 derinlik modeli).
  SQL: `SELECT max((derinlik->>'malzeme_kg')::numeric) FROM ihbarlar WHERE kume_id = %s`.
- "Erken onarım kazancı": çukur bugün onarılmazsa derin çökmeye dönüşür varsayımıyla (aynı alan, 12 cm,
  sıcak asfalt) kaçınılan emisyon. Derin çukurda kazanç 0.
- `sorgular.kume_detay` çıktısına `"karbon": kume_karbonu(...)` ekle; liste ucuna gerek yok.

Kabul (birim testleri, `gis/test_karbon.py`):
- `kume_karbonu("su_arizasi")` → `None`
- `kume_karbonu("cukur_derin_cokme")["erken_onarim_kazanci_kg"] == 0`
- Varsayılan alanla yüzeysel çukur: ~40 kg malzeme, ~1,5 kg CO₂e; beklerse ~9,9 kg CO₂e.
- Ölçüm varken (`malzeme_olcumu_kg=388`) alan ölçümden türetilir.

---

## D) Haftalık analize `iklim` bölümü

`gis/analiz.py > analiz(gun)` dönüşüne `"iklim"` ekle (ya da `main.panel_analiz` içinde birleştir):

```json
"iklim": {
  "hava": {"yagis_mm": 34.2, "donma_cozulme_gunu": 4, "en_yagisli_gun": "2026-12-09"},
  "bozulma_bugun": {"seviye": "orta", "oran": 0.81},
  "sel_uyarisi_3_gun": false,
  "yagisli_gunlerde_su_arizasi": {"yagisli_gun": 3, "kuru_gun": 4, "yagisli_gun_ort": 2.3, "kuru_gun_ort": 0.5},
  "karbon": {"cozulen_cukur_co2e_kg": 18.4, "acik_cukur_erken_onarim_kazanci_kg": 96.0, "not": "Yaklaşık."}
}
```

- `hava`: `risk.hava_getir(*risk.KARABUK)` → günlük tablonun **dönem içindeki geçmiş günleri** (bugünden
  önceki `gun` gün): `precipitation_sum` toplamı, donma-çözülme günü sayısı (min < 0 < max).
- `yagisli_gunlerde_su_arizasi`: dönemdeki her gün için o gün gelen `kategori='su'` ihbar sayısı; yağış
  ≥ 1 mm olan günler "yağışlı". Ortalamaları ver. Panel "Yağışlı günlerde su arızası X kat" yazar.
- `karbon`: dönemde **kapanan** çukur kümelerinin `co2e_kg` toplamı + **açık** yüzeysel/orta çukurların
  `erken_onarim_kazanci_kg` toplamı (Görev C fonksiyonuyla).
- Ağ yoksa `"iklim": {"hata": "İklim verisi alınamadı"}`; analizin geri kalanı çalışmaya devam eder.

---

## E) Testler, sözleşme, sahte modül

1. `gis/test_karbon.py` (DB'siz), `gis/test_iklim_katmani.py` (`saganak_oncesi_noktalar` demo verisiyle,
   `risk.tahmin_et` ile ağsız; `iklim_riski` için ağ gerekmesin diye `risk.konum_riski`'yi monkeypatch et).
2. `gis/SOZLESME.md`: `GET /panel/iklim` ve `analiz.iklim` alanları, karbon katsayıları tablosu.
3. `backend/app/sahte.py`: DB yokken `saganak_oncesi_noktalar` → `[]`, analiz `iklim.karbon` → sıfırlar.
4. CI: `ruff check --select E9,F` ve mevcut testler geçmeli. Modeller CI'da yok; risk testleri model yoksa
   atlanmalı (`pytest.skip` ya da dosya kontrolü).

---

## Kişi 4'e (panel) iletilecekler

- **İklim kartı** (üst bant ya da yan panel): "Bozulma riski: ORTA (normalin 0,8 katı) · son 14 günde 5
  donma-çözülme günü" + 16 günlük küçük çizgi; "Sel: önümüzdeki 3 gün risk yok / YÜKSEK, 13 Aralık 45 mm".
- `sel.oncelikli_noktalar` doluysa haritada mavi damla simgesi + liste: "Sağanaktan önce açılacak mazgallar".
- `senaryo` doluysa kartta sarı etiket: "Senaryo, gerçek tahmin değil". Demo düğmesi: `?senaryo=saganak`.
- İş emri kartında `karbon`: "Tahmini 1,5 kg CO₂e (soğuk yama) · beklerse ~9,9 kg; şimdi onarmak 8,4 kg
  CO₂e tasarruf" + "yaklaşık" notu.
- Haftalık analizde iklim bölümü: yağış, donma-çözülme günü, "yağışlı günlerde su arızası X kat", karbon toplamı.

## Jüriye anlatırken (dürüstlük)

- Modeller Chicago 311 verisiyle eğitildi (Türkiye'de açık veri yok); Karabük'te hava verisiyle çalışıyor, yerelde doğrulanmadı.
- Bozulma modelinde hava, mevsimin üstüne az bilgi ekliyor; sel modelinde yağış gerçekten belirleyici (yüksek dediği günler normalin ~4,5 katı).
- Karbon rakamları yaklaşık; soğuk asfalt katsayısı varsayım.
- "COP31 projesi" değil, "COP31'in iklim uyumu gündemiyle uyumlu" deyin.
