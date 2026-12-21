"""Prepare a compact, high-diversity Bear Run v6 pre-labeled batch adding Bear pose classes + coins."""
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

from prepare_v5_prelabel_batch import V5_CLASSES, _read_bgr  # noqa: E402
from quick_label_yolo import YoloBox, load_yolo_boxes, save_yolo_boxes  # noqa: E402
from runner_agent.bear.screen_state import classify_bear_screen  # noqa: E402

V6_CLASSES: list[str] = [*V5_CLASSES, "bear_run", "bear_air", "bear_roll", "coin"]
CLS_BEAR_RUN = 12
CLS_BEAR_AIR = 13
CLS_BEAR_ROLL = 14
CLS_COIN = 15


def detect_bear_prelabel(bgr: np.ndarray, existing_boxes: list[YoloBox]) -> YoloBox | None:
    """Heuristic reddish-brown Bear fur detector to pre-box Bear as bear_run / bear_air / bear_roll."""
    if bgr is None or bgr.size == 0:
        return None
    h, w = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)

    # Bear fur: warm reddish-brown (distinct from bright orange-yellow mushroom cap H=12..25 and wood H=12..26)
    fur = (((hsv[:, :, 0] <= 10) | (hsv[:, :, 0] >= 168)) & (hsv[:, :, 1] >= 92) & (hsv[:, :, 2] >= 55)).astype(np.uint8) * 255

    # Restrict to center gameplay corridor where Bear can appear
    roi_mask = np.zeros((h, w), dtype=np.uint8)
    roi_mask[int(h * 0.30) : int(h * 0.86), int(w * 0.24) : int(w * 0.76)] = 255
    fur = cv2.bitwise_and(fur, roi_mask)

    # Mask out far/mid obstacles whose red signs (block) or mushrooms could otherwise attach to Bear's top
    for box in existing_boxes:
        if box.cls_id in (0, 6, 10) and (box.cy + box.h / 2.0) < 0.56:
            x1, y1, x2, y2 = [int(round(v)) for v in box.to_xyxy(w, h)]
            fur[max(0, y1) : min(h, y2), max(0, x1) : min(w, x2)] = 0

    k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    fur = cv2.morphologyEx(fur, cv2.MORPH_OPEN, k_open)
    fur = cv2.morphologyEx(fur, cv2.MORPH_CLOSE, k_close)

    num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(fur, connectivity=8)
    min_area = h * w * 0.006
    best_id = -1
    best_score = -1.0
    for cid in range(1, num_labels):
        area = float(stats[cid, cv2.CC_STAT_AREA])
        if area < min_area:
            continue
        cx = float(centroids[cid][0]) / w
        cy = float(centroids[cid][1]) / h
        if not (0.34 <= cx <= 0.66 and 0.36 <= cy <= 0.82):
            continue
        # Prefer large central components near x=0.50
        score = area * (1.0 - min(0.6, abs(cx - 0.50) * 2.5))
        if score > best_score:
            best_score = score
            best_id = cid

    if best_id < 0:
        return None

    bx1 = int(stats[best_id, cv2.CC_STAT_LEFT])
    by1 = int(stats[best_id, cv2.CC_STAT_TOP])
    bx2 = bx1 + int(stats[best_id, cv2.CC_STAT_WIDTH])
    by2 = by1 + int(stats[best_id, cv2.CC_STAT_HEIGHT])

    # Merge nearby Bear limbs (e.g., raised hands or feet separated by shadow/branch)
    pad_x = int(w * 0.05)
    pad_y = int(h * 0.04)
    for cid in range(1, num_labels):
        if cid == best_id:
            continue
        area = float(stats[cid, cv2.CC_STAT_AREA])
        if area < h * w * 0.0012:
            continue
        x1 = int(stats[cid, cv2.CC_STAT_LEFT])
        y1 = int(stats[cid, cv2.CC_STAT_TOP])
        x2 = x1 + int(stats[cid, cv2.CC_STAT_WIDTH])
        y2 = y1 + int(stats[cid, cv2.CC_STAT_HEIGHT])
        if x1 <= bx2 + pad_x and x2 >= bx1 - pad_x and y1 <= by2 + pad_y and y2 >= by1 - pad_y:
            bx1, by1 = min(bx1, x1), min(by1, y1)
            bx2, by2 = max(bx2, x2), max(by2, y2)

    nx1, ny1, nx2, ny2 = bx1 / w, by1 / h, bx2 / w, by2 / h
    nw, nh = nx2 - nx1, ny2 - ny1
    if nw < 0.08 or nh < 0.07 or nw > 0.48 or nh > 0.42:
        return None

    # Pose classification heuristic:
    # - Airborne (normal jump / mushroom high-flight): head rises above y=0.47 or feet lift above y=0.65
    # - Roll: compact low silhouette near bottom
    aspect_h_over_w = (nh * h) / max(1.0, nw * w)
    if ny1 <= 0.47 or (ny2 <= 0.655 and nh >= 0.14):
        pose_cls = CLS_BEAR_AIR
    elif aspect_h_over_w <= 0.96 and ny1 >= 0.55 and nh <= 0.165:
        pose_cls = CLS_BEAR_ROLL
    else:
        pose_cls = CLS_BEAR_RUN

    return YoloBox.from_xyxy(pose_cls, bx1, by1, bx2, by2, float(w), float(h))


def detect_coin_prelabels(
    bgr: np.ndarray,
    existing_boxes: list[YoloBox],
    bear_box: YoloBox | None,
) -> list[YoloBox]:
    """Heuristic bright-gold coin detector on the playable track (excluding HUD & obstacle boxes)."""
    if bgr is None or bgr.size == 0:
        return []
    h, w = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)

    # Vivid golden-yellow track coins (brighter & more saturated than boardwalk wood)
    gold = (
        (hsv[:, :, 0] >= 18)
        & (hsv[:, :, 0] <= 29)
        & (hsv[:, :, 1] >= 175)
        & (hsv[:, :, 2] >= 200)
    ).astype(np.uint8) * 255

    # Keep only playable track region, excluding top/left/right HUD icons
    track = np.zeros((h, w), dtype=np.uint8)
    track[int(h * 0.24) : int(h * 0.95), int(w * 0.10) : int(w * 0.84)] = 255
    track[: int(h * 0.54), : int(w * 0.27)] = 0  # Left reward icon (chest/helmet/magnet)
    gold = cv2.bitwise_and(gold, track)

    # Exclude all obstacle boxes & Bear so tiger stripes, excavators, mushrooms, chests never trigger coin boxes
    for box in [*existing_boxes, *([bear_box] if bear_box is not None else [])]:
        x1, y1, x2, y2 = [int(round(v)) for v in box.to_xyxy(w, h)]
        gold[max(0, y1 - 3) : min(h, y2 + 3), max(0, x1 - 3) : min(w, x2 + 3)] = 0

    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    gold = cv2.morphologyEx(gold, cv2.MORPH_OPEN, k)
    gold = cv2.morphologyEx(gold, cv2.MORPH_CLOSE, k)

    num_labels, _labels, stats, _centroids = cv2.connectedComponentsWithStats(gold, connectivity=8)
    coins: list[YoloBox] = []
    min_area = h * w * 0.00022
    for cid in range(1, num_labels):
        area = float(stats[cid, cv2.CC_STAT_AREA])
        if area < min_area:
            continue
        x1 = int(stats[cid, cv2.CC_STAT_LEFT])
        y1 = int(stats[cid, cv2.CC_STAT_TOP])
        bw = int(stats[cid, cv2.CC_STAT_WIDTH])
        bh = int(stats[cid, cv2.CC_STAT_HEIGHT])
        nw, nh = bw / float(w), bh / float(h)
        if not (0.016 <= nw <= 0.16 and 0.014 <= nh <= 0.14):
            continue
        aspect = bh / max(1.0, float(bw))
        if not (0.55 <= aspect <= 2.3):
            continue
        fill = area / max(1.0, float(bw * bh))
        if fill < 0.38:
            continue
        # Pad slightly by 2px so box frames the outer coin rim cleanly
        coins.append(
            YoloBox.from_xyxy(
                CLS_COIN,
                max(0, x1 - 2),
                max(0, y1 - 2),
                min(w, x1 + bw + 2),
                min(h, y1 + bh + 2),
                float(w),
                float(h),
            )
        )

    coins.sort(key=lambda b: -(b.cy + b.h / 2.0))
    return coins[:14]


def build_v6_starter_batch(
    *,
    v5_master: Path,
    crashes_root: Path,
    bursts_root: Path,
    weights_v5: Path,
    out_dir: Path,
    master_quota: int = 90,
    recent_quota: int = 50,
    conf: float = 0.28,
) -> dict[str, object]:
    """Assemble ~140 diverse frames with verified 0..11 boxes + auto pre-boxes for Bear poses & coins."""
    from ultralytics import YOLO

    img_out = out_dir / "images"
    lbl_out = out_dir / "labels"
    shutil.rmtree(img_out, ignore_errors=True)
    shutil.rmtree(lbl_out, ignore_errors=True)
    img_out.mkdir(parents=True, exist_ok=True)
    lbl_out.mkdir(parents=True, exist_ok=True)
    (out_dir / "classes.txt").write_text("\n".join(V6_CLASSES) + "\n", encoding="utf-8")

    # 1. Stratified pick from seed_v5_master (preserve existing verified 0..11 boxes)
    master_imgs = sorted((v5_master / "images").glob("*.jpg"))
    air_cands: list[Path] = []
    roll_cands: list[Path] = []
    run_cands: list[Path] = []
    for p in master_imgs:
        bgr = _read_bgr(p)
        if bgr is None:
            continue
        lbl_p = v5_master / "labels" / f"{p.stem}.txt"
        existing = load_yolo_boxes(lbl_p)
        bear = detect_bear_prelabel(bgr, existing)
        if bear is not None and bear.cls_id == CLS_BEAR_AIR:
            air_cands.append(p)
        elif bear is not None and bear.cls_id == CLS_BEAR_ROLL:
            roll_cands.append(p)
        else:
            run_cands.append(p)

    def _evenly_pick(items: list[Path], k: int) -> list[Path]:
        if len(items) <= k or k <= 0:
            return items[: max(0, k)]
        idxs = np.linspace(0, len(items) - 1, k, dtype=int)
        return [items[int(i)] for i in idxs]

    picked_air = _evenly_pick(air_cands, min(30, master_quota // 3))
    picked_roll = _evenly_pick(roll_cands, min(20, master_quota // 4))
    rem = max(0, master_quota - len(picked_air) - len(picked_roll))
    picked_run = _evenly_pick(run_cands, rem)
    master_selected = picked_air + picked_roll + picked_run

    # 2. Recent crash & burst gameplay frames (20261211_* + 20261220_*)
    recent_pool: list[tuple[str, Path]] = []
    for prefix in ("20261220_", "20261211_"):
        for d in sorted(crashes_root.glob(f"{prefix}*")):
            raw = d / "raw"
            if not raw.is_dir():
                continue
            frames = sorted(raw.glob("*.jpg"))
            # Drop the trailing post-crash Vick animation frames so only active gameplay enters the review batch.
            active_frames = frames[:-34] if len(frames) > 40 else frames
            for p in active_frames[::3]:
                bgr = _read_bgr(p)
                if bgr is not None and classify_bear_screen(bgr) == "play":
                    recent_pool.append((f"v6_crash_{d.name}_{p.stem}.jpg", p))
        for d in sorted(bursts_root.glob(f"{prefix}*")):
            raw = d / "raw"
            if not raw.is_dir():
                continue
            frames = sorted(raw.glob("*.jpg"))
            for p in frames[::5]:
                bgr = _read_bgr(p)
                if bgr is not None and classify_bear_screen(bgr) == "play":
                    recent_pool.append((f"v6_burst_{d.name}_{p.stem}.jpg", p))

    if len(recent_pool) > recent_quota:
        idxs = np.linspace(0, len(recent_pool) - 1, recent_quota, dtype=int)
        recent_selected = [recent_pool[int(i)] for i in idxs]
    else:
        recent_selected = recent_pool

    model = YOLO(str(weights_v5))
    counts: Counter[str] = Counter()
    total_images = 0

    def _finalize_one(dst_name: str, src_img: Path, base_boxes: list[YoloBox]) -> None:
        nonlocal total_images
        dst_img = img_out / dst_name
        shutil.copy2(src_img, dst_img)
        bgr = _read_bgr(dst_img)
        if bgr is None:
            return
        bear_box = detect_bear_prelabel(bgr, base_boxes)
        coin_boxes = detect_coin_prelabels(bgr, base_boxes, bear_box)
        all_boxes = list(base_boxes)
        if bear_box is not None:
            all_boxes.append(bear_box)
        all_boxes.extend(coin_boxes)
        save_yolo_boxes(lbl_out / f"{dst_img.stem}.txt", all_boxes)
        for b in all_boxes:
            counts[V6_CLASSES[b.cls_id]] += 1
        total_images += 1

    # Process seed_v5_master frames (retain ground-truth 0..11 boxes)
    for src in master_selected:
        base_boxes = [b for b in load_yolo_boxes(v5_master / "labels" / f"{src.stem}.txt") if b.cls_id < 12]
        _finalize_one(f"v6_m_{src.name}", src, base_boxes)

    # Process recent capture frames (predict 0..11 via v5 weights)
    for idx in range(0, len(recent_selected), 8):
        chunk = recent_selected[idx : idx + 8]
        pils = [Image.open(io.BytesIO(src.read_bytes())).convert("RGB") for _, src in chunk]
        preds = model.predict(pils, imgsz=640, conf=conf, verbose=False)
        for (dst_name, src), pred in zip(chunk, preds):
            base_boxes: list[YoloBox] = []
            if pred.boxes is not None and len(pred.boxes) > 0:
                xywhn = pred.boxes.xywhn.cpu().numpy()
                clss = pred.boxes.cls.cpu().numpy().astype(int)
                for (cx, cy, bw, bh), cid in zip(xywhn, clss):
                    if 0 <= cid < 12:
                        base_boxes.append(YoloBox(int(cid), float(cx), float(cy), float(bw), float(bh)))
            _finalize_one(dst_name, src, base_boxes)

    summary = {
        "total_images": total_images,
        "master_images": len(master_selected),
        "recent_images": len(recent_selected),
        "master_pool_air": len(air_cands),
        "master_pool_roll": len(roll_cands),
        "class_counts": dict(counts),
        "out_dir": str(out_dir),
    }
    (out_dir / "prelabel_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Bear Run v6 pre-labeled batch (Bear poses + coins).")
    parser.add_argument("--v5-master", type=Path, default=ROOT_DIR / "datasets/bear-run/seed_v5_master")
    parser.add_argument("--crashes-root", type=Path, default=ROOT_DIR / "datasets/bear-run/crashes")
    parser.add_argument("--bursts-root", type=Path, default=ROOT_DIR / "datasets/bear-run/live_bursts")
    parser.add_argument("--weights", type=Path, default=ROOT_DIR / "weights/bear-run-v5.pt")
    parser.add_argument("--out-dir", type=Path, default=ROOT_DIR / "datasets/bear-run/seed_v6_prelabeled")
    parser.add_argument("--master-quota", type=int, default=90)
    parser.add_argument("--recent-quota", type=int, default=50)
    args = parser.parse_args()
    summary = build_v6_starter_batch(
        v5_master=args.v5_master,
        crashes_root=args.crashes_root,
        bursts_root=args.bursts_root,
        weights_v5=args.weights,
        out_dir=args.out_dir,
        master_quota=args.master_quota,
        recent_quota=args.recent_quota,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
