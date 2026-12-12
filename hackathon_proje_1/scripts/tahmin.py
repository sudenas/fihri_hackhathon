"""Eğitilmiş modelle tahmin + karar kuralı -> JSON.

  python tahmin.py --model ../models/best.pt --img ornek.jpg [--conf 0.3]
"""
import argparse, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from cukur_karar import karar  # noqa: E402
from ultralytics import YOLO  # noqa: E402


def analiz(model, img_path, conf=0.3):
    r = model.predict(img_path, conf=conf, verbose=False)[0]
    h, w = r.orig_shape
    tespitler = [karar(int(b.cls), float(b.conf), b.xyxy[0].tolist(), w, h) for b in r.boxes]
    tespitler.sort(key=lambda d: (-d["hasar_siddeti_puani"], -d["guven"]))
    return {"goruntu": str(img_path), "boyut": [w, h], "tespit_sayisi": len(tespitler),
            "ana_tespit": tespitler[0] if tespitler else None, "tespitler": tespitler}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--img", required=True, nargs="+")
    ap.add_argument("--conf", type=float, default=0.3)
    a = ap.parse_args()
    m = YOLO(a.model)
    for p in a.img:
        print(json.dumps(analiz(m, p, a.conf), ensure_ascii=False, indent=2))
