"""Adım 2a - YOLO eğitimi (Colab GPU önerilir).

  python egit.py --data ../data/processed/birlesik/data.yaml --model yolo11s.pt --epochs 80
  python egit.py ... --model yolov8m.pt   # daha büyük alternatif
"""
import argparse
from ultralytics import YOLO


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--model", default="yolo11s.pt")
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--project", default="runs")
    ap.add_argument("--name", default="altyapi_yolo11s")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()

    if a.resume:
        YOLO(f"{a.project}/{a.name}/weights/last.pt").train(resume=True)
        return

    model = YOLO(a.model)
    model.train(
        data=a.data, epochs=a.epochs, imgsz=a.imgsz, batch=a.batch,
        project=a.project, name=a.name, exist_ok=True,
        patience=25, cos_lr=True, close_mosaic=10, seed=42,
        # gece / gölge / yağmur dayanıklılığı için çevrimiçi augmentation
        hsv_h=0.015, hsv_s=0.6, hsv_v=0.5, fliplr=0.5, degrees=5.0,
        translate=0.1, scale=0.5, mosaic=1.0, mixup=0.1,
        plots=True,
    )
    metrics = model.val(data=a.data, split="val")
    print("mAP50:", metrics.box.map50, "mAP50-95:", metrics.box.map)
    for i, n in model.names.items():
        try:
            print(f"  {n:24s} mAP50={metrics.box.maps[i]:.3f}")
        except Exception:
            pass


if __name__ == "__main__":
    main()
