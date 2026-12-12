"""Adım 1b - Etiketleri ortak 0-5 sınıf sözlüğüne çevir, çukur alt sınıflarını ata,
dengele, augmentation uygula ve YOLO veri setini yaz.

Girdi : data/raw/*/meta.json (veri_indir.py üretir)
Çıktı : <out>/images/{train,val}, <out>/labels/{train,val}, <out>/data.yaml, <out>/rapor.json

Kullanım:
  python birlestir_yolo.py --raw ../data/raw --out ../data/processed/birlesik --config ../configs/sources.yaml
"""
import argparse, hashlib, json, random, re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import yaml
from PIL import Image, ImageOps

CLASSES = ["cukur_yuzeysel", "cukur_orta", "cukur_derin_cokme",
           "su_arizasi", "elektrik_arizasi", "kaldirim_tabela_hasari"]
MAX_SIDE = 1024  # diskte yer ve eğitim hızı için uzun kenar sınırı


# ----------------------------------------------------------------- sınıf eşleme
def norm(s):
    return re.sub(r"\s+", " ", str(s).strip().lower().replace("_", " "))


class Mapper:
    def __init__(self, cfg):
        self.neg = [norm(x) for x in cfg["negatives"]]
        self.rules = [([norm(k) for k in r["kw"]], r["to"]) for r in cfg["keyword_map"]]

    def resolve(self, name, default, explicit):
        if name in explicit:
            return explicit[name]
        n = norm(name)
        if any(x in n for x in self.neg):
            return None
        for kws, to in self.rules:
            if any(k in n for k in kws):
                return to
        return default


# ----------------------------------------------------------------- çukur alt sınıfı
def pothole_subclass(gray, box, rule):
    """box = (xc, yc, w, h) normalize. Alan oranı + iç/çevre koyuluk kontrastı."""
    xc, yc, w, h = box
    r = w * h
    lvl = 0 if r < rule["r_orta"] else (1 if r < rule["r_derin"] else 2)
    H, W = gray.shape
    x1, x2 = int((xc - w / 2) * W), int((xc + w / 2) * W)
    y1, y2 = int((yc - h / 2) * H), int((yc + h / 2) * H)
    x1, y1, x2, y2 = max(0, x1), max(0, y1), min(W, x2), min(H, y2)
    if x2 - x1 > 4 and y2 - y1 > 4:
        inner = gray[y1:y2, x1:x2].mean()
        px, py = max(2, (x2 - x1) // 2), max(2, (y2 - y1) // 2)
        ring = gray[max(0, y1 - py):min(H, y2 + py), max(0, x1 - px):min(W, x2 + px)]
        ring_mean = (ring.sum() - gray[y1:y2, x1:x2].sum()) / max(1, ring.size - (x2 - x1) * (y2 - y1))
        if ring_mean > 1 and (ring_mean - inner) / ring_mean > rule["dark_bump"]:
            lvl = min(2, lvl + 1)
    return lvl


def parse_line(line):
    p = line.split()
    if len(p) < 5:
        return None
    c, v = int(float(p[0])), [float(x) for x in p[1:]]
    if len(v) == 4:
        xc, yc, w, h = v
    else:  # poligon (segmentasyon) -> kutu
        xs, ys = v[0::2], v[1::2]
        x1, x2, y1, y2 = min(xs), max(xs), min(ys), max(ys)
        xc, yc, w, h = (x1 + x2) / 2, (y1 + y2) / 2, x2 - x1, y2 - y1
    if w <= 0.002 or h <= 0.002:
        return None
    return c, (min(max(xc, 0), 1), min(max(yc, 0), 1), min(w, 1), min(h, 1))


def group_key(sid, img_path):
    """Roboflow'un aynı fotoğraftan ürettiği kopyalar (.rf.<hash>) aynı gruba düşsün."""
    stem = Path(img_path).stem
    stem = re.split(r"\.rf\.", stem)[0]
    stem = re.sub(r"_(jpg|jpeg|png)$", "", stem, flags=re.I)
    return f"{sid}/{stem}"


def load_records(raw, cfg):
    mapper, rule = Mapper(cfg), cfg["pothole_rule"]
    records, unmapped = [], Counter()
    for mf in sorted(Path(raw).glob("*/meta.json")):
        meta = json.loads(mf.read_text(encoding="utf-8"))
        names, default, explicit = meta["names"], meta["default"], meta.get("map") or {}
        tgt = {i: mapper.resolve(n, default, explicit) for i, n in enumerate(names)}
        print(f"[{meta['id']}] eşleme: " + ", ".join(f"{n}->{tgt[i]}" for i, n in enumerate(names)))
        for img, lbl in meta["pairs"]:
            boxes, need_gray = [], False
            lines = Path(lbl).read_text().splitlines() if lbl and Path(lbl).exists() else []
            parsed = [x for x in (parse_line(l) for l in lines) if x]
            for c, b in parsed:
                t = tgt.get(c, default)
                if t is None:
                    unmapped[f"{meta['id']}:{names[c] if c < len(names) else c}"] += 1
                    continue
                boxes.append([t, b]); need_gray |= (t == "pothole")
            if need_gray:
                try:
                    g = np.asarray(ImageOps.exif_transpose(Image.open(img)).convert("L"), dtype=np.float32)
                except Exception:
                    continue
                for bx in boxes:
                    if bx[0] == "pothole":
                        bx[0] = pothole_subclass(g, bx[1], rule)
            records.append({"img": img, "sid": meta["id"], "group": group_key(meta["id"], img),
                            "boxes": [(int(t), b) for t, b in boxes]})
    return records, unmapped


# ----------------------------------------------------------------- augmentation
def build_aug():
    import albumentations as A
    bp = A.BboxParams(format="yolo", label_fields=["cls"], min_visibility=0.3)
    return {
        "gece": A.Compose([A.HorizontalFlip(p=0.5),
                           A.RandomBrightnessContrast((-0.55, -0.3), (-0.1, 0.2), p=1),
                           A.GaussNoise(p=0.5)], bbox_params=bp),
        "yagmur": A.Compose([A.HorizontalFlip(p=0.5), A.RandomRain(p=1, blur_value=3, brightness_coefficient=0.8),
                             A.MotionBlur(blur_limit=5, p=0.5)], bbox_params=bp),
        "golge": A.Compose([A.HorizontalFlip(p=0.5), A.RandomShadow(p=1),
                            A.RandomBrightnessContrast(0.15, 0.15, p=0.5)], bbox_params=bp),
        "bulanik": A.Compose([A.HorizontalFlip(p=1), A.OneOf([A.GaussianBlur((3, 7)), A.MotionBlur(7)], p=1),
                              A.RandomBrightnessContrast(0.2, 0.2, p=0.5)], bbox_params=bp),
    }


def load_img(path):
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    if max(im.size) > MAX_SIDE:
        im.thumbnail((MAX_SIDE, MAX_SIDE))
    return im


def save(im, boxes, out, split, name):
    im.save(out / "images" / split / f"{name}.jpg", quality=92)
    (out / "labels" / split / f"{name}.txt").write_text(
        "".join(f"{c} {b[0]:.6f} {b[1]:.6f} {b[2]:.6f} {b[3]:.6f}\n" for c, b in boxes))


# ----------------------------------------------------------------- ana akış
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--out", default="data/processed/birlesik")
    ap.add_argument("--config", default="configs/sources.yaml")
    ap.add_argument("--no-aug", action="store_true")
    a = ap.parse_args()
    cfg = yaml.safe_load(open(a.config, encoding="utf-8"))
    bal = cfg["balance"]; rng = random.Random(bal["seed"])
    out = Path(a.out)
    for s in ("train", "val"):
        (out / "images" / s).mkdir(parents=True, exist_ok=True)
        (out / "labels" / s).mkdir(parents=True, exist_ok=True)

    records, unmapped = load_records(a.raw, cfg)
    if unmapped:
        print("Atılan (eşlenmeyen) sınıflar:", dict(unmapped.most_common(30)))

    # grup bazlı train/val ayrımı (aynı fotoğrafın kopyaları iki tarafa dağılmasın)
    def is_val(r):
        h = int(hashlib.md5(r["group"].encode()).hexdigest(), 16) % 1000
        return h < bal["val_ratio"] * 1000

    pos = [r for r in records if r["boxes"]]
    bg = [r for r in records if not r["boxes"]]
    rng.shuffle(pos); rng.shuffle(bg)

    # 1) üst sınır: sınıf sayısı max'ı aşmışsa, yalnız o sınıfı içeren görüntüyü alma
    cnt, kept = Counter(), []
    for r in pos:
        cls = {c for c, _ in r["boxes"]}
        if any(cnt[c] < bal["max_per_class"] for c in cls):
            kept.append(r); cnt.update(cls)
    train = [r for r in kept if not is_val(r)]
    val = [r for r in kept if is_val(r)]
    n_bg = int(bal["background_ratio"] * len(kept))
    train += [r for r in bg[:n_bg] if not is_val(r)]
    val += [r for r in bg[:n_bg] if is_val(r)]

    # 2) yaz
    def dump(rs, split):
        for i, r in enumerate(rs):
            try:
                save(load_img(r["img"]), r["boxes"], out, split, f"{r['sid'][:40]}__{i:06d}")
            except Exception as e:  # noqa
                print("  bozuk görüntü atlandı:", r["img"], e)
    dump(train, "train"); dump(val, "val")

    # 3) alt sınır: az örnekli sınıflar için augmentation ile çoğaltma (yalnız train)
    tr_cnt = Counter(c for r in train for c in {c for c, _ in r["boxes"]})
    aug_made = Counter()
    if not a.no_aug:
        augs = build_aug(); keys = list(augs)
        for c in range(len(CLASSES)):
            have = tr_cnt[c]
            if have == 0 or have >= bal["min_per_class"]:
                continue
            pool = [r for r in train if any(cc == c for cc, _ in r["boxes"])]
            need = min(bal["min_per_class"] - have, have * 5)  # en fazla 5 kat çoğalt
            for k in range(need):
                r = pool[k % len(pool)]
                try:
                    arr = np.asarray(load_img(r["img"]))
                    t = augs[keys[k % len(keys)]](image=arr, bboxes=[b for _, b in r["boxes"]],
                                                  cls=[cc for cc, _ in r["boxes"]])
                except Exception:
                    continue
                if not t["bboxes"]:
                    continue
                bxs = [(int(cc), tuple(b)) for cc, b in zip(t["cls"], t["bboxes"])]
                save(Image.fromarray(t["image"]), bxs, out, "train", f"aug_{keys[k % len(keys)]}_{c}_{k:05d}")
                aug_made[c] += 1

    # 4) data.yaml + rapor
    (out / "data.yaml").write_text(yaml.safe_dump({
        "path": str(out.resolve()), "train": "images/train", "val": "images/val",
        "names": {i: n for i, n in enumerate(CLASSES)}}, allow_unicode=True, sort_keys=False), encoding="utf-8")

    def box_count(split):
        c = Counter()
        for f in (out / "labels" / split).glob("*.txt"):
            for l in f.read_text().splitlines():
                c[int(l.split()[0])] += 1
        return c
    rep = {"train_goruntu": len(list((out / "images/train").glob("*.jpg"))),
           "val_goruntu": len(list((out / "images/val").glob("*.jpg"))),
           "train_kutu": {CLASSES[k]: v for k, v in sorted(box_count("train").items())},
           "val_kutu": {CLASSES[k]: v for k, v in sorted(box_count("val").items())},
           "augment_eklenen_goruntu": {CLASSES[k]: v for k, v in aug_made.items()},
           "kaynak_basina": dict(Counter(r["sid"] for r in kept))}
    (out / "rapor.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    eksik = [CLASSES[c] for c in range(len(CLASSES)) if box_count("train")[c] == 0]
    if eksik:
        print("UYARI: hiç örneği olmayan sınıflar:", eksik, "-> Roboflow anahtarını kontrol et.")


if __name__ == "__main__":
    main()
