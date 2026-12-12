"""configs/ ile scripts/ arasındaki tutarlılık: sınıf listesi, çukur eşikleri, kaynak eşlemeleri."""
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import birlestir_yolo  # noqa: E402
import cukur_karar  # noqa: E402

CFG = yaml.safe_load((ROOT / "configs" / "sources.yaml").read_text(encoding="utf-8"))
CLASSES_TXT = (ROOT / "configs" / "classes.txt").read_text(encoding="utf-8").split()
GECERLI_HEDEF = {None, "pothole", *range(len(CLASSES_TXT))}


def test_sinif_listeleri_ayni():
    assert cukur_karar.CLASSES == CLASSES_TXT
    assert birlestir_yolo.CLASSES == CLASSES_TXT


def test_cukur_esikleri_ayni():
    kural = CFG["pothole_rule"]
    assert kural["r_orta"] == cukur_karar.R_ORTA
    assert kural["r_derin"] == cukur_karar.R_DERIN
    assert kural["r_orta"] < kural["r_derin"]


def test_keyword_map_hedefleri_gecerli():
    for r in CFG["keyword_map"]:
        assert r["kw"], r
        assert r["to"] in GECERLI_HEDEF, r


def test_kaynak_eslemeleri_gecerli():
    kaynaklar = CFG["huggingface"] + CFG["roboflow"]
    assert kaynaklar
    for k in kaynaklar:
        assert k.get("default") in GECERLI_HEDEF, k
        for hedef in (k.get("map") or {}).values():
            assert hedef in GECERLI_HEDEF, k
    for k in CFG["roboflow"]:
        assert k["ws"] and k["project"], k


def test_roboflow_kaynaklari_tekrarsiz():
    ids = [(k["ws"], k["project"]) for k in CFG["roboflow"]]
    assert len(ids) == len(set(ids))


def test_dengeleme_ayarlari():
    b = CFG["balance"]
    assert 0 < b["min_per_class"] <= b["max_per_class"]
    assert 0 < b["val_ratio"] < 1 and 0 <= b["background_ratio"] < 1


def test_notebook_gecerli_json():
    nb = json.loads((ROOT / "notebooks" / "egitim_colab.ipynb").read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4 and nb["cells"]
