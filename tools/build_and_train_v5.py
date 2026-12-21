"""Merge Bear Run v4 master + v5 annotated batch, build 12-class train_v5, and train bear-run-v5.pt."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from prepare_bear_dataset import is_val_frame  # noqa: E402
from prepare_v4_relabel_batch import _frame_num, V4_TRAIN_VAL_NAMES, V4_TRAIN_VAL_RANGES  # noqa: E402
from prepare_v5_prelabel_batch import V5_CLASSES  # noqa: E402

SKIP_EMPTY_PREFIXES: tuple[str, ...] = (
    "v5_burst_20261204_133553_",
    "v5_crash_20261204_133557_",
    "v5_burst_20261204_132143_",
)

# Hold out one distinct full burst per rare/new class for unbiased validation metrics (zero burst leakage).
V5_FORCE_VAL_BURSTS: frozenset[str] = frozenset({
    "v5_burst_20261204_133410",  # chest (5) + rolling_log (5)
    "v5_burst_20261204_133127",  # glider (5)
    "v5_burst_20261204_133536",  # tiger_egg (3)
})
V5_FORCE_TRAIN_BURSTS: frozenset[str] = frozenset({
    "v5_burst_20261204_132222",  # chest
    "v5_burst_20261204_133247",  # chest
    "v5_burst_20261204_132238",  # glider
    "v5_burst_20261204_133524",  # glider
    "v5_burst_20261204_133422",  # tiger_egg
    "v5_burst_20261204_133423",  # tiger_egg
    "v5_burst_20261204_132149",  # gopher_pit (val already covered by seed_v4_master)
})


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _burst_key(stem: str) -> str:
    parts = stem.split("_")
    return "_".join(parts[:4]) if len(parts) >= 4 else stem


def exclude_unlabeled_boss_and_partial_frames(v5_dir: Path) -> list[str]:
    """Move empty-label Boss/occluded frames out of `v5_dir/images` into `v5_dir/excluded` cleanly."""
    moved: list[str] = []
    exc_dir = v5_dir / "excluded"
    img_dir = v5_dir / "images"
    lbl_dir = v5_dir / "labels"
    for img_path in sorted(img_dir.glob("*.jpg")):
        if not img_path.name.startswith(SKIP_EMPTY_PREFIXES):
            continue
        lbl_path = lbl_dir / f"{img_path.stem}.txt"
        has_boxes = bool(
            lbl_path.is_file()
            and any(line.strip() for line in lbl_path.read_text(encoding="utf-8").splitlines())
        )
        if has_boxes:
            continue
        exc_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(img_path), str(exc_dir / img_path.name))
        if lbl_path.is_file():
            lbl_path.unlink()
        moved.append(img_path.name)
    return moved


def build_v5_master_and_train(
    v4_master_dir: Path,
    v5_batch_dir: Path,
    v5_master_dir: Path,
    train_v5_dir: Path,
    *,
    classes: list[str] = V5_CLASSES,
) -> dict[str, object]:
    """Build deduplicated 12-class `seed_v5_master` and burst-safe `train_v5` train/valid splits."""
    moved_boss = exclude_unlabeled_boss_and_partial_frames(v5_batch_dir)

    for target in (v5_master_dir, train_v5_dir):
        if target.exists():
            shutil.rmtree(target)

    (v5_master_dir / "images").mkdir(parents=True, exist_ok=True)
    (v5_master_dir / "labels").mkdir(parents=True, exist_ok=True)
    (v5_master_dir / "classes.txt").write_text("\n".join(classes) + "\n", encoding="utf-8")

    for split in ("train", "valid"):
        (train_v5_dir / split / "images").mkdir(parents=True, exist_ok=True)
        (train_v5_dir / split / "labels").mkdir(parents=True, exist_ok=True)

    seen_hashes: set[str] = set()
    v5_bursts: dict[str, list[Path]] = defaultdict(list)
    v4_kept = 0
    v5_kept = 0
    dedup_skipped = 0

    split_assignments: dict[str, str] = {}

    def _copy_sample(img_path: Path, lbl_path: Path, split: str) -> None:
        raw_lines = lbl_path.read_text(encoding="utf-8").splitlines() if lbl_path.is_file() else []
        kept_lines = [
            line.strip()
            for line in raw_lines
            if len(line.strip().split()) >= 5 and 0 <= int(float(line.strip().split()[0])) < len(classes)
        ]
        lbl_text = ("\n".join(kept_lines) + "\n") if kept_lines else ""
        shutil.copy2(img_path, v5_master_dir / "images" / img_path.name)
        (v5_master_dir / "labels" / f"{img_path.stem}.txt").write_text(lbl_text, encoding="utf-8")
        shutil.copy2(img_path, train_v5_dir / split / "images" / img_path.name)
        (train_v5_dir / split / "labels" / f"{img_path.stem}.txt").write_text(lbl_text, encoding="utf-8")
        split_assignments[img_path.name] = split

    # 1. Copy seed_v4_master preserving its exact v4 train/valid split
    for img_path in sorted((v4_master_dir / "images").glob("*.jpg")):
        digest = _sha256(img_path)
        if digest in seen_hashes:
            dedup_skipped += 1
            continue
        seen_hashes.add(digest)
        is_val = (img_path.name in V4_TRAIN_VAL_NAMES) or is_val_frame(_frame_num(img_path), V4_TRAIN_VAL_RANGES)
        split = "valid" if is_val else "train"
        _copy_sample(img_path, v4_master_dir / "labels" / f"{img_path.stem}.txt", split)
        v4_kept += 1

    # 2. Group seed_v5_prelabeled by capture burst to prevent temporal frame leakage across splits
    for img_path in sorted((v5_batch_dir / "images").glob("*.jpg")):
        digest = _sha256(img_path)
        if digest in seen_hashes:
            dedup_skipped += 1
            continue
        seen_hashes.add(digest)
        v5_bursts[_burst_key(img_path.stem)].append(img_path)

    other_bursts = [
        b for b in sorted(v5_bursts) if b not in V5_FORCE_VAL_BURSTS and b not in V5_FORCE_TRAIN_BURSTS
    ]
    val_burst_set = set(V5_FORCE_VAL_BURSTS) | {b for idx, b in enumerate(other_bursts) if idx % 5 == 0}

    for burst, imgs in sorted(v5_bursts.items()):
        split = "valid" if burst in val_burst_set else "train"
        for img_path in imgs:
            _copy_sample(img_path, v5_batch_dir / "labels" / f"{img_path.stem}.txt", split)
            v5_kept += 1

    yaml_lines = [
        f"path: {train_v5_dir.resolve().as_posix()}",
        "train: train/images",
        "val: valid/images",
        f"nc: {len(classes)}",
        "names:",
        *[f"  {idx}: {name}" for idx, name in enumerate(classes)],
        "",
    ]
    (train_v5_dir / "data.yaml").write_text("\n".join(yaml_lines), encoding="utf-8")

    counts = {"train": Counter(), "valid": Counter()}
    img_counts = {"train": 0, "valid": 0}
    for split in ("train", "valid"):
        for img_path in sorted((train_v5_dir / split / "images").glob("*.jpg")):
            img_counts[split] += 1
            lbl_path = train_v5_dir / split / "labels" / f"{img_path.stem}.txt"
            for line in lbl_path.read_text(encoding="utf-8").splitlines():
                parts = line.strip().split()
                if len(parts) >= 5:
                    counts[split][classes[int(float(parts[0]))]] += 1

    return {
        "moved_boss_or_partial": moved_boss,
        "v4_kept": v4_kept,
        "v5_kept": v5_kept,
        "dedup_skipped": dedup_skipped,
        "total_images": v4_kept + v5_kept,
        "train_images": img_counts["train"],
        "valid_images": img_counts["valid"],
        "train_counts": dict(counts["train"].most_common()),
        "valid_counts": dict(counts["valid"].most_common()),
    }


def train_v5_model(
    data_yaml: Path,
    base_weights: Path,
    out_weights: Path,
    *,
    epochs: int = 90,
    patience: int = 30,
    batch: int = 16,
    imgsz: int = 640,
) -> dict[str, object]:
    """Train YOLO model for bear-run v5 and export best checkpoint + per-class validation metrics."""
    from ultralytics import YOLO

    run_name = "bear-seed-v5"
    project_rel = "datasets/bear-run/runs"

    def _run_train(cur_batch: int):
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
            project=project_rel,
            name=run_name,
            exist_ok=True,
        )

    try:
        results = _run_train(batch)
    except Exception as exc:
        if batch <= 8 or ("out of memory" not in str(exc).lower() and "alloc" not in str(exc).lower()):
            raise
        results = _run_train(8)

    save_dir = Path(results.save_dir)
    best_pt = save_dir / "weights" / "best.pt"
    if not best_pt.is_file():
        raise FileNotFoundError(f"Training completed without best.pt at {best_pt}")
    out_weights.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best_pt, out_weights)

    val_model = YOLO(str(out_weights))
    metrics = val_model.val(data=str(data_yaml), split="val", imgsz=imgsz, batch=8, workers=0, verbose=False)
    per_class = {}
    names = val_model.names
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
    parser = argparse.ArgumentParser(description="Merge v4+v5 datasets and train Bear Run v5 detector.")
    parser.add_argument("--build-only", action="store_true", help="Only build seed_v5_master and train_v5 without training.")
    parser.add_argument("--epochs", type=int, default=90)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--base-weights", type=Path, default=ROOT_DIR / "weights" / "yolo26n.pt")
    parser.add_argument("--out-weights", type=Path, default=ROOT_DIR / "weights" / "bear-run-v5.pt")
    args = parser.parse_args(argv)

    bear_root = ROOT_DIR / "datasets" / "bear-run"
    dataset_summary = build_v5_master_and_train(
        bear_root / "seed_v4_master",
        bear_root / "seed_v5_prelabeled",
        bear_root / "seed_v5_master",
        bear_root / "train_v5",
    )
    output: dict[str, object] = {"dataset": dataset_summary}
    if not args.build_only:
        output["training"] = train_v5_model(
            bear_root / "train_v5" / "data.yaml",
            args.base_weights,
            args.out_weights,
            epochs=args.epochs,
            batch=args.batch,
        )
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
