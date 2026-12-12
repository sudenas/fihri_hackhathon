"""API testi (FastAPI TestClient; sunucu başlatmaya gerek yok).

Veritabanında demo verisi yüklü olmalı (python demo_verisi.py).
POST testi ilçe dışı bir noktaya yazar ve kendi satırlarını siler.
"""
from fastapi.testclient import TestClient

from api import app
from veritabani import baglan

istemci = TestClient(app)
hata = 0


def kontrol(ad, kosul, detay=""):
    global hata
    hata += not kosul
    print(f"{'OK  ' if kosul else 'HATA'} {ad:40s} {detay}")


r = istemci.get("/saglik")
kontrol("GET /saglik", r.status_code == 200 and r.json() == {"durum": "ok"})

r = istemci.get("/kumeler")
liste = r.json()
kontrol("GET /kumeler", r.status_code == 200 and len(liste) > 0, f"{len(liste)} küme")

r = istemci.get("/kumeler", params={"birim": "Su ve Kanalizasyon İdaresi"})
kontrol("GET /kumeler?birim=Su...", r.status_code == 200 and
        all(k["birim"] == "Su ve Kanalizasyon İdaresi" for k in r.json()), f"{len(r.json())} küme")

r = istemci.get("/kumeler", params={"birim": "Yanlış Birim"})
kontrol("Geçersiz birim -> 422", r.status_code == 422, r.status_code)

r = istemci.get(f"/kume/{liste[0]['id']}")
kontrol("GET /kume/{id}", r.status_code == 200 and "ihbarlar" in r.json(), f"id={liste[0]['id']}")

r = istemci.get("/kume/999999")
kontrol("Olmayan küme -> 404", r.status_code == 404, r.status_code)

r = istemci.get("/yogun-bolgeler")
kontrol("GET /yogun-bolgeler", r.status_code == 200 and r.json()["type"] == "FeatureCollection",
        f"{len(r.json()['features'])} bölge")

r = istemci.get("/kritik-noktalar")
turler = {f["properties"]["tur"] for f in r.json()["features"]}
kontrol("GET /kritik-noktalar (yolsuz)", r.status_code == 200 and "hastane" in turler and "ana_yol" not in turler,
        sorted(turler))
r = istemci.get("/kritik-noktalar", params={"yollar_dahil": True})
kontrol("GET /kritik-noktalar?yollar_dahil=true", any(f["properties"]["tur"] == "ana_yol" for f in r.json()["features"]))

r = istemci.get("/harita")
kontrol("GET /harita", r.status_code == 200 and "leaflet" in r.text and "text/html" in r.headers["content-type"])

ihbar = {"sinif": "elektrik_arizasi", "enlem": 41.40, "boylam": 32.90, "aciklama": "TEST: api",
         "hasar_siddeti_puani": 28, "aciliyet_puani": 13, "guven": 0.9, "bbox": [1, 2, 3, 4]}
r = istemci.post("/ihbar", json=ihbar)
s = r.json()
kontrol("POST /ihbar", r.status_code == 200 and s["yeni_mi"] and s["bildirim_gonder"],
        {k: s.get(k) for k in ("kume_id", "oncelik_skoru", "oncelik_seviyesi", "bildirim_gonder")})
r2 = istemci.post("/ihbar", json=ihbar)
kontrol("Aynı yere 2. POST -> aynı küme", r2.json()["kume_id"] == s["kume_id"] and r2.json()["bildirim_sayisi"] == 2)

# Backend'in gönderdiği derinlik ve çelişki açıklaması saklanıp detayda dönmeli
derin = {"goreli": 0.62, "seviye": "derin", "malzeme_kg": 120}
r3 = istemci.post("/ihbar", json={**ihbar, "sinif": "cukur_derin_cokme", "enlem": 41.41, "derinlik": derin,
                                  "celiski": True, "celiski_aciklama": "Açıklama su diyor, fotoğraf çukur"})
s3 = r3.json()
ihb = istemci.get(f"/kume/{s3['kume_id']}").json()["ihbarlar"][0]
kontrol("derinlik + celiski_aciklama saklanıyor",
        ihb["derinlik"] == derin and ihb["celiski_aciklama"].startswith("Açıklama su"), ihb["derinlik"])

for ad, bozuk in [("Bilinmeyen sınıf", {"sinif": "yangin"}), ("Hasar > 40", {"hasar_siddeti_puani": 55}),
                  ("Enlem yok", {"enlem": None}), ("bbox 3 eleman", {"bbox": [1, 2, 3]})]:
    r = istemci.post("/ihbar", json={**ihbar, **bozuk})
    kontrol(f"{ad} -> 422", r.status_code == 422, r.status_code)

with baglan() as conn, conn.cursor() as cur:
    cur.execute("DELETE FROM ihbarlar WHERE aciklama LIKE 'TEST:%%'")
    cur.execute("DELETE FROM kumeler WHERE id = ANY(%s)", ([s["kume_id"], s3["kume_id"]],))
conn.close()

print("\nTÜM TESTLER GEÇTİ" if hata == 0 else f"\n{hata} TEST BAŞARISIZ")
raise SystemExit(1 if hata else 0)  # CI başarısızlığı görsün
