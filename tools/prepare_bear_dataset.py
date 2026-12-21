"""Build a leak-free contiguous-block YOLO dataset from hand-labeled Bear Run seed batches."""
from __future__ import annotations

import argparse
import os
import re
import shutil
from pathlib import Path

VAL_RANGES = ((408, 642), (2360, 2530))


def _frame_num(path: Path) -> int:
    m = re.search(r"(\d+)", path.stem)
    return int(m.group(1)) if m else -1


def _link_or_copy(src: Path, dst: Path) -> None:
    if dst.exists():
        dst.unlink()
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def is_val_frame(frame_idx: int, val_ranges: tuple[tuple[int, int], ...] = VAL_RANGES) -> bool:
    return any(lo <= frame_idx <= hi for lo, hi in val_ranges)


def build_bear_dataset(
    source_dirs: list[Path],
    out_dir: Path,
    *,
    val_ranges: tuple[tuple[int, int], ...] = VAL_RANGES,
) -> dict[str, int]:
    classes_file = source_dirs[0] / "classes.txt"
    classes = [c.strip() for c in classes_file.read_text(encoding="utf-8").splitlines() if c.strip()]

    for split in ("train", "valid"):
        for sub in ("images", "labels"):
            d = out_dir / split / sub
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True, exist_ok=True)

    counts = {"train": 0, "valid": 0}
    for src_dir in source_dirs:
        for img in sorted((src_dir / "images").glob("*.jpg")):
            lbl = src_dir / "labels" / f"{img.stem}.txt"
            if not lbl.is_file():
                continue
            n = _frame_num(img)
            split = "valid" if is_val_frame(n, val_ranges) else "train"
            _link_or_copy(img, out_dir / split / "images" / img.name)
            _link_or_copy(lbl, out_dir / split / "labels" / lbl.name)
            counts[split] += 1

    names_yaml = "\n".join(f"  {idx}: {name}" for idx, name in enumerate(classes))
    (out_dir / "data.yaml").write_text(
        f"path: {out_dir.resolve().as_posix()}\ntrain: train/images\nval: valid/images\nnc: {len(classes)}\nnames:\n{names_yaml}\n",
        encoding="utf-8",
    )
    return counts


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Prepare Bear Run YOLO train/valid dataset.")
    parser.add_argument("--sources", nargs="+", type=Path, default=[root / "datasets" / "bear-run" / "seed_v1"])
    parser.add_argument("--out-dir", type=Path, default=root / "datasets" / "bear-run" / "train_v1")
    args = parser.parse_args()
    counts = build_bear_dataset(args.sources, args.out_dir)
    print(f"[OK] Prepared Bear Run dataset at {args.out_dir}: {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
