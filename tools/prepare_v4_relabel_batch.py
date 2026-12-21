from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from prepare_bear_dataset import VAL_RANGES, _frame_num, build_bear_dataset, is_val_frame

V4_CLASSES = [
    "block",          # 0
    "roll_barrier",   # 1
    "jump_barrier",   # 2: 1-lane upright ↑ sign ONLY
    "ground_hazard",  # 3: bear trap
    "tiger",          # 4: wild tiger & mounted tiger silhouette
    "excavator",      # 5
    "mushroom",       # 6
    "rolling_log",    # 7: full-track horizontal rolling log
    "gopher_pit",     # 8: wide dirt gopher pit
    "tiger_egg",      # 9: striped tiger powerup egg (ride tiger)
]

V4_TRAIN_VAL_RANGES: tuple[tuple[int, int], ...] = ((408, 642), (1620, 1645), (2360, 2530))
V4_TRAIN_VAL_NAMES: frozenset[str] = frozenset({"v4_extra_10002.jpg", "v4_extra_10010.jpg"})

WIDE_JUMP_MIN_AR = 3.0
WIDE_JUMP_MIN_W = 0.40


def upgrade_v3_box_to_v4(
    cls_id: int,
    w: float,
    h: float,
    *,
    wide_ar: float = WIDE_JUMP_MIN_AR,
    wide_w: float = WIDE_JUMP_MIN_W,
) -> int:
    """Split wide jump_barrier (cls 2) boxes into rolling_log (cls 7) starter tags."""
    if cls_id == 2:
        ar = float(w) / max(float(h), 1e-6)
        if ar >= wide_ar or float(w) >= wide_w:
            return 7
    return int(cls_id)


def convert_label_text_v3_to_v4(
    raw_text: str,
    *,
    wide_ar: float = WIDE_JUMP_MIN_AR,
    wide_w: float = WIDE_JUMP_MIN_W,
) -> tuple[str, list[int]]:
    """Rewrite YOLO label lines from 7-class v3 schema to 10-class v4 starter schema."""
    out_lines: list[str] = []
    classes_seen: list[int] = []
    for line in raw_text.splitlines():
        parts = line.strip().split()
        if len(parts) < 5:
            continue
        cls_id = int(float(parts[0]))
        xc, yc, w, h = (float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4]))
        new_cls = upgrade_v3_box_to_v4(cls_id, w, h, wide_ar=wide_ar, wide_w=wide_w)
        out_lines.append(f"{new_cls} {xc:.6f} {yc:.6f} {w:.6f} {h:.6f}")
        classes_seen.append(new_cls)
    text = ("\n".join(out_lines) + "\n") if out_lines else ""
    return text, classes_seen


def _write_classes_txt(dataset_dir: Path, classes: list[str] = V4_CLASSES) -> None:
    (dataset_dir / "classes.txt").write_text("\n".join(classes) + "\n", encoding="utf-8")


def _reset_dataset_dir(dataset_dir: Path) -> tuple[Path, Path]:
    if dataset_dir.exists():
        shutil.rmtree(dataset_dir)
    img_dir = dataset_dir / "images"
    lbl_dir = dataset_dir / "labels"
    img_dir.mkdir(parents=True, exist_ok=True)
    lbl_dir.mkdir(parents=True, exist_ok=True)
    _write_classes_txt(dataset_dir)
    return img_dir, lbl_dir


def collect_extra_wide_jump_candidates(
    bear_root: Path,
    weights_path: Path,
    *,
    existing_names: set[str] | None = None,
    val_ranges: tuple[tuple[int, int], ...] = VAL_RANGES,
    conf: float = 0.25,
    max_raw_sampled: int = 16,
    max_live_bursts: int = 24,
    max_crashes: int = 8,
) -> list[tuple[Path, str]]:
    """Mine diverse unseen non-val frames that already trigger wide jump_barrier detections."""
    from ultralytics import YOLO

    existing = existing_names or set()
    candidates: list[tuple[str, Path]] = []

    raw_sampled_dir = bear_root / "raw_capture" / "20261129_203432" / "sampled"
    if raw_sampled_dir.exists():
        for p in sorted(raw_sampled_dir.glob("*.jpg")):
            if p.name in existing:
                continue
            if is_val_frame(_frame_num(p), val_ranges):
                continue
            candidates.append(("raw_sampled", p))

    crashes_dir = bear_root / "crashes"
    if crashes_dir.exists():
        for cdir in sorted(crashes_dir.iterdir()):
            raw_dir = cdir / "raw"
            if not raw_dir.is_dir():
                continue
            imgs = sorted(raw_dir.glob("*.jpg"))
            if len(imgs) >= 4:
                # Sample early & mid pre-impact clean raw frames per crash clip.
                candidates.append(("crash", imgs[0]))
                candidates.append(("crash", imgs[len(imgs) // 2]))

    live_dir = bear_root / "live_bursts"
    last_cand_live_ts: tuple[str, int] | None = None
    if live_dir.exists():
        for bdir in sorted(live_dir.iterdir()):
            raw_dir = bdir / "raw"
            if not raw_dir.is_dir():
                continue
            b_name = bdir.name
            if len(b_name) >= 15 and b_name[:8].isdigit() and b_name[9:15].isdigit():
                cur_day = b_name[:8]
                cur_sec = int(b_name[9:11]) * 3600 + int(b_name[11:13]) * 60 + int(b_name[13:15])
                if last_cand_live_ts is not None and last_cand_live_ts[0] == cur_day and abs(cur_sec - last_cand_live_ts[1]) < 4:
                    continue
                last_cand_live_ts = (cur_day, cur_sec)
            imgs = sorted(raw_dir.glob("*.jpg"))
            if imgs:
                candidates.append(("live_burst", imgs[len(imgs) // 3]))

    if not candidates or not weights_path.exists():
        return []

    model = YOLO(str(weights_path))
    paths = [str(p) for _, p in candidates]

    def _run_predict(dev: str | None) -> list[object]:
        kw: dict[str, object] = {"source": paths, "conf": conf, "imgsz": 640, "batch": 8, "verbose": False, "stream": True}
        if dev is not None:
            kw["device"] = dev
        return list(model.predict(**kw))

    try:
        results = _run_predict(None)
    except Exception as exc:
        if "out of memory" not in str(exc).lower():
            raise
        results = _run_predict("cpu")

    bucket_counts: Counter[str] = Counter()
    limits = {
        "raw_sampled": max_raw_sampled,
        "live_burst": max_live_bursts,
        "crash": max_crashes,
    }
    selected: list[tuple[Path, str]] = []
    seen_crash_dirs: set[str] = set()
    last_live_ts: tuple[str, int] | None = None

    for (tag, img_path), res in zip(candidates, results):
        if bucket_counts[tag] >= limits[tag]:
            continue
        if res.boxes is None or len(res.boxes) == 0:
            continue

        if tag == "crash":
            c_name = img_path.parents[1].name
            if c_name in seen_crash_dirs:
                continue

        has_wide = False
        lines: list[str] = []
        for cls_t, xywhn_t in zip(res.boxes.cls, res.boxes.xywhn):
            cls_id = int(cls_t.item())
            xc, yc, w, h = [float(v) for v in xywhn_t.tolist()]
            new_cls = upgrade_v3_box_to_v4(cls_id, w, h, wide_ar=2.8, wide_w=0.36)
            if new_cls == 7:
                has_wide = True
            lines.append(f"{new_cls} {xc:.6f} {yc:.6f} {w:.6f} {h:.6f}")

        if not has_wide:
            continue

        # Space out consecutive raw_sampled frames (`frame_02950..03040`) so each log/pit is distinct.
        if tag == "raw_sampled":
            fnum = _frame_num(img_path)
            if any(abs(fnum - _frame_num(prev_p)) < 25 for prev_p, _ in selected if prev_p.parent == img_path.parent):
                continue

        if tag == "live_burst":
            b_name = img_path.parents[1].name  # e.g. 20261201_215718
            if len(b_name) >= 15 and b_name[:8].isdigit() and b_name[9:15].isdigit():
                cur_day, cur_sec = b_name[:8], int(b_name[9:11]) * 3600 + int(b_name[11:13]) * 60 + int(b_name[13:15])
                if last_live_ts is not None and last_live_ts[0] == cur_day and abs(cur_sec - last_live_ts[1]) < 4:
                    continue
                last_live_ts = (cur_day, cur_sec)

        if tag == "crash":
            seen_crash_dirs.add(img_path.parents[1].name)

        bucket_counts[tag] += 1
        selected.append((img_path, "\n".join(lines) + "\n"))

    return selected


def prepare_v4_workspaces(
    seed_dirs: list[Path],
    master_dir: Path,
    review_dir: Path,
    *,
    extra_candidates: list[tuple[Path, str]] | None = None,
) -> dict[str, object]:
    """Build seed_v4_master (all frames) and seed_v4_review (jump/extra subset) with matching filenames."""
    m_img, m_lbl = _reset_dataset_dir(master_dir)
    r_img, r_lbl = _reset_dataset_dir(review_dir)

    master_counts: Counter[int] = Counter()
    review_counts: Counter[int] = Counter()
    master_images = 0
    review_images = 0

    for sdir in seed_dirs:
        s_img = sdir / "images"
        s_lbl = sdir / "labels"
        if not s_img.exists():
            continue
        for img_path in sorted(s_img.glob("*.jpg")):
            if (m_img / img_path.name).exists():
                continue
            lbl_path = s_lbl / f"{img_path.stem}.txt"
            raw_lbl = lbl_path.read_text(encoding="utf-8") if lbl_path.exists() else ""
            new_lbl, cls_list = convert_label_text_v3_to_v4(raw_lbl)

            shutil.copy2(img_path, m_img / img_path.name)
            (m_lbl / f"{img_path.stem}.txt").write_text(new_lbl, encoding="utf-8")
            master_images += 1
            for c in cls_list:
                master_counts[c] += 1

            # Include in focused review queue if it contains any jump obstacle (2 or 7 or 8).
            if any(c in (2, 7, 8) for c in cls_list):
                shutil.copy2(img_path, r_img / img_path.name)
                (r_lbl / f"{img_path.stem}.txt").write_text(new_lbl, encoding="utf-8")
                review_images += 1
                for c in cls_list:
                    review_counts[c] += 1

    extra_added = 0
    for idx, (src_img, prelabel_text) in enumerate(extra_candidates or [], start=10001):
        out_stem = f"v4_extra_{idx:05d}"
        out_name = f"{out_stem}{src_img.suffix.lower()}"
        norm_text, cls_list = convert_label_text_v3_to_v4(prelabel_text)

        shutil.copy2(src_img, m_img / out_name)
        (m_lbl / f"{out_stem}.txt").write_text(norm_text, encoding="utf-8")
        shutil.copy2(src_img, r_img / out_name)
        (r_lbl / f"{out_stem}.txt").write_text(norm_text, encoding="utf-8")

        master_images += 1
        review_images += 1
        extra_added += 1
        for c in cls_list:
            master_counts[c] += 1
            review_counts[c] += 1

    return {
        "master_images": master_images,
        "review_images": review_images,
        "extra_added": extra_added,
        "master_class_counts": {V4_CLASSES[k]: master_counts[k] for k in sorted(master_counts)},
        "review_class_counts": {V4_CLASSES[k]: review_counts[k] for k in sorted(review_counts)},
    }


def sync_review_to_master(review_dir: Path, master_dir: Path) -> dict[str, int]:
    """Sync edited labels (and deleted/excluded images) from seed_v4_review back to seed_v4_master."""
    r_img = review_dir / "images"
    r_lbl = review_dir / "labels"
    r_exc = review_dir / "excluded"
    m_img = master_dir / "images"
    m_lbl = master_dir / "labels"
    m_exc = master_dir / "excluded"

    synced_labels = 0
    excluded_moved = 0

    for img_path in sorted(r_img.glob("*.jpg")):
        src_lbl = r_lbl / f"{img_path.stem}.txt"
        dst_lbl = m_lbl / f"{img_path.stem}.txt"
        if src_lbl.exists() and (m_img / img_path.name).exists():
            dst_lbl.write_text(src_lbl.read_text(encoding="utf-8"), encoding="utf-8")
            synced_labels += 1

    if r_exc.exists():
        m_exc.mkdir(parents=True, exist_ok=True)
        for exc_img in sorted(r_exc.glob("*.jpg")):
            target_img = m_img / exc_img.name
            target_lbl = m_lbl / f"{exc_img.stem}.txt"
            if target_img.exists():
                shutil.move(str(target_img), str(m_exc / exc_img.name))
                if target_lbl.exists():
                    target_lbl.unlink()
                excluded_moved += 1

    _write_classes_txt(master_dir)
    return {"synced_labels": synced_labels, "excluded_moved": excluded_moved}


def build_v4_train_dataset(
    master_dir: Path,
    out_dir: Path,
    *,
    active_classes: list[str] = V4_CLASSES[:9],
    val_ranges: tuple[tuple[int, int], ...] = V4_TRAIN_VAL_RANGES,
    val_names: frozenset[str] = V4_TRAIN_VAL_NAMES,
) -> dict[str, object]:
    """Build Route-A train_v4 YOLO dataset (9 classes 0..8) with balanced rolling_log val split."""
    if out_dir.exists():
        shutil.rmtree(out_dir)

    for split in ("train", "valid"):
        (out_dir / split / "images").mkdir(parents=True, exist_ok=True)
        (out_dir / split / "labels").mkdir(parents=True, exist_ok=True)

    counts = {"train": Counter(), "valid": Counter()}
    img_counts = {"train": 0, "valid": 0}
    max_cls = len(active_classes)

    for img_path in sorted((master_dir / "images").glob("*.jpg")):
        is_val = (img_path.name in val_names) or is_val_frame(_frame_num(img_path), val_ranges)
        split = "valid" if is_val else "train"
        src_lbl = master_dir / "labels" / f"{img_path.stem}.txt"
        raw_lines = src_lbl.read_text(encoding="utf-8").splitlines() if src_lbl.exists() else []
        kept_lines: list[str] = []
        for line in raw_lines:
            parts = line.strip().split()
            if len(parts) < 5:
                continue
            cls_id = int(float(parts[0]))
            if 0 <= cls_id < max_cls:
                kept_lines.append(line.strip())
                counts[split][active_classes[cls_id]] += 1

        shutil.copy2(img_path, out_dir / split / "images" / img_path.name)
        (out_dir / split / "labels" / f"{img_path.stem}.txt").write_text(
            ("\n".join(kept_lines) + "\n") if kept_lines else "",
            encoding="utf-8",
        )
        img_counts[split] += 1

    yaml_lines = [
        f"path: {out_dir.resolve().as_posix()}",
        "train: train/images",
        "val: valid/images",
        f"nc: {len(active_classes)}",
        "names:",
        *[f"  {idx}: {name}" for idx, name in enumerate(active_classes)],
        "",
    ]
    (out_dir / "data.yaml").write_text("\n".join(yaml_lines), encoding="utf-8")
    return {
        "train_images": img_counts["train"],
        "valid_images": img_counts["valid"],
        "train_counts": dict(counts["train"]),
        "valid_counts": dict(counts["valid"]),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prepare Bear Run v4 split-class relabeling datasets")
    parser.add_argument("--sync", action="store_true", help="Sync reviewed labels from seed_v4_review back to seed_v4_master")
    parser.add_argument("--build-train", action="store_true", help="Also build datasets/bear-run/train_v4 from seed_v4_master")
    parser.add_argument("--weights", default=str(ROOT / "weights" / "bear-run-v3.pt"))
    args = parser.parse_args(argv)

    bear_root = ROOT / "datasets" / "bear-run"
    master_dir = bear_root / "seed_v4_master"
    review_dir = bear_root / "seed_v4_review"

    if args.sync:
        stats = sync_review_to_master(review_dir, master_dir)
        print("[SYNC]", stats)
        if args.build_train:
            train_stats = build_v4_train_dataset(master_dir, bear_root / "train_v4")
            print("[TRAIN_V4]", train_stats)
        return 0

    seed_dirs = [
        bear_root / "seed_v1",
        bear_root / "seed_v2_prelabeled",
        bear_root / "seed_v3_prelabeled",
    ]
    existing_names: set[str] = set()
    for sd in seed_dirs:
        if (sd / "images").exists():
            existing_names.update(p.name for p in (sd / "images").glob("*.jpg"))

    extras = collect_extra_wide_jump_candidates(
        bear_root,
        Path(args.weights),
        existing_names=existing_names,
    )
    summary = prepare_v4_workspaces(seed_dirs, master_dir, review_dir, extra_candidates=extras)
    print("[PREPARE_V4]", summary)
    if args.build_train:
        train_stats = build_v4_train_dataset(master_dir, bear_root / "train_v4")
        print("[TRAIN_V4]", train_stats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
