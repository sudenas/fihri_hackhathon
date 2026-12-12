"""Panel uyumluluk kontrolü (Kişi 4): backend, React panelinin beklediği JSON'u döndürüyor mu?

Yalnızca standart kütüphane; kurulum gerekmez. Backend açıkken, repo kökünden:
    python hackathon_proje_1/frontend/scripts/panel_kontrol.py
    python hackathon_proje_1/frontend/scripts/panel_kontrol.py --anahtar <PANEL_ANAHTARI> --foto ornek.jpg

--foto verilirse POST /ihbar da denenir (kümelere 1 test ihbarı ekler).
Çıkış kodu 0 = panel bu backend ile çalışır, 1 = panelin bozulacağı bir sorun var.

Kontrol edilen uçlar backend/app/main.py ile aynıdır:
  POST /ihbar  ·  GET /panel/kumeler  ·  GET /panel/kume/{id}  ·  GET /panel/foto/{dosya}  ·  GET /saglik
Panelin hangi alanı nerede kullandığı: hackathon_proje_1/frontend/README.md > "Panelin kullandığı alanlar"
"""
import argparse
import json
import mimetypes
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

PANEL = "http://localhost:5173"
BIRIMLER = {"Fen İşleri Müdürlüğü", "Su ve Kanalizasyon İdaresi", "Elektrik / Aydınlatma Birimi"}
SINIFLAR = {"cukur_yuzeysel", "cukur_orta", "cukur_derin_cokme",
            "su_arizasi", "elektrik_arizasi", "kaldirim_tabela_hasari", "tikali_mazgal"}

hatalar = 0
_cors_bildirildi = False


def ok(m): print(f"  ✓ {m}")
def uyari(m): print(f"  ! {m}")


def hata(m):
    global hatalar
    hatalar += 1
    print(f"  ✗ {m}")


def istek(api, yol, anahtar=None, veri=None, basliklar=None, ham=False):
    global _cors_bildirildi
    h = {"Origin": PANEL, **(basliklar or {})}
    if anahtar:
        h["X-Panel-Anahtari"] = anahtar
    req = urllib.request.Request(f"{api}{yol}", data=veri, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            if not r.headers.get("access-control-allow-origin") and not _cors_bildirildi:
                _cors_bildirildi = True
                hata(f"CORS: {PANEL} izinli değil → tarayıcı panelin isteklerini engeller (.env > CORS_ADRESLERI)")
            govde = r.read()
            return govde if ham else json.loads(govde.decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:250]}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"bağlanılamadı ({e.reason})") from None


def sayi_mi(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def kume_kontrol(k, etiket, detay=False):
    """Panelin bozulacağı eksikler ✗, kartta boş kalacaklar !."""
    kid = k.get("kume_id", k.get("id"))
    if kid is None:
        hata(f"{etiket}: kume_id / id yok")
    for a in ("enlem", "boylam"):
        if not sayi_mi(k.get(a)):
            hata(f"{etiket}: {a} sayı değil ya da yok ({k.get(a)!r}) → küme haritada görünmez")
    if k.get("birim") not in BIRIMLER:
        hata(f"{etiket}: birim \"{k.get('birim')}\" panel sekmeleriyle eşleşmez (scripts/cukur_karar.py > BIRIM)")
    if k.get("sinif") not in SINIFLAR:
        hata(f"{etiket}: sınıf \"{k.get('sinif')}\" bilinmiyor (configs/classes.txt)")
    if not sayi_mi(k.get("oncelik_skoru")):
        hata(f"{etiket}: oncelik_skoru sayı değil → sıralama bozulur")
    if k.get("oncelik_seviyesi") not in ("P1", "P2", "P3"):
        uyari(f"{etiket}: oncelik_seviyesi P1/P2/P3 değil; panel skordan hesaplar")
    if not sayi_mi(k.get("bildirim_sayisi")):
        hata(f"{etiket}: bildirim_sayisi yok → yeni ihbar uyarısı çalışmaz")

    b = k.get("skor_bilesenleri")
    if not isinstance(b, dict):
        uyari(f"{etiket}: skor_bilesenleri yok; panel hasar/aciliyet/kritik_yakinlik puanlarından hesaplar")
    elif sayi_mi(k.get("oncelik_skoru")):
        top = sum(b.get(x) or 0 for x in ("hasar_siddeti", "tekrar", "kritik_yakinlik", "aciliyet"))
        if abs(min(100, top) - k["oncelik_skoru"]) > 1:
            uyari(f"{etiket}: skor_bilesenleri toplamı {top} ≠ oncelik_skoru {k['oncelik_skoru']}")
    if not k.get("foto_url"):
        uyari(f"{etiket}: foto_url yok → iş emri kartında fotoğraf görünmez")

    if detay:
        ih = k.get("ihbarlar")
        if not isinstance(ih, list) or not ih:
            uyari(f"{etiket}: ihbarlar listesi yok/boş → kartta bildirim geçmişi ve tespit kutusu görünmez")
            return
        i0 = ih[0]
        if not (isinstance(i0.get("bbox"), list) and len(i0["bbox"]) == 4):
            uyari(f"{etiket}: ihbarlar[0].bbox [x1,y1,x2,y2] değil → fotoğrafta kutu çizilmez")
        if k.get("sinif", "").startswith("cukur") and not any(i.get("derinlik") for i in ih):
            uyari(f"{etiket}: çukur kümesinde hiçbir ihbarda 'derinlik' yok → kartta derinlik/malzeme görünmez")


def foto_kontrol(api, url, anahtar, etiket):
    if not url:
        return
    if url.startswith("http"):
        yol = url
    elif url.startswith("/"):
        yol = url
    else:
        hata(f"{etiket}: foto_url göreli ve '/' ile başlamıyor (\"{url}\") → panel bu adresi açamaz; "
             f"/panel/foto/... biçiminde olmalı")
        return
    try:
        veri = istek(api, yol, anahtar, ham=True) if not yol.startswith("http") else urllib.request.urlopen(yol, timeout=30).read()
        ok(f"{etiket}: fotoğraf açılıyor ({len(veri) // 1024} KB)")
    except Exception as e:  # noqa: BLE001
        hata(f"{etiket}: fotoğraf açılmıyor: {url} → {e}")


def multipart(alanlar, dosya_yolu):
    sinir = uuid.uuid4().hex
    p = Path(dosya_yolu)
    tip = mimetypes.guess_type(p.name)[0] or "image/jpeg"
    parca = [f"--{sinir}\r\nContent-Disposition: form-data; name=\"{a}\"\r\n\r\n{d}\r\n".encode() for a, d in alanlar.items()]
    parca.append(f"--{sinir}\r\nContent-Disposition: form-data; name=\"foto\"; filename=\"{p.name}\"\r\n"
                 f"Content-Type: {tip}\r\n\r\n".encode() + p.read_bytes() + b"\r\n")
    parca.append(f"--{sinir}--\r\n".encode())
    return b"".join(parca), {"Content-Type": f"multipart/form-data; boundary={sinir}"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--anahtar", default="", help="backend .env > PANEL_ANAHTARI (boşsa korumasız varsayılır)")
    ap.add_argument("--foto", help="POST /ihbar denemesi için fotoğraf (JPEG/PNG/WEBP)")
    a = ap.parse_args()
    api = a.api.rstrip("/")
    print(f"Backend: {api}\n")

    print("GET /saglik")
    try:
        s = istek(api, "/saglik")
        ok(f"aciliyet: {s.get('aciliyet_kaynak')} · gis: {s.get('gis_kaynak')} · "
           f"model: {s.get('model_var')} · derinlik: {s.get('derinlik_aktif')} · panel korumalı: {s.get('panel_korumali')}")
        if str(s.get("gis_kaynak", "")).startswith("sahte"):
            uyari(f"GIS sahte modülde ({s.get('gis_kaynak')}): kümeler bellekte, sunucu kapanınca silinir (PostGIS açık mı?)")
        if s.get("veritabani") is False:
            uyari("veritabani: false → PostGIS'e ulaşılamıyor")
        if s.get("sahte_ihbar_kontrolu") is False:
            uyari("sahte ihbar kontrolü kapalı (nlp/sahte_ihbar.py yüklenemedi) → kartta konum/tekrar rozetleri olmaz")
        if s.get("panel_korumali") and not a.anahtar:
            uyari("panel korumalı ama --anahtar verilmedi; panel uçları 401 dönecek")
    except Exception as e:  # noqa: BLE001
        hata(f"/saglik: {e}")
        print(f"\n✗ backend'e ulaşılamadı")
        sys.exit(1)

    yeni_no = None
    print("\nPOST /ihbar  (vatandaş)")
    if a.foto:
        try:
            govde, bas = multipart({"aciklama": "Panel kontrolü: okul önünde derin çukur, araç battı",
                                    "enlem": 41.2045, "boylam": 32.6225}, a.foto)
            t0 = time.time()
            y = istek(api, "/ihbar", veri=govde, basliklar=bas)
            sure = time.time() - t0
            (ok if sure < 15 else uyari)(f"yanıt {sure:.1f} sn")
            durum = y.get("durum")
            if durum not in ("iletildi", "inceleme", "soru", "eski_goruntu"):
                hata(f"bilinmeyen durum \"{durum}\" (iletildi | inceleme | soru | eski_goruntu)")
            # "soru": yakında düzeltilmiş yer -> mesaj yerine soru + duzeltme_tarihi gelir
            gerekli = ("ihbar_no", "soru", "duzeltme_tarihi") if durum == "soru" else ("ihbar_no", "mesaj")
            for alan in gerekli:
                (ok if y.get(alan) else hata)(f"\"{alan}\" " + ("var" if y.get(alan) else "yok (vatandaş ekranı boş kalır)"))
            if durum == "soru":
                uyari("bu nokta yakın zamanda düzeltilmiş: backend vatandaşa soru sordu (normal; test ihbarı yanıtsız kalır)")
            if y.get("durum") == "iletildi":
                for alan in ("kategori", "birim"):
                    if not y.get(alan):
                        uyari(f"durum 'iletildi' ama \"{alan}\" yok")
            sizan = [x for x in ("oncelik_skoru", "kume", "skor_bilesenleri", "kok_neden_uyarilari") if x in y]
            if sizan:
                uyari(f"vatandaş yanıtında iç bilgi var: {', '.join(sizan)} (vatandaşa gösterilmemeli)")
            yeni_no = y.get("ihbar_no")
        except Exception as e:  # noqa: BLE001
            hata(f"{e}  → multipart alanları: foto, aciklama, enlem, boylam")
    else:
        uyari("--foto verilmedi, atlandı")

    print("\nGET /panel/kumeler  (belediye)")
    liste = []
    try:
        v = istek(api, "/panel/kumeler", a.anahtar)
        if not isinstance(v, list):
            hata(f"dizi dönmeli: {json.dumps(v, ensure_ascii=False)[:100]}")
        else:
            liste = v
            ok(f"{len(v)} küme")
            for k in v:
                kume_kontrol(k, f"küme #{k.get('kume_id', k.get('id'))}")
            skorlar = [k.get("oncelik_skoru") or 0 for k in v]
            if skorlar != sorted(skorlar, reverse=True):
                uyari("liste öncelik skoruna göre azalan sırada değil (panel yine de sıralar)")
            if v and not any(k.get("kok_neden_uyarilari") for k in v):
                uyari("hiçbir kümede kök neden uyarısı yok (demoda çukur + 20 m içinde su arızası olmalı)")
            eksik_birim = BIRIMLER - {k.get("birim") for k in v}
            if v and eksik_birim:
                uyari(f"şu birimlerde hiç küme yok: {', '.join(sorted(eksik_birim))}")
        b = istek(api, "/panel/kumeler?birim=" + urllib.parse.quote("Fen İşleri Müdürlüğü"), a.anahtar)
        if isinstance(b, list) and all(k.get("birim") == "Fen İşleri Müdürlüğü" for k in b):
            ok(f"?birim= süzgeci çalışıyor ({len(b)} küme)")
        else:
            hata("?birim= süzgeci başka birimleri de döndürüyor")
    except Exception as e:  # noqa: BLE001
        hata(str(e))

    print("\nGET /panel/kume/{id}  (iş emri kartı)")
    if liste:
        ornekler = [liste[0]] + [k for k in liste[1:] if str(k.get("sinif", "")).startswith("cukur")][:1]
        for ozet in ornekler:
            kid = ozet.get("kume_id", ozet.get("id"))
            try:
                k = istek(api, f"/panel/kume/{kid}", a.anahtar)
                kume_kontrol(k, f"/panel/kume/{kid}", detay=True)
                foto_kontrol(api, k.get("foto_url"), a.anahtar, f"/panel/kume/{kid}")
            except Exception as e:  # noqa: BLE001
                hata(f"/panel/kume/{kid}: {e}")
        try:
            istek(api, "/panel/kume/99999999", a.anahtar)
            uyari("olmayan küme 404 dönmedi")
        except RuntimeError as e:
            (ok if "404" in str(e) else uyari)(f"olmayan küme → {str(e)[:40]}")
    else:
        uyari("küme yok, atlandı" + (" (az önce gönderilen ihbar kümeye düşmedi mi?)" if yeni_no else ""))

    print("\nGET /panel/inceleme  (kümeye düşmeyen ihbarlar)")
    try:
        v = istek(api, "/panel/inceleme", a.anahtar)
        if not isinstance(v, list):
            hata("dizi dönmeli → panelde 'İnceleme bekleyen' sekmesi boş")
        else:
            ok(f"{len(v)} ihbar inceleme bekliyor")
            for i in v[:3]:
                eksik = [x for x in ("ihbar_id", "zaman", "aciklama", "inceleme_nedeni", "aciliyet") if x not in i]
                if eksik:
                    uyari(f"inceleme {i.get('ihbar_id')}: eksik alan → {', '.join(eksik)}")
                if not (sayi_mi(i.get("enlem")) and sayi_mi(i.get("boylam"))):
                    uyari(f"inceleme {i.get('ihbar_id')}: konum yok → haritada görünmez")
    except RuntimeError as e:
        (uyari if "404" in str(e) else hata)(f"/panel/inceleme: {e} → panel sekmeyi gizler")

    print("\nHarita katmanları")
    for yol, ad in (("/panel/yogun-bolgeler", "yoğun bölgeler"), ("/panel/kritik-noktalar", "kritik noktalar")):
        try:
            v = istek(api, yol, a.anahtar)
            if not (isinstance(v, dict) and v.get("type") == "FeatureCollection" and isinstance(v.get("features"), list)):
                hata(f"{yol}: GeoJSON FeatureCollection değil → panelde {ad} katmanı boş")
            elif not v["features"]:
                uyari(f"{yol}: boş ({ad} katmanı haritada görünmez; GIS sahte mi / OSM yüklendi mi?)")
            else:
                ok(f"{yol}: {len(v['features'])} {ad}")
        except Exception as e:  # noqa: BLE001
            uyari(f"{yol}: {e} → panelde {ad} katmanı boş kalır (panel çalışmaya devam eder)")

    if a.anahtar:
        print("\nPanel koruması")
        try:
            istek(api, "/panel/kumeler", "yanlis-anahtar")
            hata("yanlış anahtarla /panel/kumeler açıldı")
        except RuntimeError as e:
            (ok if "401" in str(e) else uyari)(f"yanlış anahtar → {str(e)[:40]}")

    print(f"\n{'✗ ' + str(hatalar) + ' sorun: panel bu haliyle bozulur' if hatalar else '✓ Panel bu backend ile çalışır'}"
          + ("" if hatalar else "  (! satırları kartta boş kalacak bilgileri gösterir)"))
    sys.exit(1 if hatalar else 0)


if __name__ == "__main__":
    main()
