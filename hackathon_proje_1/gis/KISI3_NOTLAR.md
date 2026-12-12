# Kişi 3: Mekânsal katman + karar motoru (gis/)

Bu klasör KentGözü projesinde Kişi 3'ün işidir. Bu dosya, işe devam edecek kişiye (veya Claude'a) nerede kalındığını anlatır.

## Proje kısaca
Vatandaş fotoğraf + açıklama + GPS ile arıza bildirir. YOLO11s (Kişi 1) arıza sınıfını, BERTurk (Kişi 2) aciliyeti bulur.
Kişi 3 ihbarı PostGIS'e kaydeder, 15 m içindeki aynı türden ihbarları tek kümede birleştirir ve 0–100 öncelik skoru hesaplar.

Sınıflar: cukur_yuzeysel, cukur_orta, cukur_derin_cokme, su_arizasi, elektrik_arizasi, kaldirim_tabela_hasari

## GitHub
- Depo: https://github.com/sudenas/fihri_hackhathon, bu klasör depoda `hackathon_proje_1/gis/`, dal `sudenas_kisi3` (main'e henüz birleşmedi).
- Kişi 1'in backend'i (`hackathon_proje_1/backend/app/moduller.py`) `from gis.kumeleme import kaydet_ve_kumele, kumeleri_listele, kume_getir` yapar; içe aktarma başarısızsa uyarısız SAHTE modüle döner. `GET /saglik` -> `gis_kaynak` ile kontrol.
- Bilgisayardaki `Documents/fihri_hackhathon/gis` klasörü bir git çalışma kopyası değil; değişiklikleri depoya ayrıca taşımak gerekir.

## Ortam (çalışıyor)
- Windows, PowerShell. Docker Desktop kurulu.
- PostGIS: `docker compose up -d` (bu klasörde). Konteyner: `kentgozu_db`, kullanıcı/şifre/db: `kentgozu`, port 5432.
- SQL çalıştırmak: `Get-Content .\dosya.sql -Encoding UTF8 | docker exec -i kentgozu_db psql -U kentgozu`
- Python bağımlılıkları: `pip install -r requirements.txt`

## Dosyalar
- `docker-compose.yml`, `init/00_postgis.sql`, `init/01_tablolar.sql`: veritabanı ve tablolar (kumeler, ihbarlar, kritik_noktalar). Konumlar geography(Point,4326), mesafeler metre.
- `veritabani.py`: bağlantı (`baglan()`).
- `kumeleme.py`: `kaydet_ve_kumele(ihbar)`. ihbar sözlüğü: sinif, enlem, boylam (+ isteğe bağlı aciklama, foto_yolu, guven, bbox, alan_orani, tadilat_talimati, hasar_siddeti_puani 0-40, aciliyet_puani 0-15, risk_ifadeleri, celiski).
- `test_tekillestirme.py`: Adım 3 testi. GEÇTİ.
- `osm_kritik_noktalar.py`: `python osm_kritik_noktalar.py indir` (Overpass, yedek sunuculu) -> `osm_kritik_noktalar.geojson`; `python osm_kritik_noktalar.py yukle` -> kritik_noktalar tablosu (önce TRUNCATE). Demo ilçesi: **Karabük merkez**, bbox 41.170,32.575,41.240,32.670. İndirilen: 27 okul, 2 hastane, 98 ana yol parçası, 0 itfaiye (OSM'de bu alanda itfaiye işaretli değil).
- `test_kritik_yakinlik.py`: Adım 4 testi. GEÇTİ.
- `test_kok_neden.py`: Adım 5 testi. GEÇTİ.
- `test_oncelik.py`: Adım 6 testi. GEÇTİ.
- `yogun_bolgeler.py`: `yogun_bolgeler(birim=None)` -> GeoJSON FeatureCollection (Polygon bölgeler). DBSCAN açık KÜMELERİN merkezlerinde çalışır (ihbarlarda değil; aynı çukura 5 bildirim tek başına bölge sayılmasın diye). Yarıçap 75 m, en az 3 farklı arıza, poligon 20 m tamponlu. `test_yogun_bolgeler.py` GEÇTİ.
- `demo_verisi.py`: `python demo_verisi.py` ihbarlar+kumeler tablolarını BOŞALTIP 32 demo ihbarı yükler (22 küme). Koordinatlar OSM dosyasındaki gerçek hastane/okul/yollardan türetilir. Öne çıkanlar: KBÜ Eğitim Araştırma Hastanesi önünde derin çökme (küme 1, P1 83, hastaneye 35 m); Atatürk Bulvarı'nda 5 bildirimli çukur + 12 m yanında su arızası (küme 3, kök neden uyarısı) ve 5 arızalı yoğun bölge.
- `sorgular.py`: `kumeleri_listele(birim=None, durum="acik")` (skora göre azalan), `kume_detay(id)` (ihbarlar listesi + `en_yakin_kritik_nokta` {tur, ad, mesafe_m}; yoksa None). Çıktılar doğrudan JSON'a çevrilebilir.
- `test_demo_ve_sorgular.py`: Adım 8+9 testi, demo verisini yeniden yükler. GEÇTİ.
- `api.py`: FastAPI. `uvicorn api:app --reload --port 8000`, belgeler `/docs`. Uçlar: `POST /ihbar` (modellerden geçmiş ihbar, Pydantic doğrulamalı: sınıf listesi, hasar 0-40, aciliyet 0-15, bbox 4 eleman; hatalıysa 422), `GET /kumeler?birim=&durum=acik`, `GET /kume/{id}` (yoksa 404), `GET /yogun-bolgeler?birim=`, `GET /saglik`. CORS açık. Kişi 1 kendi uygulamasına `from api import router; app.include_router(router)` ile alabilir. `test_api.py` GEÇTİ.
- `harita.html`: Leaflet harita önizlemesi, API'den beslenir: `http://localhost:8000/harita` (sunucu açıkken). Kümeler öncelik rengiyle (daire büyüklüğü = bildirim sayısı, mavi halka = kök neden), yoğun bölgeler kesikli poligon, hastane/okul simgeleri, birim + P1/P2/P3 filtresi, tıklayınca puan dökümü ve bildirimler. `#kume=3` ile doğrudan bir küme açılır. Yeni uç: `GET /kritik-noktalar?yollar_dahil=false` (GeoJSON). Panel ekibi başlangıç noktası olarak kullanabilir.
- Türkçe birim adını URL'de UTF-8 kodlanmış gönder (Git Bash curl'ü bozuyor; tarayıcı/Python/JS sorunsuz).
- Windows'ta Türkçe çıktı için testleri `PYTHONIOENCODING=utf-8` ile çalıştır.

## Sözleşme (dönüş değeri, değiştirilmez)
```
kaydet_ve_kumele(ihbar) -> {
  "kume_id": 17, "yeni_mi": false, "bildirim_sayisi": 4,
  "kritik_yakinlik_puani": 15,
  "kok_neden_uyarilari": ["Önce SKİ kontrolü: 12 m yakında açık su arızası"],
  "oncelik_skoru": 81, "oncelik_seviyesi": "P1",
  "birim": "Fen İşleri Müdürlüğü", "bildirim_gonder": true
}
```

## Adımlar
1. [x] PostGIS'i Docker'da çalıştır
2. [x] Tablolar
3. [x] 15 m tekilleştirme (ST_DWithin), sayaç +1, merkez ağırlıklı ortalama, en ağır sınıf korunur
4. [x] OSM kritik noktalar (kumeleme.py: `_kritik_yakinlik`, eşikler `YAKINLIK_ESIKLERI`; ana yol ≤15 m: 10, ≤50 m: 5; puan her ekleme sonrası yeniden hesaplanıp kümeye yazılır): demo ilçesi için hastane, okul, itfaiye, ana yollar Overpass API'den BİR KEZ indirilip dosyaya kaydedilir (osm_kritik_noktalar.geojson), sonra kritik_noktalar tablosuna yüklenir. Kümenin merkezine en yakın kritik noktaya ST_Distance ile mesafe → 0–20 yakınlık puanı (ör. ≤50 m: 20, ≤150 m: 15, ≤300 m: 10, ≤500 m: 5, üstü: 0; ana yol için daha düşük ağırlık). Demo ilçesi: Karabük merkez.
5. [x] Kök neden uyarısı (`_kok_neden_guncelle`; su kümesi sonradan gelirse `_komsu_cukurlari_guncelle` 20 m içindeki çukurların uyarısını da yeniler): çukur kümesinin 20 m yakınında açık su kümesi varsa kok_neden_uyarilari'na "Önce SKİ kontrolü: X m yakında açık su arızası" eklenir (kumeler.kok_neden_uyarilari sütununa da yazılır).
6. [x] Öncelik skoru (`_oncelik_guncelle`, `tekrar_puani` = min(25,(n-1)*5), `oncelik_seviyesi`): hasar_siddeti (0-40, en ağır ihbardan) + tekrar (0-25, bildirim_sayisi'na göre, ör. min(25, (n-1)*5) ya da log ölçek) + kritik_yakinlik (0-20) + aciliyet (0-15). P1 ≥ 75, P2 50–74, P3 < 50. bildirim_gonder = skor ≥ 75 VEYA sınıf elektrik_arizasi VEYA cukur_derin_cokme. Kümeye yazılır, sözleşmedeki JSON döner.
7. [x] DBSCAN (scikit-learn, haversine) ile aktif ihbarlarda yoğun arıza bölgeleri; panel için GeoJSON döndüren fonksiyon.
8. [x] Demo verisi: tek ilçede 25–40 ihbar; birbirine yakın birkaç çukur (kümeleme görünsün), bir çukurun 20 m yakınında su arızası (kök neden görünsün), üç birimden örnekler. demo_verisi.py ile yüklenir.
9. [x] Kişi 1 için: GET /kumeler?birim= ve GET /kume/{id} uçlarının kullanacağı sorgu fonksiyonları (kumeleri_listele(birim), kume_detay(id)).

Tüm adımlar tamam. Kişi 1'e verilecekler: `api.py` (router) ya da doğrudan `kumeleme.kaydet_ve_kumele`, `sorgular.kumeleri_listele`, `sorgular.kume_detay`, `yogun_bolgeler.yogun_bolgeler`.
Kişi 1-2 için sözleşme notu: `SOZLESME.md` (alanlar, kim üretir, skor formülü, 422 örneği, entegrasyon). `hasar_siddeti_puani`'nı Kişi 1 üretir (`scripts/cukur_karar.py` > SIDDET: 15/25/38/34/40/18); demo verisi aynı değerleri ve talimatları kullanır. Demo ihbarlarının fotoğrafı yok (foto_yolu None); Kişi 1 gerçek demo fotoğrafı koymayı önerdi.
Sıfırdan kurulum: `docker compose up -d` -> `pip install -r requirements.txt` -> `python osm_kritik_noktalar.py yukle` -> `python demo_verisi.py`.

Her adımdan sonra küçük bir test yaz ve çalıştır. Gereksiz dosya bırakma.

## İklim katmanı (KISI3_IKLIM_GOREVLERI.md, A–E tamam)
- `iklim_katmani.py`: `GET /panel/iklim` (1 saat önbellek, ağ yoksa 503), sel uyarısında sağanak öncesi noktalar,
  haftalık analizin `iklim` bölümü. `karbon.py`: küme başına CO₂e ve erken onarım kazancı (`kume_detay.karbon`).
- Testler: `test_karbon.py` (DB'siz), `test_iklim_katmani.py` (ağsız; modeller varsa `risk.tahmin_et` de denenir). CI'da.
- Modeller Colab'da scikit-learn 1.10.0 ile eğitildi (backend venv'iyle aynı); Drive: `hackathon_proje_1/models/`.
  Sürüm farklıysa `risk.py` modeli reddeder.
