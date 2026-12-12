"""Adım 4: OSM kritik noktaları (hastane, okul, itfaiye, ana yol).

Kullanım:
    python osm_kritik_noktalar.py indir   # Overpass'tan BİR KEZ indirir -> osm_kritik_noktalar.geojson
    python osm_kritik_noktalar.py yukle   # GeoJSON'u kritik_noktalar tablosuna yükler (tabloyu önce boşaltır)

Demo ilçesi: Karabük merkez (merkez 41.2061, 32.6204).
"""
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from veritabani import baglan

GEOJSON_DOSYASI = Path(__file__).with_name("osm_kritik_noktalar.geojson")
OVERPASS_SUNUCULARI = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

# Karabük merkez çevresi: güney, batı, kuzey, doğu (~4 km yarıçap)
BBOX = (41.170, 32.575, 41.240, 32.670)

AMENITY_TUR = {"hospital": "hastane", "school": "okul", "fire_station": "itfaiye"}
ANA_YOL_TIPLERI = "motorway|trunk|primary|secondary"


def _sorgu():
    b = ",".join(str(x) for x in BBOX)
    return f"""
    [out:json][timeout:60];
    (
      nwr["amenity"~"^(hospital|school|fire_station)$"]({b});
    );
    out center tags;
    way["highway"~"^({ANA_YOL_TIPLERI})$"]({b});
    out geom tags;
    """


def _ozellik(el):
    """Overpass öğesini GeoJSON Feature'a çevirir (uygun değilse None)."""
    etiket = el.get("tags", {})
    if "amenity" in etiket:
        tur = AMENITY_TUR.get(etiket["amenity"])
        if el["type"] == "node":
            koord = [el["lon"], el["lat"]]
        elif "center" in el:
            koord = [el["center"]["lon"], el["center"]["lat"]]
        else:
            return None
        geometri = {"type": "Point", "coordinates": koord}
    elif "highway" in etiket and el.get("geometry"):
        tur = "ana_yol"
        geometri = {
            "type": "LineString",
            "coordinates": [[p["lon"], p["lat"]] for p in el["geometry"]],
        }
    else:
        return None
    if tur is None:
        return None
    return {
        "type": "Feature",
        "properties": {"tur": tur, "ad": etiket.get("name"), "osm_id": f"{el['type']}/{el['id']}"},
        "geometry": geometri,
    }


def indir():
    veri = urllib.parse.urlencode({"data": _sorgu()}).encode()
    sonuc = None
    for url in OVERPASS_SUNUCULARI:
        try:
            istek = urllib.request.Request(url, data=veri, headers={"User-Agent": "kentgozu-hackathon"})
            with urllib.request.urlopen(istek, timeout=90) as yanit:
                sonuc = json.load(yanit)
            break
        except OSError as hata:
            print(f"{url} başarısız: {hata}")
    if sonuc is None:
        raise SystemExit("Hiçbir Overpass sunucusuna ulaşılamadı, biraz sonra tekrar deneyin.")
    ozellikler = [f for f in (_ozellik(el) for el in sonuc["elements"]) if f]
    GEOJSON_DOSYASI.write_text(
        json.dumps({"type": "FeatureCollection", "features": ozellikler}, ensure_ascii=False),
        encoding="utf-8",
    )
    _ozet(ozellikler)


def yukle():
    ozellikler = json.loads(GEOJSON_DOSYASI.read_text(encoding="utf-8"))["features"]
    with baglan() as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE kritik_noktalar RESTART IDENTITY")
            for f in ozellikler:
                cur.execute(
                    "INSERT INTO kritik_noktalar (tur, ad, geom) "
                    "VALUES (%s, %s, ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)::geography)",
                    (f["properties"]["tur"], f["properties"]["ad"], json.dumps(f["geometry"])),
                )
    conn.close()
    _ozet(ozellikler)


def _ozet(ozellikler):
    sayac = {}
    for f in ozellikler:
        sayac[f["properties"]["tur"]] = sayac.get(f["properties"]["tur"], 0) + 1
    print(f"{len(ozellikler)} kayıt:", sayac)


if __name__ == "__main__":
    komut = sys.argv[1] if len(sys.argv) > 1 else ""
    if komut == "indir":
        indir()
    elif komut == "yukle":
        yukle()
    else:
        print(__doc__)
