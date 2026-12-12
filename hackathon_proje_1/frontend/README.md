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

Backend'e geçiş yalnızca `VITE_USE_MOCK=false` yapmaktır. Backend'de CORS `http://localhost:5173` için açık olmalı.

## Ekranlar
- Birim sekmeleri (Tümü / Fen İşleri / Su İdaresi / Elektrik), öncelik skoruna göre sıralı iş listesi
- Öncelik haritası: P1 kırmızı, P2 turuncu, P3 sarı; daire büyüklüğü = bildirim sayısı
- İş emri kartı: fotoğraf + tespit kutusu, bildirim sayısı, skor dökümü, talimat, derinlik/malzeme, kök neden ve çelişki uyarıları
- İhbar formu: fotoğraf + açıklama + haritadan konum → `POST /ihbar`, sonuç kartı anında
- `bildirim_gonder: true` gelen ihbarda kırmızı uyarı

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
