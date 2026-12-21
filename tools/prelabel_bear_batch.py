"""Curate unseen clean Bear Run frames and pre-populate YOLO labels using a trained checkpoint."""
from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

from ultralytics import YOLO


def _frame_num(path: Path) -> int:
    m = re.search(r"(\d+)", path.stem)
    return int(m.group(1)) if m else -1


def _is_clean_track_frame(n: int) -> bool:
    return (350 <= n <= 735) or (1010 <= n <= 1950) or (2170 <= n <= 2975)


def collect_unseen_frames(
    raw_session_dir: Path,
    existing_dirs: list[Path],
    out_dir: Path,
    *,
    min_gap: int = 8,
    max_frames: int = 180,
) -> list[Path]:
    used_nums: set[int] = set()
    for d in existing_dirs:
        img_d = d / "images" if (d / "images").is_dir() else d
        for p in img_d.glob("*.jpg"):
            used_nums.add(_frame_num(p))

    candidates: dict[int, Path] = {}
    bursts_root = raw_session_dir / "bursts"
    if bursts_root.is_dir():
        for bdir in sorted(bursts_root.iterdir()):
            if not bdir.is_dir() or "1959" in bdir.name:
                continue
            for p in sorted(bdir.glob("*.jpg")):
                n = _frame_num(p)
                if _is_clean_track_frame(n) and n not in used_nums and n not in candidates:
                    candidates[n] = p

    sampled_root = raw_session_dir / "sampled"
    if sampled_root.is_dir():
        for p in sorted(sampled_root.glob("*.jpg")):
            n = _frame_num(p)
            if _is_clean_track_frame(n) and n not in used_nums and n not in candidates:
                candidates[n] = p

    selected: list[Path] = []
    chosen_nums = sorted(used_nums)
    img_out = out_dir / "images"
    img_out.mkdir(parents=True, exist_ok=True)
    for n in sorted(candidates):
        if any(abs(n - prev) < min_gap for prev in chosen_nums):
            continue
        dst = img_out / f"bear_{n:05d}.jpg"
        shutil.copy2(candidates[n], dst)
        selected.append(dst)
        chosen_nums.append(n)
        if len(selected) >= max_frames:
            break
    return selected


def prelabel_batch(
    weights_path: Path,
    images: list[Path],
    out_dir: Path,
    classes: list[str],
    *,
    conf: float = 0.25,
) -> dict[str, int]:
    (out_dir / "classes.txt").write_text("\n".join(classes) + "\n", encoding="utf-8")
    lbl_out = out_dir / "labels"
    lbl_out.mkdir(parents=True, exist_ok=True)
    if not images:
        return {"images": 0, "boxes": 0}

    model = YOLO(str(weights_path))
    total_boxes = 0
    for idx in range(0, len(images), 32):
        chunk = images[idx : idx + 32]
        preds = model.predict([str(p) for p in chunk], imgsz=640, conf=conf, verbose=False)
        for img_path, res in zip(chunk, preds):
            lines: list[str] = []
            if res.boxes is not None and len(res.boxes) > 0:
                xywhn = res.boxes.xywhn.cpu().tolist()
                clss = res.boxes.cls.cpu().tolist()
                for cid, (cx, cy, w, h) in zip(clss, xywhn):
                    lines.append(f"{int(cid)} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
            (lbl_out / f"{img_path.stem}.txt").write_text(
                "\n".join(lines) + ("\n" if lines else ""),
                encoding="utf-8",
            )
            total_boxes += len(lines)
    return {"images": len(images), "boxes": total_boxes}


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Prelabel unseen Bear Run frames with YOLO checkpoint.")
    parser.add_argument("--raw-dir", type=Path, default=root / "datasets" / "bear-run" / "raw_capture" / "20261129_203432")
    parser.add_argument("--seed-dirs", nargs="+", type=Path, default=[root / "datasets" / "bear-run" / "seed_v1"])
    parser.add_argument("--weights", type=Path, default=root / "weights" / "bear-run-v1.pt")
    parser.add_argument("--out-dir", type=Path, default=root / "datasets" / "bear-run" / "seed_v2_prelabeled")
    parser.add_argument("--min-gap", type=int, default=8)
    parser.add_argument("--max-frames", type=int, default=180)
    parser.add_argument("--conf", type=float, default=0.25)
    args = parser.parse_args()

    classes = [c.strip() for c in (args.seed_dirs[0] / "classes.txt").read_text(encoding="utf-8").splitlines() if c.strip()]
    images = collect_unseen_frames(
        args.raw_dir, args.seed_dirs, args.out_dir, min_gap=args.min_gap, max_frames=args.max_frames
    )
    stats = prelabel_batch(args.weights, images, args.out_dir, classes, conf=args.conf)
    print(f"[OK] Pre-labeled batch saved to {args.out_dir}: {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
