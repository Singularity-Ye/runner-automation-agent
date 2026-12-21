"""Build a leak-free mixed YOLO dataset combining base subway-surfers and oversampled MuMu bursts."""
from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path

CLASSES = [
    "boots-powerup",
    "boxtrain",
    "jump-barrier",
    "jump-electric",
    "jump-hedge",
    "jump-roll-barrier",
    "jump-trash",
    "ledge",
    "pogstick-powerup",
    "ramp",
    "roll-barrier",
    "train",
    "undercover-barrier",
    "wall",
]

DEFAULT_VAL_BURSTS = ("burst_20261129_172643", "burst_20261129_172810")


def _link_or_copy(src: Path, dst: Path) -> None:
    if dst.exists():
        dst.unlink()
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def _write_yaml(path: Path, root: Path, train_rel: str, val_rel: str) -> None:
    names_yaml = "\n".join(f"  {idx}: {name}" for idx, name in enumerate(CLASSES))
    path.write_text(
        f"path: {root.as_posix()}\ntrain: {train_rel}\nval: {val_rel}\nnc: {len(CLASSES)}\nnames:\n{names_yaml}\n",
        encoding="utf-8",
    )


def build_mixed_dataset(
    base_dir: Path,
    hard_dir: Path,
    out_dir: Path,
    *,
    val_bursts: tuple[str, ...] = DEFAULT_VAL_BURSTS,
    oversample: int = 4,
) -> dict[str, int]:
    for split in ("train", "valid", "mumu_valid"):
        for sub in ("images", "labels"):
            d = out_dir / split / sub
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True, exist_ok=True)

    counts = {"base_train": 0, "base_valid": 0, "mumu_train_copies": 0, "mumu_valid": 0}
    for src_split, dst_split, key in (("train", "train", "base_train"), ("valid", "valid", "base_valid")):
        for img in sorted((base_dir / src_split / "images").glob("*")):
            if not img.is_file():
                continue
            lbl = base_dir / src_split / "labels" / f"{img.stem}.txt"
            _link_or_copy(img, out_dir / dst_split / "images" / img.name)
            if lbl.is_file():
                _link_or_copy(lbl, out_dir / dst_split / "labels" / lbl.name)
            else:
                (out_dir / dst_split / "labels" / f"{img.stem}.txt").write_text("", encoding="utf-8")
            counts[key] += 1

    hard_imgs = sorted((hard_dir / "images").glob("*.jpg"))
    for img in hard_imgs:
        lbl = hard_dir / "labels" / f"{img.stem}.txt"
        is_val = any(img.name.startswith(prefix) for prefix in val_bursts)
        if is_val:
            for dst_split in ("valid", "mumu_valid"):
                _link_or_copy(img, out_dir / dst_split / "images" / img.name)
                if lbl.is_file():
                    _link_or_copy(lbl, out_dir / dst_split / "labels" / lbl.name)
                else:
                    (out_dir / dst_split / "labels" / f"{img.stem}.txt").write_text("", encoding="utf-8")
            counts["mumu_valid"] += 1
        else:
            for copy_idx in range(max(1, oversample)):
                tag = f"os{copy_idx}_{img.name}" if copy_idx > 0 else img.name
                stem = Path(tag).stem
                _link_or_copy(img, out_dir / "train" / "images" / tag)
                if lbl.is_file():
                    _link_or_copy(lbl, out_dir / "train" / "labels" / f"{stem}.txt")
                else:
                    (out_dir / "train" / "labels" / f"{stem}.txt").write_text("", encoding="utf-8")
                counts["mumu_train_copies"] += 1

    _write_yaml(out_dir / "data.yaml", out_dir, "train/images", "valid/images")
    _write_yaml(out_dir / "mumu_val.yaml", out_dir, "train/images", "mumu_valid/images")
    return counts


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Prepare oversampled mixed YOLO dataset for MuMu wall fine-tuning.")
    parser.add_argument("--base-dir", type=Path, default=root / "datasets" / "subway-surfers")
    parser.add_argument("--hard-dir", type=Path, default=root / "datasets" / "mumu-wall-hard-examples")
    parser.add_argument("--out-dir", type=Path, default=root / "datasets" / "subway-surfers-mumu-mixed")
    parser.add_argument("--oversample", type=int, default=4)
    args = parser.parse_args()

    counts = build_mixed_dataset(args.base_dir, args.hard_dir, args.out_dir, oversample=args.oversample)
    print(f"Prepared mixed dataset at {args.out_dir}: {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
