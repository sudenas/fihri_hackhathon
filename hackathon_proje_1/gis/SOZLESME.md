# KentGözü: Mekânsal katman sözleşmesi (Kişi 1 ve Kişi 2 için)

Bu not, modellerin çıktısının mekânsal katmana (Kişi 3, `gis/`) nasıl verileceğini ve geriye ne döneceğini anlatır.
Kısaca: fotoğraf YOLO'dan, açıklama BERTurk'ten geçer; iki sonuç tek bir JSON'da birleşip `POST /ihbar`'a gönderilir.
Gerisini (kaydetme, 15 m içindeki aynı arızayla birleştirme, öncelik skoru, birim seçimi) mekânsal katman yapar.

```
fotoğraf ──► YOLO11s (Kişi 1) ──┐
                                ├──► POST /ihbar ──► küme + öncelik skoru + bildirim kararı
açıklama ──► BERTurk (Kişi 2) ──┘
GPS ────────────────────────────┘
```

## 1. Gönderilecek JSON: `POST /ihbar`

| Alan | Tip / aralık | Zorunlu | Kim üretir | Skora etkisi |
|---|---|---|---|---|
| `sinif` | aşağıdaki 7 sınıftan biri | **evet** | Kişi 1 (YOLO); `tikali_mazgal` vatandaşın seçimi | birimi ve kategoriyi belirler |
| `enlem`, `boylam` | ondalık derece (WGS84) | **evet** | uygulama (GPS / EXIF) | yakınlık puanı, kümeleme |
| `hasar_siddeti_puani` | tam sayı **0–40** | hayır (0) | Kişi 1 | **evet**, skorun 40 puanı |
| `aciliyet_puani` | tam sayı **0–15** | hayır (0) | Kişi 2 (BERTurk) | **evet**, skorun 15 puanı |
| `tadilat_talimati` | metin | hayır | Kişi 1 | hayır, panelde gösterilir |
| `guven` | 0–1 | hayır | Kişi 1 | hayır, kaydedilir |
| `bbox` | `[x1, y1, x2, y2]` (tam 4 sayı) | hayır | Kişi 1 | hayır, kaydedilir |
| `alan_orani` | 0–1 (kutu alanı / görüntü alanı) | hayır | Kişi 1 | hayır, kaydedilir |
| `risk_ifadeleri` | metin listesi | hayır | Kişi 2 | hayır, kaydedilir |
| `celiski` | true / false (fotoğraf ile metin çelişiyor mu) | hayır | Kişi 2 | hayır, kaydedilir |
| `celiski_aciklama` | metin (neden çelişkili) | hayır | Kişi 2 | hayır, panel kartında gösterilir |
| `derinlik` | sözlük: `{goreli, seviye, tahmini_derinlik_cm, alan_m2, malzeme_kg, ...}` | hayır | Kişi 1 | hayır, panel kartında gösterilir |
| `sahte_kontrol` | sözlük: `{konum_dogrulama, exif_mesafe_m, foto_tarihi, eski_foto, tekrar_foto, foto_hash}` | hayır | Kişi 2 | hayır, panel kartında gösterilir |
| `aciklama` | vatandaşın metni | hayır | uygulama | hayır, panelde gösterilir |
| `foto_yolu` | kayıtlı fotoğrafın yolu | hayır | uygulama | hayır, panelde gösterilir |

**Sınıflar** (yazımı birebir bu olmalı):
`cukur_yuzeysel`, `cukur_orta`, `cukur_derin_cokme`, `su_arizasi`, `elektrik_arizasi`, `kaldirim_tabela_hasari`, `tikali_mazgal`

**`tikali_mazgal`** YOLO'da yoktur (model yeniden eğitilmedi). Vatandaş formda "Tıkalı mazgal"ı işaretler
(`POST /ihbar` > `sorun_turu=tikali_mazgal`); YOLO çalışmaz, fotoğraf yalnızca kanıttır (`guven`, `bbox`, `alan_orani` `null`).
Kategori `mazgal`, birim **Su ve Kanalizasyon İdaresi**. Açık su arızasıyla (patlak boru, sızıntı) tekilleşmez, kök neden sayılmaz.
Sel uyarısındaki "sağanaktan önce açılacak mazgallar" yalnızca bu sınıftan gelir.

Örnek:
```json
{
  "sinif": "cukur_derin_cokme",
  "enlem": 41.2089, "boylam": 32.6190,
  "hasar_siddeti_puani": 38,
  "aciliyet_puani": 14,
  "tadilat_talimati": "Zemin Etüdü / Altyapı Kontrolü + Sıcak Asfalt",
  "guven": 0.91, "bbox": [120, 200, 480, 460], "alan_orani": 0.31,
  "risk_ifadeleri": ["çok tehlikeli"], "celiski": false,
  "aciklama": "Hastane önünde yol çöktü, çok tehlikeli!",
  "foto_yolu": "uploads/abc.jpg"
}
```

### `hasar_siddeti_puani`: Kişi 1 üretir (kararlaştırıldı)
Backend sınıfa göre sabit puan verir (`scripts/cukur_karar.py` > `SIDDET`); çukur sınıfı önce `alan_orani` ile doğrulanır.
Demo verisi de aynı değerleri kullanır:

| Sınıf | Hasar (0–40) | Tadilat talimatı |
|---|---|---|
| cukur_yuzeysel | 15 | Soğuk Asfalt Yaması |
| cukur_orta | 25 | Sıcak Asfalt Kesme ve Silindir Sıkıştırma |
| cukur_derin_cokme | 38 | Zemin Etüdü / Altyapı Kontrolü + Sıcak Asfalt |
| su_arizasi | 34 | – |
| elektrik_arizasi | 40 | – |
| kaldirim_tabela_hasari | 18 | – |
| tikali_mazgal | 22 | Mazgal Izgarası ve Bağlantı Hattı Temizliği (vidanjör / kanal açma) |

### Kişi 2 için: `aciliyet_puani`
0–15 arası **tam sayı** olmalı. Model 0–1 arasında bir olasılık veriyorsa `round(olasilik * 15)` yeterli.
Aralık dışı değer (ör. 20) gönderilirse istek reddedilir (aşağıya bakın).

## 2. Dönen yanıt

```json
{
  "kume_id": 17, "yeni_mi": false, "bildirim_sayisi": 4,
  "kritik_yakinlik_puani": 15,
  "kok_neden_uyarilari": ["Önce SKİ kontrolü: 12 m yakında açık su arızası"],
  "oncelik_skoru": 81, "oncelik_seviyesi": "P1",
  "birim": "Fen İşleri Müdürlüğü", "bildirim_gonder": true
}
```

- `yeni_mi: false`: 15 m içinde aynı türden açık bir arıza zaten vardı, ihbar ona eklendi. Vatandaşa
  "Bu arıza daha önce bildirildi, bildiriminiz eklendi (4. bildirim)" gibi bir mesaj gösterilebilir.
- `bildirim_gonder: true`: birime anlık bildirim gönderilmeli.
- `birim`: `Fen İşleri Müdürlüğü`, `Su ve Kanalizasyon İdaresi` ya da `Elektrik / Aydınlatma Birimi`.

### Öncelik skoru nasıl hesaplanır (0–100)
| Bileşen | Puan | Kaynağı |
|---|---|---|
| Hasar şiddeti | 0–40 | kümedeki en yüksek `hasar_siddeti_puani` |
| Tekrar | 0–25 | her ek bildirim +5 (6. bildirimde 25) |
| Kritik yakınlık | 0–20 | en yakın hastane/okul/itfaiye (≤50 m: 20 … ≤500 m: 5), ana yol üstü 5–10 |
| Aciliyet | 0–15 | kümedeki en yüksek `aciliyet_puani` |

- Öncelik seviyeleri: **P1 ≥ 75**, **P2 50–74**, **P3 < 50**. İstisna (#20): `elektrik_arizasi` ve `cukur_derin_cokme`
  her zaman anında bildirim gönderdiği için skoru 50'nin altında olsa da en az **P2** (Öncelikli) olur;
  panelde "Planlı" görünüp "Anında bildirim gönderildi" demez. Skor değişmez, yalnızca seviye.
- `bildirim_gonder`: skor 75 ve üstündeyse, ya da sınıf `elektrik_arizasi` veya `cukur_derin_cokme` ise (skor ne olursa olsun) true.
- Kök neden uyarısı: bir çukurun 20 m yakınında açık su arızası varsa çukura "Önce SKİ kontrolü" uyarısı yazılır.
- Not: `celiski`, `risk_ifadeleri` ve `guven` şu an skoru **etkilemiyor**, yalnızca kaydediliyor ve panelde gösteriliyor.
  Örneğin çelişkili ihbarların skoru düşürülsün istenirse söyleyin, eklenir.

## 3. Hatalı istek: 422
Girdi doğrulanır, hatalı istek veritabanına ulaşmaz. Yanıt hangi alanın neden reddedildiğini söyler:
```json
{"detail": [
  {"loc": ["body", "sinif"], "msg": "Input should be 'cukur_yuzeysel', 'cukur_orta', ... or 'kaldirim_tabela_hasari'", "input": "yangin"},
  {"loc": ["body", "aciliyet_puani"], "msg": "Input should be less than or equal to 15", "input": 20}
]}
```

## 4. Panel uçları (okuma)
| Uç | Döner |
|---|---|
| `GET /kumeler?birim=...&durum=acik` | kümeler, öncelik skoruna göre azalan |
| `GET /kume/{id}` | küme + tüm ihbarları + `en_yakin_kritik_nokta` (`{"tur": "hastane", "ad": "KBÜ Eğitim Araştırma Hastanesi", "mesafe_m": 35}`); yoksa 404. Çukurlarda `karbon` da gelir (aşağıda "İklim katmanı") |
| `GET /yogun-bolgeler?birim=...` | yoğun arıza bölgeleri (GeoJSON, Polygon) |
| `GET /kritik-noktalar` | hastane/okul/itfaiye (GeoJSON) |
| `GET /harita` | hazır harita önizlemesi |

`birim` parametresi Türkçe karakter içerir, URL'de UTF-8 kodlanmalı (tarayıcı, `fetch`, Python `requests` bunu kendisi yapar).

## 5. Entegrasyon
Bu klasör `hackathon_proje_1/gis/` altındadır. Backend (`backend/app/moduller.py`) onu kendiliğinden bulur:
```python
from gis.kumeleme import kaydet_ve_kumele, kume_getir, kumeleri_listele
```
Backend'in gönderdiği ek alanlar da tanınır: `foto_url` (`foto_yolu` yerine kaydedilir),
`aninda_bildirim` (true ise `bildirim_gonder` da true olur). `derinlik` (Kişi 1, JSON), `celiski_aciklama` (Kişi 2, metin) ve `sahte_kontrol` (Kişi 2, JSON: EXIF konum/tarih, tekrar fotoğraf) ihbarla birlikte kaydedilir ve `GET /kume/{id}` → `ihbarlar[]` içinde döner. Tanınmayan alanlar (`ihbar_id` vb.) yok sayılır.
Eski bir veritabanında eksik sütunlar `init/02_*.sql`, `03_*.sql` … betikleriyle (hepsi `IF NOT EXISTS`) kendiliğinden eklenir: backend açılırken (`backend/app/moduller.py`) ve `gis/` tek başına kullanılırken ilk bağlantıda (`gis/veritabani.py`).
Liste ve detay çıktılarında küme numarası hem `id` hem `kume_id` olarak, ihbar fotoğrafı hem `foto_yolu` hem `foto_url` olarak bulunur.
Demo ihbarlarının fotoğrafı yoktur (`foto_url: null`).

**Dikkat:** İçe aktarma başarısız olursa backend uyarı vermeden SAHTE modüle döner. Gerçek modülün devrede olduğunu
`GET /saglik` yanıtındaki `"gis_kaynak": "gis/kumeleme.py"` ile kontrol edin. Bunun için backend ortamında da şunlar gerekli:
```
pip install -r gis/requirements.txt     # psycopg2-binary, numpy, scikit-learn
```
ve PostGIS konteyneri çalışıyor olmalı (aşağıda). Veritabanı ayarları ortam değişkenlerinden okunur:
`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` (varsayılanlar docker-compose ile aynı).

Kendi başına çalışan bir API de var (`gis/api.py`): `/kumeler`, `/kume/{id}`, `/yogun-bolgeler`, `/kritik-noktalar`, `/harita`.
Yoğun bölgeler ve harita uçlarını backend'e eklemek isterseniz: `from gis.api import router` → `app.include_router(router, prefix="/gis")`.

### Çalıştırma
```
cd hackathon_proje_1/gis
docker compose up -d                 # PostGIS
pip install -r requirements.txt
python osm_kritik_noktalar.py yukle  # Karabük hastane/okul/yollar
python demo_verisi.py                # isteğe bağlı: 32 demo ihbar (tabloları boşaltır!)
uvicorn api:app --reload --port 8000 # belgeler: /docs, harita: /harita
```
Demo ilçesi Karabük merkez. Bu alanın dışındaki ihbarlar da çalışır, yalnızca yakınlık puanları 0 olur.


## Düzeltildi akışı (#20: gis/cozum.py, init/04_cozum_telefon.sql)

- `kumeyi_coz(kume_id, notu=None)`: `durum='kapali'`, `cozulme_zamani=now()`. Dönüş `{"kume_id", "cozulme_zamani", "sinif", "birim", "telefonlar": [{"ihbar_id", "telefon"}]}`; küme yoksa `None`, zaten kapalıysa `ZatenKapali`.
- `sms_gonderildi(ihbar_idleri)`: numara silinir (`telefon = NULL`), `bildirim_gonderildi = now()`.
- `yakin_cozulen(sinif, enlem, boylam, gun=14, yaricap_m=15)`: aynı kategoride, yarıçap içinde açık küme yoksa son 14 günde kapanmış en yeni küme; yoksa `None`.
- `eski_telefonlari_sil(gun=30)`: iş kapanmasa da numara 30 gün sonra silinir (backend açılışta çağırır).
- Yeni ihbar alanları: `telefon` (yalnızca `bildirim_izni` true ise saklanır), `bildirim_izni`, `onceki_kume_id` (yeni kümeye yazılır).
- Liste/detay çıktısına eklenenler: `cozulme_zamani`, `cozum_notu`, `onceki_kume_id`, `onceki_cozulme_zamani`, `telefon_sayisi`; ihbar satırlarında `telefon_var`, `bildirim_gonderildi`. **Numaranın kendisi hiçbir panel çıktısında yok.**
- `kumeleri_listele(durum='kapali')` `cozulme_zamani DESC` sıralı.

Backend uçları (panel `frontend/src/api.js` bu adları kullanır; parantez içindekiler eski adlardır, hâlâ çalışır):

| Uç | Gövde | Yanıt |
|---|---|---|
| `POST /ihbar` | ek form alanları `telefon`, `bildirim_izni` | yakında düzeltilmiş yer varsa `durum:"soru"` + `soru`, `duzeltme_tarihi`, `secenekler{evet,hayir,emin_degilim}`, `mesafe_m`; EXIF tarihi düzeltmeden eskiyse doğrudan `durum:"eski_goruntu"` |
| `POST /ihbar/{no}/yanit` (`/onay` `{sonra_mi}`) | `{"cevap": "evet" \| "hayir" \| "emin_degilim"}` | evet → `iletildi` (yeni küme `onceki_kume_id` ile), hayir → `eski_goruntu`, emin_degilim → `inceleme`; 30 dk sonra 404 |
| `POST /panel/kume/{id}/duzeltildi` (`/cozuldu` `{not}`) | `{"cozum_notu": "..."}` (isteğe bağlı) | `{kume_id, durum:"kapali", cozulme_zamani, zaten_kapaliydi, bildirim_gonderilen, sms_metni}`; ikinci basışta `zaten_kapaliydi:true`, SMS tekrar gitmez; küme yoksa 404 |
| `GET /panel/sms-kuyrugu` | | demo SMS'leri, numaralar maskeli |

SMS metni: `Karabük Belediyesi: Bildirdiğiniz {arıza türü} giderildi. Teşekkür ederiz.`


## Kamera incelemesi (gis/kamera.py, init/05_kaynak.sql)

- Yeni ihbar alanları: `kaynak` (`vatandas` | `kamera_kamyon` | `kamera_saha`, varsayılan `vatandas`), `kaynak_id` (ör. "Kamyon 12"), `cekim_zamani`.
- `ayni_kaynak_yakinda_var(kaynak_id, sinif, enlem, boylam, gun=7)`: aynı kamera aynı açık kümeye son 7 günde zaten ihbar düşürdüyse True; backend o kareyi eklemez (skor tek kamyonla şişmesin).
- Liste/detay çıktısına: `kamera_ihbar_sayisi`, `kaynaklar` (kümedeki kaynak türleri); ihbar satırlarında `kaynak`, `kaynak_id`, `cekim_zamani`.

## Yapay zekâ fotoğraf kontrolü ve haftalık analiz (gis/analiz.py, init/06_kumelenmeyen.sql)
Backend her vatandaş fotoğrafını dört katmanla kontrol eder (`backend/app/yz_tespit.py`):
1. **C2PA / Content Credentials** (`c2pa-python`): OpenAI, Adobe, Google, Microsoft gibi üreticilerin gömdüğü köken bilgisi.
2. **Meta veri**: XMP'deki IPTC `DigitalSourceType`, EXIF `Software` (Midjourney, DALL-E ...), Stable Diffusion PNG parametreleri.
3. **Görünmez filigran** (SynthID'nin açık kaynak karşılıkları): Stable Diffusion DWT-DCT filigranı (`invisible-watermark`,
   kesin kanıt ama JPEG'e kaydedilince kaybolur) ve Adobe TrustMark (`trustmark`, Content Credentials'ın kalıcı filigranı;
   JPEG + küçültmeye dayanır, yalnızca şüphe).
4. **Sınıflandırıcı model** (`YZ_MODEL`, Hugging Face): imzası silinmiş görseller için olasılık.

Ölçümler (200 gerçek yol fotoğrafı): katman 1–3 hiç yanlış alarm vermedi. Model (`haywoodsloan/ai-image-detector-deploy`,
eşik 0.90) 2/200 gerçek fotoğrafı şüpheli saydı; yapay zekâ örneklerinin %30'unu yakaladı.

| Karar | Ne olur | Vatandaşa `durum` |
|---|---|---|
| `yapay` (1, 2 ya da SD filigranı: `trainedAlgorithmicMedia`, üretici izi) | İş açılmaz, `kumelenmeyen_ihbarlar`'a `neden='yapay_zeka'`, `inceleme_durumu='kapandi'` | `reddedildi` |
| `supheli` (TrustMark filigranı, model eşiği aştı ya da köken "bilgisayar üretimi") | İş açılmaz, `neden='yapay_zeka_suphesi'`, belediye onaylar/reddeder | `inceleme` |
| `temiz` | Normal akış; sonuç `sahte_kontrol.yapay_zeka` içinde saklanır | `iletildi` |

Google SynthID filigranını okuyan açık bir geliştirici API'si olmadığı için kullanılmıyor.
`yapay_zeka` alanı: `{karar, kanit: c2pa|meta|filigran|model, skor, uretici, filigran: {tur, kimlik, sema} | null, aciklama}`.

**`kumelenmeyen_ihbarlar`** tablosu kümeye girmeyen her ihbarı kalıcı tutar (önceden yalnız bellekteydi):
`neden` = yapay_zeka | yapay_zeka_suphesi | tespit_yok | kayit_hatasi | cozulen_yer_belirsiz | eski_goruntu,
`inceleme_durumu` = bekliyor | onaylandi | reddedildi | kapandi.

| Uç | Açıklama |
|---|---|
| `GET /panel/inceleme?durum=bekliyor\|onaylandi\|reddedildi\|kapandi\|tum` | Eski alanlara ek: `kaynak`, `inceleme_durumu`, `yapay_zeka` {karar, kanit, skor, uretici, aciklama}, `ise_donusturulebilir` |
| `POST /panel/inceleme/{ihbar_id}/onayla` | İhbarı işe dönüştürür → `{durum:"onaylandi", kume_id}`. Arıza tespiti yoksa ya da sunucu yeniden başladıysa 409 |
| `POST /panel/inceleme/{ihbar_id}/reddet` | `{durum:"reddedildi"}`; bekleyen değilse 404 |
| `GET /panel/analiz?gun=7` (1–90) | Dönem özeti, aşağıda |

`GET /panel/analiz` yanıtı:
```json
{"donem": {"gun": 7, "baslangic": "...", "bitis": "..."},
 "ozet": {"gelen_ihbar": 37, "vatandas_ihbari": 37, "kamera_tespiti": 0, "ise_donusen_ihbar": 33,
          "yeni_is": 23, "cozulen_is": 0, "acik_is": 23, "acik_is_oncelik": {"P1": 1, "P2": 13, "P3": 9},
          "ortalama_cozum_saat": null, "yapay_zeka_elenen": 2, "yapay_zeka_suphesi": 2, "inceleme_bekleyen": 1},
 "kaynaklar": {"vatandas": 37},
 "kumelenmeyen_nedenleri": {"yapay_zeka": 2, "yapay_zeka_suphesi": 2, "tespit_yok": 1},
 "birimler": [{"birim": "Fen İşleri Müdürlüğü", "yeni_is": 14, "cozulen_is": 0, "acik_is": 14, "acil_acik": 1,
               "ortalama_cozum_saat": null}],
 "gunluk": [{"tarih": "2026-12-12", "gelen": 37, "cozulen": 0, "yapay_zeka": 4}],
 "not": null}
```
`gelen_ihbar` = işe dönüşen ihbarlar + kümeye girmeyenler (onaylanan ihbar bir kez sayılır).

## İklim katmanı (gis/iklim_katmani.py, gis/karbon.py; modeller: iklim/, Kişi 1)
İklim bilgisi **yalnızca gösterilir**: öncelik skoru formülü değişmez. Telefon vb. kişisel veri bu uçlara girmez.
Modeller `models/bozulma_risk.joblib` ve `models/sel_risk.joblib` (repoya girmez; Colab defteri
`notebooks/iklim_risk_colab.ipynb` ile eğitilir, **scikit-learn sürümü backend'dekiyle aynı ana sürüm olmalı**).
Hava: Open-Meteo, 1 saat önbellek (hata 60 sn); ağ ya da model yoksa uç **503** döner, çökme olmaz.

| Uç | Açıklama |
|---|---|
| `GET /panel/iklim` | Karabük için yol bozulma riski (16 gün) + sel riski. Panel anahtarı ister (yoksa 401) |
| `GET /panel/iklim?senaryo=saganak` | Demo: yarına 45 mm yağış yazılır. `senaryo` doluysa panelde **"Senaryo, gerçek tahmin değil"** yazmalı |
| `GET /panel/kume/{id}` | Çukur kümelerinde `karbon` alanı (su/elektrik/kaldırımda `null`) |
| `GET /panel/analiz` | Yanıta `iklim` bölümü eklenir |
| `GET /saglik` | `iklim_modelleri`: iki model dosyası da var mı |

`GET /panel/iklim` yanıtı (`iklim/risk.py > konum_riski` + `sel.oncelikli_noktalar`):
```json
{"bozulma": {"bugun": {"tarih": "2026-12-12", "oran": 0.76, "seviye": "dusuk"},
             "gunler": [{"tarih": "2026-12-13", "oran": 0.81, "seviye": "orta"}],
             "nedenler": {"donma_cozulme_gunu_14": 5, "islak_donma_cozulme_gunu_30": 7, "donlu_gun_30": 0,
                          "yagis_mm_30": 110.5, "kar_cm_30": 2.6, "ort_sicaklik_7": 1.0},
             "esik": {"orta": 0.78, "yuksek": 1.27}, "aciklama": "..."},
 "sel": {"gunler": [{"tarih": "2026-12-13", "yagis_mm": 45.0, "saatlik_max_mm": 15.0, "oran": 5.88, "seviye": "yuksek"}],
         "en_kotu_gun": {"...": "..."}, "uc_gun_icinde_uyari": true, "esik": {"orta": 0.98, "yuksek": 2.79},
         "aciklama": "...",
         "oncelikli_noktalar": [
           {"kume_id": 23, "sinif": "tikali_mazgal", "birim": "Su ve Kanalizasyon İdaresi", "enlem": 41.2, "boylam": 32.6,
            "bildirim_sayisi": 2, "oncelik_skoru": 45, "oncelik_seviyesi": "P3",
            "neden": "Tıkalı mazgal (vatandaş ihbarı)"}]},
 "senaryo": {"ad": "saganak", "aciklama": "Senaryo: yarın 45 mm sağanak (saatte en çok 15 mm). Gerçek tahmin değildir."},
 "konum": {"enlem": 41.2061, "boylam": 32.6204}, "guncelleme": "...", "hava_kaynagi": "Open-Meteo Forecast API (...)"}
```
- `seviye`: `dusuk | orta | yuksek`. `oran`: 1 = normal (bozulma: normal hafta, sel: normal gün).
- `sel.oncelikli_noktalar`: yalnızca önümüzdeki 3 günde sel riski orta/yüksekse dolu (yoksa `[]`). Yalnızca açık
  **`tikali_mazgal`** kümeleri (vatandaşın seçimi); açık su arızası ayrı bir iştir, listeye girmez. Öncelik skoru, sonra
  bildirim sayısı (en çok 20).

**`karbon`** (iş emri kartı; `gis/karbon.py > kume_karbonu`):
```json
{"malzeme_kg": 40, "alan_m2": 0.5, "yontem": "soguk", "co2e_kg": 1.5, "beklerse_co2e_kg": 9.9,
 "erken_onarim_kazanci_kg": 8.4, "olcum": "varsayılan alan (0,5 m²)",
 "not": "Yaklaşık; katsayılar kaynaklı, soğuk asfalt katsayısı varsayım."}
```
- `malzeme_kg`: kümedeki ihbarların derinlik ölçümünden **en büyük** `derinlik.malzeme_kg` (`olcum: "derinlik modeli"`);
  ölçüm yoksa 0,5 m² varsayılır. Alan malzemeden geri hesaplanır.
- `beklerse_co2e_kg`: çukur onarılmazsa aynı alanda derin çökmeye (12 cm, sıcak asfalt) dönüşür varsayımıyla emisyon.
  `erken_onarim_kazanci_kg` = beklerse − şimdi (derin çukurda 0).

| Sabit | Değer | Kaynak / not |
|---|---|---|
| Sıcak asfalt, yüzey tabakası | 60 kg CO₂e/ton | Heidelberg Materials, *Road to Net Zero: Asphalt* (asPECT) |
| Serme / uygulama | 2,5 kg CO₂e/ton | Aynı kaynak (~2–3 kg/t) |
| Sektör ortalaması (karşılaştırma) | 52,2 kg CO₂e/ton | MPA (UK) sektör EPD'si 2024, A1–A3 |
| Soğuk asfalt yaması | sıcak × 0,6 (**varsayım**) | Yayımlanmış EPD yok; derlemeler %40–60 düşüş bildiriyor, alt sınır alındı |
| Yöntem | yüzeysel → soğuk; orta, derin → sıcak | `demo_verisi.py` / backend tadilat talimatı |
| Asfalt yoğunluğu, fire, derinlik | 2300 kg/m³, %15, 3/6/12 cm | `backend/app/derinlik.py` ile aynı |

`GET /panel/analiz` yanıtındaki **`iklim`** bölümü (`iklim_katmani.iklim_analizi`):
```json
"iklim": {
  "hava": {"yagis_mm": 30.4, "donma_cozulme_gunu": 5, "en_yagisli_gun": "2026-12-09", "gun_sayisi": 7},
  "bozulma_bugun": {"seviye": "dusuk", "oran": 0.76},
  "sel_uyarisi_3_gun": false,
  "yagisli_gunlerde_su_arizasi": {"yagisli_gun": 6, "kuru_gun": 1, "yagisli_gun_ort": 2.3, "kuru_gun_ort": 0.5, "kat": 4.6},
  "karbon": {"cozulen_cukur_co2e_kg": 18.4, "cozulen_cukur_sayisi": 3,
             "acik_cukur_erken_onarim_kazanci_kg": 96.0, "acik_cukur_sayisi": 7, "not": "Yaklaşık."},
  "kaynak": "Open-Meteo Forecast API (son 92 gün + 16 gün tahmin)"}
```
- `hava`: dönemin **geçmiş** günleri (bugünden önceki `gun` gün): toplam yağış, donma-çözülme günü (en düşük < 0 < en yüksek).
- `yagisli_gunlerde_su_arizasi`: yağış ≥ 1 mm olan günler "yağışlı"; günlük ortalama su arızası ihbarı. `kat` = yağışlı/kuru
  (kuru günlerde hiç ihbar yoksa `null`). Panel: "Yağışlı günlerde su arızası X kat".
- `karbon`: dönemde kapanan çukurların `co2e_kg` toplamı + açık yüzeysel/orta çukurların `erken_onarim_kazanci_kg` toplamı.
- Ağ ya da model yoksa: `"iklim": {"hata": "İklim verisi alınamadı", "ayrinti": "...", "karbon": {...}}`; analizin geri kalanı
  aynen döner. Veritabanı yoksa (sahte mod) su ihbarı ve karbon sıfır, hava yine gelir; `oncelikli_noktalar` `[]`.

