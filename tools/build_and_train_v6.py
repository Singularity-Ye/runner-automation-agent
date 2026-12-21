"""Two-stage Bear Run v6 bootstrap: train 4-class Bear+Coin helper, auto-label v5 master, train 16-class v6."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[1]
TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from prepare_v6_prelabel_batch import V6_CLASSES  # noqa: E402
from quick_label_yolo import YoloBox, load_yolo_boxes, save_yolo_boxes  # noqa: E402

HELPER_CLASSES: list[str] = ["bear_run", "bear_air", "bear_roll", "coin"]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _burst_key(stem: str) -> str:
    parts = stem.split("_")
    return "_".join(parts[:4]) if len(parts) >= 4 else stem


def _is_hud_coin(cx: float, cy: float) -> bool:
    if cy < 0.21 or cx > 0.84:
        return True
    if cx < 0.26 and cy < 0.54:
        return True
    return False


def _box_iou(a: YoloBox, b: YoloBox) -> float:
    ax1, ay1, ax2, ay2 = a.cx - a.w / 2, a.cy - a.h / 2, a.cx + a.w / 2, a.cy + a.h / 2
    bx1, by1, bx2, by2 = b.cx - b.w / 2, b.cy - b.h / 2, b.cx + b.w / 2, b.cy + b.h / 2
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0.0:
        return 0.0
    union = max(1e-9, a.w * a.h + b.w * b.h - inter)
    return inter / union


def build_and_train_helper(
    v6_verified_dir: Path,
    helper_dir: Path,
    base_weights: Path,
    out_helper_weights: Path,
    *,
    epochs: int = 65,
    batch: int = 16,
    imgsz: int = 640,
) -> dict[str, object]:
    """Stage 1: Train 4-class (bear_run, bear_air, bear_roll, coin) helper on user-verified v6 frames."""
    from ultralytics import YOLO

    if helper_dir.exists():
        shutil.rmtree(helper_dir)
    for split in ("train", "valid"):
        (helper_dir / split / "images").mkdir(parents=True, exist_ok=True)
        (helper_dir / split / "labels").mkdir(parents=True, exist_ok=True)

    imgs = sorted((v6_verified_dir / "images").glob("*.jpg"))
    # Stratified split so rare bear_roll & bear_air appear in both train and valid
    buckets: dict[str, list[Path]] = defaultdict(list)
    for p in imgs:
        boxes = load_yolo_boxes(v6_verified_dir / "labels" / f"{p.stem}.txt")
        clss = {b.cls_id for b in boxes}
        tag = "roll" if 14 in clss else "air" if 13 in clss else "run" if 12 in clss else "empty"
        buckets[tag].append(p)

    split_counts = {"train": Counter(), "valid": Counter()}
    img_counts = {"train": 0, "valid": 0}
    for tag, items in sorted(buckets.items()):
        for idx, p in enumerate(items):
            # Hold out ~15% per bucket (at least 1 for roll/air/run when len >= 4)
            is_val = (len(items) >= 4 and idx % 6 == 1)
            split = "valid" if is_val else "train"
            raw_boxes = load_yolo_boxes(v6_verified_dir / "labels" / f"{p.stem}.txt")
            remapped = [
                YoloBox(b.cls_id - 12, b.cx, b.cy, b.w, b.h)
                for b in raw_boxes
                if 12 <= b.cls_id <= 15
            ]
            shutil.copy2(p, helper_dir / split / "images" / p.name)
            save_yolo_boxes(helper_dir / split / "labels" / f"{p.stem}.txt", remapped)
            img_counts[split] += 1
            for rb in remapped:
                split_counts[split][HELPER_CLASSES[rb.cls_id]] += 1

    yaml_lines = [
        f"path: {helper_dir.resolve().as_posix()}",
        "train: train/images",
        "val: valid/images",
        f"nc: {len(HELPER_CLASSES)}",
        "names:",
        *[f"  {i}: {n}" for i, n in enumerate(HELPER_CLASSES)],
        "",
    ]
    data_yaml = helper_dir / "data.yaml"
    data_yaml.write_text("\n".join(yaml_lines), encoding="utf-8")

    model = YOLO(str(base_weights))
    results = model.train(
        data=str(data_yaml),
        epochs=epochs,
        patience=25,
        batch=batch,
        imgsz=imgsz,
        device="0",
        workers=0,
        mosaic=0.5,
        translate=0.06,
        scale=0.30,
        project="datasets/bear-run/runs",
        name="bear-v6-helper",
        exist_ok=True,
    )
    best_pt = Path(results.save_dir) / "weights" / "best.pt"
    out_helper_weights.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best_pt, out_helper_weights)

    val_model = YOLO(str(out_helper_weights))
    metrics = val_model.val(data=str(data_yaml), split="val", imgsz=imgsz, batch=8, workers=0, verbose=False)
    per_class = {
        HELPER_CLASSES[i]: {"mAP50": round(float(ap50), 4), "mAP50_95": round(float(metrics.box.ap[i]), 4)}
        for i, ap50 in enumerate(metrics.box.ap50)
    }
    return {
        "train_images": img_counts["train"],
        "valid_images": img_counts["valid"],
        "train_counts": dict(split_counts["train"]),
        "valid_counts": dict(split_counts["valid"]),
        "mAP50": round(float(metrics.box.map50), 4),
        "per_class": per_class,
        "weights": str(out_helper_weights),
    }


def build_v6_master_and_train(
    v5_master_dir: Path,
    train_v5_dir: Path,
    v6_verified_dir: Path,
    helper_weights: Path,
    v6_master_dir: Path,
    train_v6_dir: Path,
    *,
    bear_conf: float = 0.30,
    coin_conf: float = 0.35,
) -> dict[str, object]:
    """Stage 2: Merge user-verified 16-class frames + helper pseudo-labeled v5_master into train_v6."""
    from ultralytics import YOLO

    for target in (v6_master_dir, train_v6_dir):
        if target.exists():
            shutil.rmtree(target)
    (v6_master_dir / "images").mkdir(parents=True, exist_ok=True)
    (v6_master_dir / "labels").mkdir(parents=True, exist_ok=True)
    (v6_master_dir / "classes.txt").write_text("\n".join(V6_CLASSES) + "\n", encoding="utf-8")
    for split in ("train", "valid"):
        (train_v6_dir / split / "images").mkdir(parents=True, exist_ok=True)
        (train_v6_dir / split / "labels").mkdir(parents=True, exist_ok=True)

    # Preserve exact v5 validation hash set so v6 validation metrics stay strictly comparable and leak-free
    v5_val_hashes: set[str] = set()
    v5_val_dir = train_v5_dir / "valid" / "images"
    if v5_val_dir.is_dir():
        for vp in v5_val_dir.glob("*.jpg"):
            v5_val_hashes.add(_sha256(vp))

    seen_hashes: set[str] = set()
    verified_entries: list[tuple[Path, Path, str]] = []
    new_bursts: dict[str, list[tuple[Path, Path, str]]] = defaultdict(list)

    # 1. All user-verified seed_v6_prelabeled frames win over raw v5_master copies
    for img_path in sorted((v6_verified_dir / "images").glob("*.jpg")):
        digest = _sha256(img_path)
        if digest in seen_hashes:
            continue
        seen_hashes.add(digest)
        lbl_path = v6_verified_dir / "labels" / f"{img_path.stem}.txt"
        if img_path.name.startswith("v6_m_"):
            split = "valid" if digest in v5_val_hashes else "train"
            verified_entries.append((img_path, lbl_path, split))
        else:
            new_bursts[_burst_key(img_path.stem)].append((img_path, lbl_path, digest))

    # Burst-safe split for brand-new v6 capture frames
    sorted_bursts = sorted(new_bursts.keys())
    val_new_bursts = {b for idx, b in enumerate(sorted_bursts) if idx % 5 == 0}
    for b, items in sorted(new_bursts.items()):
        split = "valid" if b in val_new_bursts else "train"
        for img_path, lbl_path, _ in items:
            verified_entries.append((img_path, lbl_path, split))

    # 2. Collect remaining unique seed_v5_master frames for helper auto-labeling (12..15)
    pseudo_targets: list[tuple[Path, Path, str]] = []
    for img_path in sorted((v5_master_dir / "images").glob("*.jpg")):
        digest = _sha256(img_path)
        if digest in seen_hashes:
            continue
        seen_hashes.add(digest)
        lbl_path = v5_master_dir / "labels" / f"{img_path.stem}.txt"
        split = "valid" if digest in v5_val_hashes else "train"
        pseudo_targets.append((img_path, lbl_path, split))

    counts = {"train": Counter(), "valid": Counter()}
    img_counts = {"train": 0, "valid": 0}

    def _emit(name: str, src_img: Path, boxes: list[YoloBox], split: str) -> None:
        shutil.copy2(src_img, v6_master_dir / "images" / name)
        save_yolo_boxes(v6_master_dir / "labels" / f"{Path(name).stem}.txt", boxes)
        shutil.copy2(src_img, train_v6_dir / split / "images" / name)
        save_yolo_boxes(train_v6_dir / split / "labels" / f"{Path(name).stem}.txt", boxes)
        img_counts[split] += 1
        for b in boxes:
            counts[split][V6_CLASSES[b.cls_id]] += 1

    # Emit user-verified frames verbatim
    for img_path, lbl_path, split in verified_entries:
        boxes = [b for b in load_yolo_boxes(lbl_path) if 0 <= b.cls_id < len(V6_CLASSES)]
        _emit(img_path.name, img_path, boxes, split)

    # Pseudo-label remaining v5_master frames with bear-coin-helper.pt
    helper = YOLO(str(helper_weights))
    pseudo_stats = Counter()
    low_conf_bear: list[dict[str, object]] = []

    for idx in range(0, len(pseudo_targets), 16):
        chunk = pseudo_targets[idx : idx + 16]
        pils = [Image.open(io.BytesIO(p.read_bytes())).convert("RGB") for p, _, _ in chunk]
        preds = helper.predict(pils, imgsz=640, conf=min(bear_conf, coin_conf), verbose=False)
        for (img_path, lbl_path, split), pred in zip(chunk, preds):
            base_boxes = [b for b in load_yolo_boxes(lbl_path) if 0 <= b.cls_id < 12]
            best_bear: tuple[float, YoloBox] | None = None
            coins: list[YoloBox] = []
            if pred.boxes is not None and len(pred.boxes) > 0:
                xywhn = pred.boxes.xywhn.cpu().numpy()
                confs = pred.boxes.conf.cpu().numpy()
                clss = pred.boxes.cls.cpu().numpy().astype(int)
                for (cx, cy, bw, bh), cf, cid in zip(xywhn, confs, clss):
                    cx_f, cy_f, bw_f, bh_f, cf_f = float(cx), float(cy), float(bw), float(bh), float(cf)
                    if cid in (0, 1, 2):
                        if cf_f >= bear_conf and 0.22 <= cx_f <= 0.78:
                            cand = YoloBox(12 + cid, cx_f, cy_f, bw_f, bh_f)
                            if best_bear is None or cf_f > best_bear[0]:
                                best_bear = (cf_f, cand)
                    elif cid == 3:
                        if cf_f >= coin_conf and not _is_hud_coin(cx_f, cy_f):
                            cbox = YoloBox(15, cx_f, cy_f, bw_f, bh_f)
                            if not any(_box_iou(cbox, ob) >= 0.50 for ob in base_boxes):
                                coins.append(cbox)
            final_boxes = list(base_boxes)
            if best_bear is not None:
                cf_f, bbox = best_bear
                final_boxes.append(bbox)
                pseudo_stats[V6_CLASSES[bbox.cls_id]] += 1
                if cf_f < 0.60:
                    low_conf_bear.append({"image": img_path.name, "cls": V6_CLASSES[bbox.cls_id], "conf": round(cf_f, 3)})
            else:
                pseudo_stats["missing_bear"] += 1
            pseudo_stats["coin"] += len(coins)
            final_boxes.extend(coins)
            _emit(img_path.name, img_path, final_boxes, split)

    yaml_lines = [
        f"path: {train_v6_dir.resolve().as_posix()}",
        "train: train/images",
        "val: valid/images",
        f"nc: {len(V6_CLASSES)}",
        "names:",
        *[f"  {i}: {n}" for i, n in enumerate(V6_CLASSES)],
        "",
    ]
    (train_v6_dir / "data.yaml").write_text("\n".join(yaml_lines), encoding="utf-8")

    audit = {
        "verified_images": len(verified_entries),
        "pseudo_labeled_v5_images": len(pseudo_targets),
        "total_images": img_counts["train"] + img_counts["valid"],
        "train_images": img_counts["train"],
        "valid_images": img_counts["valid"],
        "pseudo_stats": dict(pseudo_stats),
        "low_conf_bear_count": len(low_conf_bear),
        "low_conf_bear_samples": low_conf_bear[:20],
        "train_counts": dict(counts["train"]),
        "valid_counts": dict(counts["valid"]),
    }
    (v6_master_dir / "v6_dataset_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    return audit


def train_v6_model(
    data_yaml: Path,
    base_weights: Path,
    out_weights: Path,
    *,
    epochs: int = 95,
    patience: int = 30,
    batch: int = 16,
    imgsz: int = 640,
) -> dict[str, object]:
    """Stage 3: Train full 16-class bear-run-v6.pt and evaluate per-class validation metrics."""
    from ultralytics import YOLO

    def _run(cur_batch: int):
        model = YOLO(str(base_weights))
        return model.train(
            data=str(data_yaml),
            epochs=epochs,
            patience=patience,
            batch=cur_batch,
            imgsz=imgsz,
            device="0",
            workers=0,
            mosaic=0.6,
            translate=0.08,
            scale=0.35,
            project="datasets/bear-run/runs",
            name="bear-seed-v6",
            exist_ok=True,
        )

    try:
        results = _run(batch)
    except Exception as exc:
        if batch <= 8 or ("out of memory" not in str(exc).lower() and "alloc" not in str(exc).lower()):
            raise
        results = _run(8)

    best_pt = Path(results.save_dir) / "weights" / "best.pt"
    out_weights.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best_pt, out_weights)

    val_model = YOLO(str(out_weights))
    metrics = val_model.val(data=str(data_yaml), split="val", imgsz=imgsz, batch=8, workers=0, verbose=False)
    names = val_model.names
    per_class = {}
    for i, ap50 in enumerate(metrics.box.ap50):
        cname = names[i] if isinstance(names, dict) else names[int(i)]
        per_class[str(cname)] = {
            "mAP50": round(float(ap50), 4),
            "mAP50_95": round(float(metrics.box.ap[i]), 4),
        }
    return {
        "best_pt": str(best_pt),
        "exported_weights": str(out_weights),
        "mAP50": round(float(metrics.box.map50), 4),
        "mAP50_95": round(float(metrics.box.map), 4),
        "per_class": per_class,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Two-stage Bear Run v6 bootstrap & 16-class training.")
    parser.add_argument("--helper-epochs", type=int, default=65)
    parser.add_argument("--epochs", type=int, default=95)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--base-weights", type=Path, default=ROOT_DIR / "weights" / "yolo26n.pt")
    parser.add_argument("--helper-weights", type=Path, default=ROOT_DIR / "weights" / "bear-coin-helper.pt")
    parser.add_argument("--out-weights", type=Path, default=ROOT_DIR / "weights" / "bear-run-v6.pt")
    args = parser.parse_args(argv)

    bear_root = ROOT_DIR / "datasets" / "bear-run"
    print("=== [Stage 1/3] Training 4-class Bear+Coin Helper ===", flush=True)
    helper_res = build_and_train_helper(
        bear_root / "seed_v6_prelabeled",
        bear_root / "train_v6_helper",
        args.base_weights,
        args.helper_weights,
        epochs=args.helper_epochs,
        batch=args.batch,
    )
    print(json.dumps({"stage1_helper": helper_res}, ensure_ascii=False, indent=2), flush=True)

    print("=== [Stage 2/3] Auto-labeling v5_master & Building 16-class train_v6 ===", flush=True)
    ds_res = build_v6_master_and_train(
        bear_root / "seed_v5_master",
        bear_root / "train_v5",
        bear_root / "seed_v6_prelabeled",
        args.helper_weights,
        bear_root / "seed_v6_master",
        bear_root / "train_v6",
    )
    print(json.dumps({"stage2_dataset": ds_res}, ensure_ascii=False, indent=2), flush=True)

    print("=== [Stage 3/3] Training 16-class bear-run-v6.pt ===", flush=True)
    train_res = train_v6_model(
        bear_root / "train_v6" / "data.yaml",
        args.base_weights,
        args.out_weights,
        epochs=args.epochs,
        batch=args.batch,
    )
    final_summary = {"stage1_helper": helper_res, "stage2_dataset": ds_res, "stage3_v6": train_res}
    (bear_root / "seed_v6_master" / "v6_train_summary.json").write_text(
        json.dumps(final_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({"stage3_v6": train_res}, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
