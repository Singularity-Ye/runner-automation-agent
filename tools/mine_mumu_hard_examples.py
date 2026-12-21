"""Mine high-value MuMu hard examples (brick tunnel walls, occlusions, crashes) and pre-label with YOLO."""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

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
FRAME_RE = re.compile(r"frame_(\d+)\.jpg$")


@dataclass
class CandidateFrame:
    run_name: str
    frame_idx: int
    image_path: Path
    reasons: set[str]
    priority: int
    is_clean_raw: bool


def _read_bgr(path: Path) -> np.ndarray | None:
    buf = np.frombuffer(path.read_bytes(), np.uint8)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def _write_bgr(path: Path, image: np.ndarray) -> None:
    ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    if not ok:
        raise RuntimeError(f"Failed to encode image: {path}")
    path.write_bytes(encoded.tobytes())


def _is_overlay_or_menu(bgr: np.ndarray) -> bool:
    """Skip dimmed/white save-me dialogs or dark transitions without gameplay."""
    h, w = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    mid = hsv[int(h * 0.30) : int(h * 0.65), int(w * 0.15) : int(w * 0.85)]
    white_frac = float(np.mean((mid[:, :, 1] < 35) & (mid[:, :, 2] > 215)))
    mean_v = float(np.mean(hsv[:, :, 2]))
    return white_frac > 0.38 or mean_v < 45.0


def _brick_wall_ratio(bgr: np.ndarray) -> float:
    """Measure saturated warm orange-red brick tunnel pixels in the upper-middle band."""
    h, w = bgr.shape[:2]
    band = bgr[int(h * 0.16) : int(h * 0.52), int(w * 0.08) : int(w * 0.92)]
    hsv = cv2.cvtColor(band, cv2.COLOR_BGR2HSV)
    brick_mask = (
        (hsv[:, :, 0] >= 2)
        & (hsv[:, :, 0] <= 12)
        & (hsv[:, :, 1] >= 135)
        & (hsv[:, :, 2] >= 75)
        & (hsv[:, :, 2] <= 235)
    )
    return float(np.mean(brick_mask))


def _load_decisions(run_dir: Path) -> dict[int, dict]:
    path = run_dir / "decisions.jsonl"
    if not path.is_file():
        return {}
    rows: dict[int, dict] = {}
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        idx = row.get("frame")
        if isinstance(idx, int):
            rows[idx] = row
    return rows


def _flag_temporal_suspects(decisions: dict[int, dict]) -> dict[int, set[str]]:
    suspects: dict[int, set[str]] = {}
    sorted_frames = sorted(decisions)
    for pos, idx in enumerate(sorted_frames):
        row = decisions[idx]
        dets = row.get("detections", [])
        names = {d.get("name") for d in dets}
        has_wall = "wall" in names
        has_jump_barrier = bool(names & {"jump-roll-barrier", "jump-barrier"})

        if not has_wall and has_jump_barrier:
            seen_recent_wall = any(
                "wall" in {d.get("name") for d in decisions[sorted_frames[j]].get("detections", [])}
                for j in range(max(0, pos - 18), pos)
                if idx - sorted_frames[j] <= 35
            )
            if seen_recent_wall:
                suspects.setdefault(idx, set()).add("wall_dropped_behind_barrier")

        if row.get("action") == "UP" and has_jump_barrier and not has_wall:
            followed_by_dodge = any(
                decisions[sorted_frames[j]].get("action") in {"LEFT", "RIGHT", "DOUBLE_LEFT", "DOUBLE_RIGHT"}
                for j in range(pos + 1, min(len(sorted_frames), pos + 10))
                if sorted_frames[j] - idx <= 12
            )
            if followed_by_dodge:
                suspects.setdefault(idx, set()).add("up_then_emergency_dodge")
    return suspects


def _iter_run_images(run_dir: Path, raw_only: bool) -> list[tuple[int, Path, bool, bool]]:
    """Yield (frame_idx, path, is_crash, is_clean_raw), preferring clean raw/ copies."""
    entries: dict[tuple[int, bool], tuple[int, Path, bool, bool]] = {}
    for jpg in sorted(run_dir.glob("raw/frame_*.jpg")):
        m = FRAME_RE.search(jpg.name)
        if m:
            idx = int(m.group(1))
            entries[(idx, False)] = (idx, jpg, False, True)
    for jpg in sorted(run_dir.glob("crashes/crash_*/raw/frame_*.jpg")):
        m = FRAME_RE.search(jpg.name)
        if m:
            idx = int(m.group(1))
            entries[(idx, True)] = (idx, jpg, True, True)
    if not raw_only:
        for jpg in sorted(run_dir.glob("frame_*.jpg")):
            m = FRAME_RE.search(jpg.name)
            if m and (int(m.group(1)), False) not in entries:
                entries[(int(m.group(1)), False)] = (int(m.group(1)), jpg, False, False)
        for jpg in sorted(run_dir.glob("crashes/crash_*/frame_*.jpg")):
            m = FRAME_RE.search(jpg.name)
            if m and (int(m.group(1)), True) not in entries:
                entries[(int(m.group(1)), True)] = (int(m.group(1)), jpg, True, False)
    return [entries[k] for k in sorted(entries)]


def collect_candidates(
    runs_dir: Path,
    min_frame_gap: int = 4,
    *,
    raw_only: bool = False,
    bursts_dir: Path | None = None,
) -> list[CandidateFrame]:
    by_key: dict[tuple[str, int], CandidateFrame] = {}

    def add_candidate(
        run_name: str, frame_idx: int, image_path: Path, reason: str, priority: int, is_clean_raw: bool
    ) -> None:
        key = (run_name, frame_idx)
        existing = by_key.get(key)
        if existing is None:
            by_key[key] = CandidateFrame(run_name, frame_idx, image_path, {reason}, priority, is_clean_raw)
        else:
            existing.reasons.add(reason)
            existing.priority = max(existing.priority, priority)
            if is_clean_raw and not existing.is_clean_raw:
                existing.image_path = image_path
                existing.is_clean_raw = True
            elif is_clean_raw == existing.is_clean_raw and "crashes" not in str(image_path):
                existing.image_path = image_path

    if bursts_dir is not None and bursts_dir.is_dir():
        for burst_sub in sorted(p for p in bursts_dir.iterdir() if p.is_dir()):
            for jpg in sorted((burst_sub / "raw").glob("frame_*.jpg")):
                m = FRAME_RE.search(jpg.name)
                if not m:
                    continue
                bgr = _read_bgr(jpg)
                if bgr is None or _is_overlay_or_menu(bgr):
                    continue
                add_candidate(f"burst_{burst_sub.name}", int(m.group(1)), jpg, "manual_f10_burst", 4, True)

    if runs_dir.is_dir():
        for run_dir in sorted(p for p in runs_dir.iterdir() if p.is_dir()):
            decisions = _load_decisions(run_dir)
            suspects = _flag_temporal_suspects(decisions)
            for frame_idx, jpg, is_crash, is_clean_raw in _iter_run_images(run_dir, raw_only=raw_only):
                bgr = _read_bgr(jpg)
                if bgr is None or _is_overlay_or_menu(bgr):
                    continue
                row = decisions.get(frame_idx, {})
                det_names = {d.get("name") for d in row.get("detections", [])}
                brick_ratio = _brick_wall_ratio(bgr)

                for reason in suspects.get(frame_idx, ()):
                    add_candidate(run_dir.name, frame_idx, jpg, reason, 3, is_clean_raw)

                if brick_ratio >= 0.06 and "wall" not in det_names:
                    add_candidate(run_dir.name, frame_idx, jpg, "brick_color_wall_missed", 2, is_clean_raw)
                elif is_crash and (frame_idx % 4 == 0 or row.get("blocked")):
                    add_candidate(run_dir.name, frame_idx, jpg, "crash_window", 1, is_clean_raw)

    selected: list[CandidateFrame] = []
    kept_frames: dict[str, list[int]] = {}
    ranked = sorted(
        by_key.values(),
        key=lambda c: (-int(c.is_clean_raw), -c.priority, -len(c.reasons), c.run_name, c.frame_idx),
    )
    for item in ranked:
        prev = kept_frames.setdefault(item.run_name, [])
        if any(abs(item.frame_idx - k) < min_frame_gap for k in prev):
            continue
        selected.append(item)
        prev.append(item.frame_idx)
    return selected


def export_dataset(
    candidates: list[CandidateFrame],
    out_dir: Path,
    weights_path: Path | None,
    conf: float = 0.22,
    max_images: int = 80,
) -> list[dict]:
    images_dir = out_dir / "images"
    labels_dir = out_dir / "labels"
    preview_dir = out_dir / "preview"
    for folder in (images_dir, labels_dir, preview_dir):
        folder.mkdir(parents=True, exist_ok=True)
        for old_file in folder.iterdir():
            if old_file.is_file():
                old_file.unlink()
    (out_dir / "classes.txt").write_text("\n".join(CLASSES) + "\n", encoding="utf-8")
    names_yaml = "\n".join(f"  {idx}: {name}" for idx, name in enumerate(CLASSES))
    (out_dir / "data.yaml").write_text(
        f"path: {out_dir.as_posix()}\ntrain: images\nval: images\nnc: {len(CLASSES)}\nnames:\n{names_yaml}\n",
        encoding="utf-8",
    )

    model = None
    if weights_path is not None and weights_path.is_file():
        from ultralytics import YOLO

        model = YOLO(str(weights_path))

    manifest: list[dict] = []
    chosen = sorted(candidates[:max_images], key=lambda c: (c.run_name, c.frame_idx))
    for item in chosen:
        bgr = _read_bgr(item.image_path)
        if bgr is None:
            continue
        h, w = bgr.shape[:2]
        stem = f"{item.run_name}_f{item.frame_idx:05d}"
        _write_bgr(images_dir / f"{stem}.jpg", bgr)

        yolo_lines: list[str] = []
        preview = bgr.copy()
        if model is not None:
            res = model.predict(bgr, conf=conf, verbose=False)[0]
            if res.boxes is not None:
                for box in res.boxes:
                    cls_id = int(box.cls[0])
                    score = float(box.conf[0])
                    x1, y1, x2, y2 = [float(v) for v in box.xyxy[0]]
                    cx = max(0.0, min(1.0, ((x1 + x2) / 2.0) / w))
                    cy = max(0.0, min(1.0, ((y1 + y2) / 2.0) / h))
                    bw = max(0.0, min(1.0, (x2 - x1) / w))
                    bh = max(0.0, min(1.0, (y2 - y1) / h))
                    yolo_lines.append(f"{cls_id} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")

                    color = (0, 0, 255) if cls_id == 13 else (0, 220, 120)
                    cv2.rectangle(preview, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)
                    label = f"{CLASSES[cls_id]} {score:.2f}" if 0 <= cls_id < len(CLASSES) else str(cls_id)
                    cv2.putText(preview, label, (int(x1), max(18, int(y1) - 4)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)

        reason_tag = f"{'RAW' if item.is_clean_raw else 'DEBUG'}:{','.join(sorted(item.reasons))}"
        cv2.putText(preview, reason_tag, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 215, 255), 2, cv2.LINE_AA)
        (labels_dir / f"{stem}.txt").write_text("\n".join(yolo_lines) + ("\n" if yolo_lines else ""), encoding="utf-8")
        _write_bgr(preview_dir / f"{stem}.jpg", preview)
        manifest.append({
            "stem": stem,
            "source": str(item.image_path),
            "clean_raw": item.is_clean_raw,
            "reasons": sorted(item.reasons),
            "priority": item.priority,
            "prelabel_count": len(yolo_lines),
        })

    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Mine MuMu hard examples and pre-label with YOLO.")
    parser.add_argument("--runs-dir", type=Path, default=root / "artifacts" / "mumu_runs")
    parser.add_argument("--bursts-dir", type=Path, default=root / "datasets" / "mumu-manual-bursts")
    parser.add_argument("--out-dir", type=Path, default=root / "datasets" / "mumu-wall-hard-examples")
    parser.add_argument(
        "--weights",
        type=Path,
        default=root / "datasets" / "subway-surfers" / "runs" / "gpu-finetune-50e-w0-20261027" / "weights" / "best.pt",
    )
    parser.add_argument("--conf", type=float, default=0.22)
    parser.add_argument("--min-gap", type=int, default=4)
    parser.add_argument("--max-images", type=int, default=80)
    parser.add_argument("--raw-only", action="store_true")
    parser.add_argument("--bursts-only", action="store_true")
    parser.add_argument("--skip-yolo", action="store_true")
    args = parser.parse_args()

    candidates = collect_candidates(
        Path("__none__") if args.bursts_only else args.runs_dir,
        min_frame_gap=args.min_gap,
        raw_only=args.raw_only,
        bursts_dir=args.bursts_dir,
    )
    manifest = export_dataset(
        candidates,
        args.out_dir,
        None if args.skip_yolo else args.weights,
        conf=args.conf,
        max_images=args.max_images,
    )
    clean_count = sum(1 for row in manifest if row["clean_raw"])
    print(
        f"Found {len(candidates)} candidate frames; exported {len(manifest)} samples "
        f"(clean_raw={clean_count}, debug_annotated={len(manifest) - clean_count}) to {args.out_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
