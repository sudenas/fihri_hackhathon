# Frontend (Kişi 4): vatandaş uygulaması + belediye paneli (React + Leaflet)

| Adres | Kim | Ne yapar |
|---|---|---|
| `http://localhost:5173/vatandas` | Vatandaş (telefon) | Fotoğraf + açıklama + konum → `POST /ihbar`. Yalnızca backend'in kısa onayını gösterir (takip no, kategori, birim, mesaj). |
| `http://localhost:5173/` | Belediye çalışanı | Yalnızca takip eder: birim sekmeleri, öncelik haritası, iş emri kartı, yeni acil ihbar uyarısı. |

## Çalıştırma
```
cd hackathon_proje_1/frontend
npm install
copy .env.example .env      # macOS/Linux: cp
npm run dev                 # http://localhost:5173
```

| `.env` | Anlamı |
|---|---|
| `VITE_USE_MOCK` | `true`: sahte veri, backend gerekmez · `false`: gerçek backend |
| `VITE_API_URL` | Backend adresi (varsayılan `http://localhost:8000`) |
| `VITE_HARITA_MERKEZI` | Vatandaş haritasının açılış noktası (`enlem,boylam`), demo ilçesi Karabük |
| `VITE_PANEL_ANAHTARI` | İsteğe bağlı, yalnızca kendi bilgisayarında. Boşsa panel, backend 401 dönünce anahtarı sorar. |

**Öncelik adları:** API'deki P1/P2/P3 panelde **Acil müdahale** (75–100), **Öncelikli** (50–74), **Planlı** (0–49) olarak gösterilir (`src/sabitler.js > SEVIYE`).

**Düzeltildi akışı** (`backend/app/main.py`, `gis/cozum.py`):
- İş emri kartında **✓ Düzeltildi olarak işaretle** → onay + isteğe bağlı not → `POST /panel/kume/{id}/duzeltildi {cozum_notu}`. İş kapanır, **Açık işler / ✓ Düzeltilenler** seçicisinde "Düzeltilenler"e geçer.
- Vatandaş isteğe bağlı cep numarası bırakabilir (onay kutusu zorunlu). Düzeltilince SMS gider: **demo, gerçek SMS gönderilmez** (`backend/app/bildirim.py`, giden kutusu `GET /panel/bildirimler`, numara maskeli). Panelde numara görünmez.
- Aynı noktada aynı tür arıza son 14 günde düzeltildiyse vatandaşa sorulur: *"Fotoğrafı bu tarihten sonra mı çektiniz?"* (`durum: "soru"` → `POST /ihbar/{no}/yanit {cevap: evet | hayir | emin_degilim}`). Evet → yeni iş, "🔁 yeniden bozuldu"; Hayır → iş açılmaz; Emin değilim → inceleme listesi.

**İklim katmanı** (COP31'in iklim uyumu gündemiyle uyumlu; modeller `iklim/`, uçlar Kişi 3):
- Haritanın üstünde **İklim riski** kartı: yol bozulma riski (bugün + 16 gün, normalin kaç katı), son 14 günde donma-çözülme günü, 7 günlük yağış, sel uyarısı. `GET /panel/iklim`; uç yoksa kart gizlenir, 503'te "İklim verisi alınamadı".
- **🌧 Sağanak senaryosu (demo)** → `?senaryo=saganak`; kartta sarı "Senaryo, gerçek tahmin değil" etiketi.
- `sel.oncelikli_noktalar` → haritada 💧 ve "Sağanaktan önce açılacak mazgallar" listesi (tıklayınca iş emri açılır).
- İş emri kartında **🌱 Karbon (yaklaşık)**: `kume.karbon` (gis/karbon.py); CO₂e, beklerse oluşacak emisyon, erken onarım kazancı. Backend vermezse sahte modda aynı formül (`api.js > karbonHesapla`).
- **📊 Haftalık analiz** (üst çubuk): `GET /panel/analiz?gun=7|30`; özet, günlük gelen/düzeltilen, birimler, kümeye girmeyenler, `iklim` bölümü (varsa).
- Öncelik puanı iklimden **etkilenmez**; iklim yalnızca gösterilir.

**İnceleme bekleyen** sekmesi (`GET /panel/inceleme`): fotoğrafta arıza tespit edilemeyen ya da kaydedilemeyen ihbarlar. Aciliyeti 11 ve üstü olan yeni bir ihbar gelince lacivert uyarı çıkar. Backend bu ucu desteklemiyorsa sekme gizlenir.
**Sahte / tekrar ihbar rozetleri** (`ihbarlar[].sahte_kontrol`, `nlp/sahte_ihbar.py`): 📍 konum uyumsuz / doğrulandı / doğrulanamadı, 🔁 tekrar fotoğraf, 🕓 eski fotoğraf. Bilgi amaçlıdır; EXIF yoksa ihbar cezalandırılmaz.

**Demo:** telefonda (ya da 2. sekmede) `/vatandas`, projektörde panel. Panel her 5 sn'de yenilenir; yeni gelen ya da
bildirim sayısı artan kümede `bildirim_gonder` doğruysa kırmızı uyarı çıkar.
Sahte modda veri tarayıcının localStorage'ında tutulur (iki sekme aynı tarayıcıda olmalı); **SAHTE VERİ ↺** başa döndürür.
Telefondan: `npm run dev -- --host`, telefonda `http://<bilgisayar-IP>:5173/vatandas` (GPS yalnız HTTPS/localhost'ta çalışır; yoksa haritadan seçilir).

## Kurum kimliği (Karabük Belediyesi)
Ad, logo ve renkler tek dosyada: `src/kurum.js`.
- **Logo:** izinli logoyu `public/kurum/logo.svg` (ya da `logo.png`) olarak koyun; panel üst çubuğunda ve vatandaş sayfasında görünür. Yoksa nötr "K" monogramı. Koyu zemine oturur, beyaz/açık sürüm tercih edilir.
- **Renkler:** `KURUM.renk`. Şu anki çelik laciverti + orman yeşili taslaktır, belediyenin resmi renkleri değildir; resmi kodlar gelince yalnızca buradaki değerler değişir.
- P1/P2/P3 renkleri anlam taşır ve temadan bağımsızdır (`src/sabitler.js`).
- Vatandaş sayfasının altında "Hackathon prototipi. Resmi bir belediye hizmeti değildir." notu var (`KURUM.prototipNotu`).

## Backend ile bağlantı
Tüm çağrılar `src/api.js` içinde; uçlar `backend/app/main.py` ile aynı:

| Uç | Panelde |
|---|---|
| `POST /ihbar` (multipart: `foto`, `aciklama`, `enlem`, `boylam`) | vatandaş sonucu: `ihbar_no`, `durum`, `kategori`, `birim`, `mesaj` |
| `GET /panel/kumeler` (birim parametresiz; panel sekmeye göre kendisi süzer) | liste + harita |
| `GET /panel/kume/{id}` | iş emri kartı |
| `GET /panel/foto/{dosya}` | fotoğraf; `X-Panel-Anahtari` başlığıyla fetch → blob URL |
| `GET /panel/inceleme` | "İnceleme bekleyen" sekmesi |
| `POST /panel/kume/{id}/duzeltildi`, `GET /panel/kumeler?durum=kapali` | Düzeltildi düğmesi, "Düzeltilenler" listesi |
| `POST /ihbar/{no}/yanit` | vatandaşın "bu tarihten sonra mı çektiniz?" yanıtı |
| `GET /panel/iklim[?senaryo=saganak]` | iklim kartı, 💧 sağanak öncesi noktalar |
| `GET /panel/analiz?gun=` | Haftalık analiz ekranı |
| `GET /panel/yogun-bolgeler`, `GET /panel/kritik-noktalar` | harita katmanları |

Panel istekleri `X-Panel-Anahtari` başlığını gönderir (backend `.env` > `PANEL_ANAHTARI`). CORS: backend `.env` > `CORS_ADRESLERI` içinde `http://localhost:5173` olmalı.

### Panelin kullandığı alanlar
`src/api.js > kumeDuzelt` hem `backend/app/sahte.py` hem `gis/sorgular.py` çıktısını okur. Eksik alan paneli çökertmez; kartta o satır boş kalır ve konsola `[sözleşme]` yazılır.

| Alan | Nerede | Yoksa |
|---|---|---|
| `kume_id` (ya da `id`), `enlem`, `boylam` | liste, harita | konumsuz küme listede kalır, haritada görünmez |
| `sinif`, `birim`, `oncelik_skoru`, `oncelik_seviyesi`, `bildirim_sayisi` | liste, harita rengi/boyutu | seviye skordan hesaplanır |
| `bildirim_gonder` | kırmızı uyarı | gis/SOZLESME.md kuralıyla hesaplanır (skor ≥ 75 ya da elektrik / derin çukur) |
| `skor_bilesenleri` | kartta skor dökümü | `hasar_siddeti_puani`, `kritik_yakinlik_puani`, `aciliyet_puani`, `bildirim_sayisi`'ndan hesaplanır |
| `foto_url` | kartta fotoğraf | temsilci ihbarın `foto_url`/`foto_yolu`'su |
| `kok_neden_uyarilari`, `tadilat_talimati`, `en_yakin_kritik_nokta` | kart | satır gizlenir |
| `inceleme_gerekli`, `celiskili_ihbar_sayisi` | listede ve kartta "⚠ çelişki" | `ihbarlar[].celiski`'den sayılır (yalnız kartta) |
| `ihbarlar[]`: `bbox`, `guven`, `aciklama`, `risk_ifadeleri`, `celiski`, `derinlik`, `olusturma_zamani` | kartta tespit kutusu, derinlik, bildirim geçmişi, çelişki | satır gizlenir |

## Kontrol
Backend açıkken, repo kökünden (yalnız standart kütüphane):
```
python hackathon_proje_1/frontend/scripts/panel_kontrol.py --anahtar <PANEL_ANAHTARI> --foto ornek.jpg
```
`✗` = panel bozulur · `!` = kartta bir bilgi boş kalır · çıkış kodu 0 = panel bu backend ile çalışır. `--foto` 1 test ihbarı ekler.
