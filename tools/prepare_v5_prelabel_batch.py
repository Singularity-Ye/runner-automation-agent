"""Filter clean Bear Run gameplay captures and pre-label a v5 annotation batch (including 10: chest)."""
from __future__ import annotations

import argparse
import io
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from prepare_v4_relabel_batch import V4_CLASSES  # noqa: E402
from runner_agent.bear.screen_state import classify_bear_screen  # noqa: E402

V5_CLASSES: list[str] = [*V4_CLASSES, "chest", "glider"]


def _read_bgr(path: Path) -> np.ndarray | None:
    raw = np.fromfile(str(path), dtype=np.uint8)
    if raw.size == 0:
        return None
    return cv2.imdecode(raw, cv2.IMREAD_COLOR)


def _list_capture_frames(capture_dir: Path) -> list[Path]:
    raw_dir = capture_dir / "raw"
    target = raw_dir if raw_dir.is_dir() else capture_dir
    return sorted(target.glob("*.jpg"))


def collect_play_frames_from_captures(
    bursts_root: Path | None,
    crashes_root: Path | None,
    out_dir: Path,
    *,
    prefix: str = "20261204_",
    burst_stride: int = 3,
    crash_stride: int = 6,
    overwrite: bool = True,
) -> tuple[list[Path], dict[str, object]]:
    """Keep only `classify_bear_screen == 'play'` frames and subsample consecutive frames."""
    img_out = out_dir / "images"
    lbl_out = out_dir / "labels"
    if overwrite:
        shutil.rmtree(img_out, ignore_errors=True)
        shutil.rmtree(lbl_out, ignore_errors=True)
    img_out.mkdir(parents=True, exist_ok=True)
    lbl_out.mkdir(parents=True, exist_ok=True)

    sources: list[tuple[str, Path, int]] = []
    if bursts_root is not None and bursts_root.is_dir():
        for d in sorted(bursts_root.glob(f"{prefix}*")):
            if d.is_dir():
                sources.append(("burst", d, max(1, burst_stride)))
    if crashes_root is not None and crashes_root.is_dir():
        for d in sorted(crashes_root.glob(f"{prefix}*")):
            if d.is_dir():
                sources.append(("crash", d, max(1, crash_stride)))

    selected: list[Path] = []
    stats = {
        "scanned_dirs": len(sources),
        "kept_dirs": 0,
        "skipped_non_play_dirs": 0,
        "total_scanned_frames": 0,
        "play_frames": 0,
        "ocean_frames": 0,
        "non_play_frames": 0,
        "selected_frames": 0,
        "per_dir_kept": {},
    }

    for kind, cdir, stride in sources:
        frames = _list_capture_frames(cdir)
        play_paths: list[Path] = []
        for fpath in frames:
            stats["total_scanned_frames"] = int(stats["total_scanned_frames"]) + 1
            bgr = _read_bgr(fpath)
            state = classify_bear_screen(bgr) if bgr is not None else "unknown"
            if state == "play":
                play_paths.append(fpath)
                stats["play_frames"] = int(stats["play_frames"]) + 1
            else:
                if state == "ocean":
                    stats["ocean_frames"] = int(stats["ocean_frames"]) + 1
                stats["non_play_frames"] = int(stats["non_play_frames"]) + 1

        if not play_paths:
            stats["skipped_non_play_dirs"] = int(stats["skipped_non_play_dirs"]) + 1
            continue

        stats["kept_dirs"] = int(stats["kept_dirs"]) + 1
        picked = play_paths[::stride]
        per_dir = dict(stats["per_dir_kept"])
        per_dir[f"{kind}/{cdir.name}"] = len(picked)
        stats["per_dir_kept"] = per_dir

        for src in picked:
            dst_name = f"v5_{kind}_{cdir.name}_{src.stem}.jpg"
            dst = img_out / dst_name
            shutil.copy2(src, dst)
            selected.append(dst)

    stats["selected_frames"] = len(selected)
    return selected, stats


def prelabel_v5_batch(
    weights_path: Path,
    images: list[Path],
    out_dir: Path,
    classes: list[str] = V5_CLASSES,
    *,
    conf: float = 0.25,
    batch_size: int = 8,
) -> dict[str, object]:
    """Pre-populate YOLO labels for existing classes and write 11-class v5 `classes.txt`."""
    from ultralytics import YOLO

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "classes.txt").write_text("\n".join(classes) + "\n", encoding="utf-8")
    lbl_out = out_dir / "labels"
    lbl_out.mkdir(parents=True, exist_ok=True)

    class_counts: Counter[str] = Counter()
    if not images:
        return {"images": 0, "boxes": 0, "class_counts": {}}

    model = YOLO(str(weights_path))
    total_boxes = 0
    step = max(1, batch_size)
    use_cpu = False

    for idx in range(0, len(images), step):
        chunk = images[idx : idx + step]
        pil_batch = [Image.open(io.BytesIO(p.read_bytes())).convert("RGB") for p in chunk]
        try:
            preds = model.predict(
                pil_batch,
                imgsz=640,
                conf=conf,
                verbose=False,
                device="cpu" if use_cpu else None,
            )
        except Exception as exc:
            if use_cpu or ("out of memory" not in str(exc).lower() and "alloc" not in str(exc).lower()):
                raise
            use_cpu = True
            preds = model.predict(pil_batch, imgsz=640, conf=conf, verbose=False, device="cpu")

        for img_path, res in zip(chunk, preds):
            lines: list[str] = []
            if res.boxes is not None and len(res.boxes) > 0:
                xywhn = res.boxes.xywhn.cpu().tolist()
                clss = res.boxes.cls.cpu().tolist()
                for cid_raw, (cx, cy, w, h) in zip(clss, xywhn):
                    cid = int(cid_raw)
                    lines.append(f"{cid} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
                    cname = classes[cid] if 0 <= cid < len(classes) else str(cid)
                    class_counts[cname] += 1
            (lbl_out / f"{img_path.stem}.txt").write_text(
                "\n".join(lines) + ("\n" if lines else ""),
                encoding="utf-8",
            )
            total_boxes += len(lines)

    return {
        "images": len(images),
        "boxes": total_boxes,
        "class_counts": dict(class_counts.most_common()),
        "device_fallback_cpu": use_cpu,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build deduplicated & pre-labeled Bear Run v5 batch.")
    parser.add_argument("--bursts-root", type=Path, default=ROOT_DIR / "datasets" / "bear-run" / "live_bursts")
    parser.add_argument("--crashes-root", type=Path, default=ROOT_DIR / "datasets" / "bear-run" / "crashes")
    parser.add_argument("--out-dir", type=Path, default=ROOT_DIR / "datasets" / "bear-run" / "seed_v5_prelabeled")
    parser.add_argument("--weights", type=Path, default=ROOT_DIR / "weights" / "bear-run-v4.pt")
    parser.add_argument("--prefix", default="20261204_")
    parser.add_argument("--burst-stride", type=int, default=4)
    parser.add_argument("--crash-stride", type=int, default=6)
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--batch-size", type=int, default=8)
    args = parser.parse_args()

    selected, collect_stats = collect_play_frames_from_captures(
        args.bursts_root,
        args.crashes_root,
        args.out_dir,
        prefix=args.prefix,
        burst_stride=args.burst_stride,
        crash_stride=args.crash_stride,
        overwrite=True,
    )
    prelabel_stats = prelabel_v5_batch(
        args.weights,
        selected,
        args.out_dir,
        V5_CLASSES,
        conf=args.conf,
        batch_size=args.batch_size,
    )
    summary = {
        "out_dir": str(args.out_dir),
        "classes": V5_CLASSES,
        "collect": collect_stats,
        "prelabel": prelabel_stats,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
