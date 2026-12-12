"""Sentetik vatandaş şikâyeti veri seti üretici (BERTurk ince ayarı için).

  python veri_uret.py --n 3000 --out sikayet_veri.csv

Etiketler
  aciliyet : dusuk | orta | yuksek
  kategori : cukur | su | elektrik | kaldirim_tabela
Etiket kuralı: arızanın kendi tehlikesi + bağlam. Güçlü bağlam (okul önü, çocuk,
yaralanma, ambulans...) seviyeyi bir basamak yükseltir.

Doğrulama ayrımı İFADE bazlıdır: her hücredeki arıza ifadelerinin ~%15'i yalnız
doğrulamada kullanılır, eğitimde hiç geçmez. Böylece doğrulama skoru ezberi değil
genellemeyi ölçer.

Sütunlar: id, metin, aciliyet, kategori, kaynak (sablon|elle), bolum (train|val), kontrol_et (1 = elle bakılacak)
"""
import argparse
import csv
import random
from collections import Counter

from ifadeler import (ACILIS, ELLE, GUCLU_BAGLAM, KALIP, KAPANIS, NOTR_KAPANIS,
                      TEHLIKE, YER, ZAMAN)

SEV = ["dusuk", "orta", "yuksek"]
# Güçlü bağlam (okul önü, çocuk, yaralanma...) seviyeyi yalnız insanlara/araçlara FİZİKSEL
# tehlike oluşturan arızalarda yükseltir. Boya, kir, su israfı, koku gibi sorunlar okul
# önünde de aynı seviyede kalır.
YUKSELIR = ("çukur", "oyuk", "delik", "çatlak", "kırık", "kırılmış", "parça", "çökme", "çökmüş",
            "sallan", "eğilmiş", "eğik", "yan yat", "devril", "sarkmış", "sarkmaya", "kapağı açık",
            "kapağı kırık", "açık duruyor", "aralık", "cızırd", "direği çatlamış", "karanlık", "yanmıyor",
            "göremiyor", "görmüyor", "takılıyor", "boşluk", "saçılmış", "kalkmış", "buz", "göl",
            "taşmak", "taşıyor", "birikiyor", "birikinti", "gölcük", "fokurd", "rampası", "yarısı yok",
            "çarpıyor", "değiyor", "yoldan yürüyor", "sökülmüş", "yerde", "levha yere düşmüş", "oynuyor",
            "oynamış", "kaymış", "hafif yüksek", "tümsek", "gevşe", "ufalan", "açılmış", "takırd",
            "yama", "kabar", "zikzak", "jant", "lastiği", "direksiyon", "sıçrayıp", "geçemiyor",
            "aşağı sarkmış", "dolanmış, ara ara ses", "balkonlara")
YUKSELMEZ = ("boşa", "nem tuttu", "şırıl", "basıncı", "koku", "sivrisinek", "yavaş gidiyor", "servisler",
             "su izi", "kaynıyor", "uğulduyor", "hırsızlık", "boya", "kirli", "kirlen", "yazım", "grafiti",
             "çıkartma", "afiş", "paslı", "paslan", "solmuş", "silinmiş", "sorun değil", "sorun yaratmıyor",
             "fark etmiyor", " ama ", "yosun", "duvara bakıyor", "renkte", "göz alıyor", "kuş yuva",
             "sararmış", "süs", "ince çatlak", "minik çatlak", "geç yanıyor", "geç açılıyor", "sabah da yanıyor", "gündüz de", "ot ")


def yukselir_mi(ifade):
    return any(k in ifade for k in YUKSELIR) and not any(k in f" {ifade} " for k in YUKSELMEZ)


TR_ASCII = str.maketrans("çğıöşüÇĞİÖŞÜâ", "cgiosuCGIOSUa")
OZEL_AD = ("Atatürk", "Cumhuriyet", "Yeni Mahalle")


def tr_kucuk_bas(s):
    if not s or s.startswith(OZEL_AD):
        return s
    return s[:1].replace("I", "ı").replace("İ", "i").lower() + s[1:]


def tr_buyuk_bas(s):
    return s[:1].replace("i", "İ").upper() + s[1:] if s else s


def yazim(metin, rnd):
    """Gerçekçi yazım çeşitliliği."""
    r = rnd.random()
    if r < 0.10:                                      # küçük harf, noktalama az
        return metin.replace("I", "ı").replace("İ", "i").lower().replace(".", "").replace(",", "")
    if r < 0.18:                                      # Türkçe karaktersiz
        return metin.translate(TR_ASCII).lower()
    if r < 0.22:                                      # BÜYÜK HARF
        return metin.replace("i", "İ").upper()
    if r < 0.27:                                      # bir harf atlatma (yazım hatası)
        k = metin.split()
        uzun = [i for i, w in enumerate(k) if len(w) > 5]
        if uzun:
            i = rnd.choice(uzun)
            j = rnd.randrange(1, len(k[i]) - 1)
            k[i] = k[i][:j] + k[i][j + 1:]
        return " ".join(k)
    return metin


def cumle(tehlike, hedef, guclu, rnd, kat=""):
    kalip = rnd.choice(KALIP)
    yer = rnd.choice(YER)
    yer_k = tr_kucuk_bas(yer or rnd.choice([y for y in YER if y]))
    s = kalip.format(acilis=rnd.choice(ACILIS), yer=yer, yer_k=yer_k, zaman=rnd.choice(ZAMAN), x=tehlike)
    s = " ".join(s.split())
    # açılıştan sonra küçük harf: "Sayın belediye, Sanayi..." -> "Sayın belediye, sanayi..."
    for ac in ACILIS:
        if ac.endswith(",") and s.startswith(ac + " "):
            s = ac + " " + tr_kucuk_bas(s[len(ac) + 1:])
            break
    s = tr_buyuk_bas(s)

    if s[-1] not in ".!?":
        s += "."
    ek = []
    if guclu:
        baglamlar = GUCLU_BAGLAM
        if hedef == "orta":           # düşükten yükselenlere trafik/ambulans bağlamı uymuyor
            baglamlar = [b for b in baglamlar if not any(t in b for t in ("mbulans", "tfaiye", "kaza", "otosiklet"))]
        if kat == "elektrik":         # "burada düştü" elektrik arızasına uymuyor
            baglamlar = [b for b in baglamlar if not any(d in b for d in ("düş", "kapaklan"))]
        b = rnd.choice(baglamlar)
        if rnd.random() < 0.3:
            s = b + " " + s
        else:
            ek.append(b)
    ek.append(rnd.choice(NOTR_KAPANIS) if rnd.random() < 0.5 else rnd.choice(KAPANIS[hedef]))
    s = " ".join([s] + [e for e in ek if e]).replace("..", ".").replace("!.", "!").replace("?.", "?")
    return yazim(s, rnd)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=3000)
    ap.add_argument("--out", default="sikayet_veri.csv")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--kontrol", type=int, default=250)
    ap.add_argument("--val_oran", type=float, default=0.15)
    a = ap.parse_args()
    rnd = random.Random(a.seed)

    # ifade bazlı train/val ayrımı
    havuz = {}
    for kat, d in TEHLIKE.items():
        for sev, liste in d.items():
            l = liste[:]
            rnd.shuffle(l)
            k = max(2, round(len(l) * a.val_oran))
            havuz[(kat, sev, "val")], havuz[(kat, sev, "train")] = l[:k], l[k:]

    satirlar, gorulen = [], set()
    for m, sev, kat in ELLE:
        satirlar.append((m, sev, kat, "elle", "train"))
        gorulen.add(m.lower())

    hucre = (a.n - len(ELLE)) // 12 + 1
    for kat in TEHLIKE:
        for hedef in SEV:
            uretilen, deneme = 0, 0
            while uretilen < hucre and deneme < hucre * 50:
                deneme += 1
                bolum = "val" if rnd.random() < a.val_oran else "train"
                guclu = False
                if hedef == "yuksek" and rnd.random() < 0.3:
                    taban, guclu = "orta", True
                elif hedef == "orta" and rnd.random() < 0.25:
                    taban, guclu = "dusuk", True
                else:
                    taban = hedef
                secenek = havuz[(kat, taban, bolum)]
                if guclu:
                    secenek = [x for x in secenek if yukselir_mi(x)]
                    if not secenek:           # bu bölümde uygun ifade yoksa bağlamsız kur
                        guclu, secenek = False, havuz[(kat, hedef, bolum)]
                m = cumle(rnd.choice(secenek), hedef, guclu, rnd, kat)
                if m.lower() in gorulen:
                    continue
                gorulen.add(m.lower())
                satirlar.append((m, hedef, kat, "sablon", bolum))
                uretilen += 1

    rnd.shuffle(satirlar)
    satirlar = satirlar[:a.n]
    kontrol = set(rnd.sample(range(len(satirlar)), min(a.kontrol, len(satirlar))))
    with open(a.out, "w", newline="", encoding="utf-8-sig") as f:   # BOM: Excel Türkçe'yi doğru açar
        w = csv.writer(f)
        w.writerow(["id", "metin", "aciliyet", "kategori", "kaynak", "bolum", "kontrol_et"])
        for i, (m, sev, kat, kaynak, bolum) in enumerate(satirlar, 1):
            w.writerow([i, m, sev, kat, kaynak, bolum, 1 if (i - 1) in kontrol else 0])

    ifade_sayisi = sum(len(l) for d in TEHLIKE.values() for l in d.values())
    print(f"{len(satirlar)} satır -> {a.out}  ({ifade_sayisi} arıza ifadesi, {len(KALIP)} kalıp)")
    print("aciliyet:", dict(Counter(s[1] for s in satirlar)))
    print("kategori:", dict(Counter(s[2] for s in satirlar)))
    print("bolum   :", dict(Counter(s[4] for s in satirlar)))


if __name__ == "__main__":
    main()
