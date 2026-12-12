"""Adım 1a - Veri setlerini indir.

Her kaynak için data/raw/<kaynak_id>/meta.json yazar:
  {"id", "names": [...], "default", "map", "pairs": [[goruntu_yolu, etiket_yolu|null], ...]}
Dosyalar kopyalanmaz; birleştirme betiği (birlestir_yolo.py) bu listeyi okur.

Kullanım:
  python veri_indir.py --config ../configs/sources.yaml --out ../data/raw [--only hf|roboflow]
  Roboflow için ortam değişkeni: ROBOFLOW_API_KEY
"""
import argparse, json, os, random, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")  # notebook çıktısını boğmasın

IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def log(*a):
    print(*a, flush=True)


def write_meta(out_dir: Path, sid, names, default, pairs, mapping=None):
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = {"id": sid, "names": names, "default": default, "map": mapping or {},
            "pairs": [[str(i), str(l) if l else None] for i, l in pairs]}
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    log(f"  -> {sid}: {len(pairs)} görüntü, sınıflar={names}")


def read_names(yaml_path: Path):
    d = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    n = d.get("names")
    if isinstance(n, dict):
        n = [n[k] for k in sorted(n, key=int)]
    return [str(x) for x in n]


def pair_yolo_tree(root: Path):
    """Klasör ağacındaki .../images/x.jpg <-> .../labels/x.txt eşleşmelerini bul."""
    pairs = []
    for img in root.rglob("*"):
        if img.suffix.lower() not in IMG_EXT or "images" not in img.parts:
            continue
        parts = list(img.parts)
        idx = len(parts) - 1 - parts[::-1].index("images")
        parts[idx] = "labels"
        lbl = Path(*parts).with_suffix(".txt")
        pairs.append((img, lbl if lbl.exists() else None))
    return pairs


# ---------------------------------------------------------------- Hugging Face
def hf_download_files(repo, files, local_dir, workers=16):
    from huggingface_hub import hf_hub_download

    def one(f):
        try:
            return Path(hf_hub_download(repo, f, repo_type="dataset", local_dir=local_dir))
        except Exception as e:  # noqa
            log("   indirilemedi:", f, e)
            return None

    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(one, files))


def hf_source(src, out_root: Path):
    from huggingface_hub import snapshot_download

    repo = src["repo"]
    sid = "hf__" + repo.replace("/", "__")
    local = out_root / sid / "files"
    log(f"[HF] {repo} ({src['kind']})")
    rng = random.Random(42)

    if src["kind"] == "yolo_full":
        snapshot_download(repo, repo_type="dataset", local_dir=local, max_workers=16)
        ymls = list(local.rglob("data.yaml")) + list(local.rglob("dataset.yaml"))
        if ymls:
            names = read_names(ymls[0])
        elif list(local.rglob("classes.txt")):
            names = list(local.rglob("classes.txt"))[0].read_text().split()
        else:
            names = ["0"]
        write_meta(out_root / sid, sid, names, src.get("default"), pair_yolo_tree(local), src.get("map"))
        return

    # Etiketleri (küçük metin dosyaları) git ile TEK seferde çek; görüntüler LFS işaretçisi
    # olarak kalır ve sadece seçilenler indirilir. (Dosya dosya indirmekten ~20 kat hızlı,
    # Hugging Face istek sınırına da takılmaz.)
    import subprocess
    git_dir = out_root / sid / "git"
    if not (git_dir / ".git").exists():
        env = dict(os.environ, GIT_LFS_SKIP_SMUDGE="1")
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:limit=200k",
                        f"https://huggingface.co/datasets/{repo}", str(git_dir)], check=True, env=env)
    subsets = src.get("subsets") or [""]
    for sub in subsets:
        pre = f"{sub}/" if sub else ""
        yml = next((git_dir / pre / n for n in ("data.yaml", "dataset.yaml") if (git_dir / pre / n).exists()), None)
        sub_names = read_names(yml) if yml else []
        if src["kind"] == "rdd":
            keep_ids = {i for i, n in enumerate(sub_names) if n.upper() == "D40"}
        else:
            keep = set(src.get("keep_names", []))
            keep_ids = {i for i, n in enumerate(sub_names) if n in keep}
        hits, background = [], []
        for lbl in (git_dir / pre / "labels").rglob("*.txt") if (git_dir / pre / "labels").exists() else []:
            ids = {int(l.split()[0]) for l in lbl.read_text().splitlines() if l.strip()}
            (hits if ids & keep_ids else background).append(lbl)
        log(f"   {sub or repo}: hedef sınıflı {len(hits)}, diğer {len(background)} etiket")
        rng.shuffle(hits); rng.shuffle(background)
        cap = src.get("max_images_per_subset", 10**9)
        chosen = hits[:cap]
        if src["kind"] == "rdd":           # çatlak-yalnız görüntülerden az sayıda arka plan
            chosen += background[: max(20, len(chosen) // 10)]
        # etiket -> görüntü yolu (repo içinde)
        want = []
        for lbl in chosen:
            rel = lbl.relative_to(git_dir).as_posix().replace("/labels/", "/images/", 1)
            if rel.startswith("labels/"):
                rel = "images/" + rel[len("labels/"):]
            stem = rel[:-4]
            img = next((stem + e for e in (".jpg", ".jpeg", ".png", ".JPG", ".PNG") if (git_dir / (stem + e)).exists()), None)
            if img:
                want.append((img, lbl))
        got = hf_download_files(repo, [w[0] for w in want], local)
        pairs = [(p, lbl) for (_, lbl), p in zip(want, got) if p is not None]
        # her alt küme ayrı kaynak: RDD'de ülkeden ülkeye sınıf numaraları farklı
        sub_id = f"{sid}__{sub}" if sub else sid
        write_meta(out_root / sub_id, sub_id, sub_names, src.get("default"), pairs, src.get("map"))


# ---------------------------------------------------------------- Roboflow
def roboflow_source(src, out_root: Path, rf):
    ws, proj_name = src["ws"], src["project"]
    sid = f"rf__{ws}__{proj_name}"
    dest = out_root / sid / "files"
    log(f"[Roboflow] {ws}/{proj_name}")
    try:
        proj = rf.workspace(ws).project(proj_name)
        ver = src.get("version")
        if ver is None:
            vers = proj.versions()
            if not vers:
                log("   sürüm yok, atlandı"); return
            ver = max(int(str(v.version).split("/")[-1]) for v in vers)
        if not (dest / "data.yaml").exists():
            proj.version(int(ver)).download("yolov8", location=str(dest), overwrite=True)
        names = read_names(dest / "data.yaml")
        write_meta(out_root / sid, sid, names, src.get("default"), pair_yolo_tree(dest), src.get("map"))
    except Exception as e:  # noqa
        log(f"   HATA, atlandı: {type(e).__name__}: {e}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/sources.yaml")
    ap.add_argument("--out", default="data/raw")
    ap.add_argument("--only", choices=["hf", "roboflow"])
    a = ap.parse_args()
    cfg = yaml.safe_load(open(a.config, encoding="utf-8"))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)

    if a.only in (None, "hf"):
        for s in cfg.get("huggingface", []):
            try:
                hf_source(s, out)
            except Exception as e:  # noqa
                log(f"   HATA {s['repo']}: {type(e).__name__}: {e}")

    if a.only in (None, "roboflow"):
        key = os.environ.get("ROBOFLOW_API_KEY")
        if not key:
            log("ROBOFLOW_API_KEY yok -> Roboflow kaynakları atlandı (su/elektrik/tabela sınıfları eksik kalır!)")
        else:
            from roboflow import Roboflow
            rf = Roboflow(api_key=key)
            for s in cfg.get("roboflow", []):
                roboflow_source(s, out, rf)


if __name__ == "__main__":
    sys.exit(main())
