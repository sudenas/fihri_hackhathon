# Frontend – Belediye kontrol paneli (React + Leaflet)

## Çalıştırma
```
cd hackathon_proje_1/frontend
npm install
cp .env.example .env      # Windows: copy .env.example .env
npm run dev               # http://localhost:5173
```

`.env`:
| Değişken | Anlamı |
|---|---|
| `VITE_API_URL` | FastAPI adresi (varsayılan `http://localhost:8000`) |
| `VITE_USE_MOCK` | `true`: sahte veri, backend gerekmez · `false`: gerçek backend |

| `VITE_HARITA_MERKEZI` | Vatandaş haritasının açılış noktası, `enlem,boylam` (demo ilçesi) |

Backend'e geçiş yalnızca `VITE_USE_MOCK=false` yapmaktır. Backend'de CORS `http://localhost:5173` için açık olmalı.
Panel tüm kümeleri `GET /kumeler` (birim parametresi olmadan) ile çeker ve sekmeye göre kendisi süzer; backend'de `birim` parametresi isteğe bağlı olmalı.
Telefondan denemek için: `npm run dev -- --host`, telefonda `http://<bilgisayar-IP>:5173/vatandas`. Telefon konumu (GPS) yalnızca HTTPS ya da localhost üzerinde çalışır; aksi halde konum haritadan seçilir.

## İki ayrı uygulama
| Adres | Kim kullanır | Ne yapar |
|---|---|---|
| `http://localhost:5173/vatandas` | Vatandaş (telefon) | Fotoğraf + açıklama + konum → `POST /ihbar`. Sonuçta yalnızca takip no, tespit edilen sorun, yönlendirilen birim ve kaç kişinin bildirdiği görünür; öncelik skoru ve iç uyarılar gösterilmez. |
| `http://localhost:5173/` | Belediye çalışanı | Yalnızca takip eder, ihbar eklemez. |

**Belediye paneli:**
- Birim sekmeleri (Tümü / Fen İşleri / Su İdaresi / Elektrik), öncelik skoruna göre sıralı iş listesi
- Öncelik haritası: P1 kırmızı, P2 turuncu, P3 sarı; daire büyüklüğü = bildirim sayısı
- İş emri kartı: fotoğraf + tespit kutusu, bildirim sayısı, skor dökümü, talimat, derinlik/malzeme, kök neden ve çelişki uyarıları
- Her 5 sn'de `GET /kumeler` ile yenilenir; yeni gelen ya da bildirim sayısı artan bir kümede `bildirim_gonder: true` ise kırmızı uyarı çıkar (başka birimin sekmesindeyken de)

**Demo:** Telefonda (ya da ikinci sekmede) `/vatandas`, projektörde panel. Vatandaş ihbarı gönderir, birkaç saniye içinde panelde uyarı belirir.
Sahte modda veri tarayıcının localStorage'ında tutulur; iki sekme aynı tarayıcıda olmalı. Paneldeki **SAHTE VERİ ↺** düğmesi veriyi başa döndürür.

## Birleştirme kontrolü
Backend ayağa kalkınca, panele bağlamadan önce:
```
npm run kontrol                                   # http://localhost:8000
npm run kontrol -- http://localhost:8000 foto.jpg # POST /ihbar da denenir (demo verisine 1 ihbar ekler)
```
CORS, eksik alan, konumsuz küme, farklı yazılmış birim adı, açılmayan fotoğraf ve POST alan adlarını denetler. `✗` panelin bozulacağı, `!` kartta bir şeyin boş kalacağı anlamına gelir.

Panel küçük farklara karşı korumalıdır (`src/api.js > kumeDuzelt`): string sayılar, `lat/lon` adları, farklı yazılmış birim adı, eksik `oncelik_seviyesi`, `bbox_xyxy`. Konumsuz küme listede kalır ama haritada gösterilmez. Her düzeltme tarayıcı konsoluna `[sözleşme]` diye yazılır.

## Backend'den beklenen JSON
Tüm çağrılar `src/api.js` içinde. Örnek veri: `src/mock/kumeler.json`.

**`GET /kumeler?birim=<birim adı>`** → küme dizisi (birim boşsa hepsi). **`GET /kume/{id}`** → tek küme, aynı alanlar:
```json
{
  "kume_id": 1, "sinif": "cukur_derin_cokme", "birim": "Fen İşleri Müdürlüğü",
  "enlem": 40.98712, "boylam": 29.02541,
  "bildirim_sayisi": 6, "oncelik_skoru": 90, "oncelik_seviyesi": "P1", "bildirim_gonder": true,
  "skor_bilesenleri": {"hasar_siddeti": 38, "tekrar": 25, "kritik_yakinlik": 15, "aciliyet": 12},
  "kritik_yakinlik_puani": 15, "kritik_nokta": "Moda İlkokulu · 40 m",
  "kok_neden_uyarilari": ["Önce SKİ kontrolü: 12 m yakında açık su arızası (Küme #2)"],
  "foto_url": "/fotolar/123.jpg",
  "tespitler": [ /* analiz_goruntu çıktısındaki tespit nesneleri */ ],
  "aciliyet": { /* aciliyet() çıktısı */ },
  "aciklama": "Okulun önündeki çukura araç battı.",
  "son_bildirim": "2026-12-12T06:00:00Z"
}
```

**`POST /ihbar`** (multipart: `foto`, `aciklama`, `enlem`, `boylam`) →
```json
{
  "ihbar_id": 42, "foto_url": "/fotolar/42.jpg", "enlem": 40.98, "boylam": 29.02, "aciklama": "...",
  "analiz": { "tespitler": [ ... ] },
  "aciliyet": { ... },
  "kume": { /* kaydet_ve_kumele çıktısı + skor_bilesenleri */ }
}
```

Notlar:
- `bbox` görüntünün **piksel** koordinatıdır `[x1,y1,x2,y2]`; kart gerçek görüntü boyutuna göre ölçekler. (`bbox_xyxy` adı da kabul edilir.)
- `foto_url` göreli dönerse başına `VITE_API_URL` eklenir.
- Birim adları `scripts/cukur_karar.py > BIRIM` ile birebir aynı olmalı.
