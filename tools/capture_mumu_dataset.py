"""Zero-GPU clean raw frame & F10 burst recorder for collecting fresh game datasets (e.g. bear-run) from MuMu."""
from __future__ import annotations

import argparse
from collections import deque
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import win32api
import win32con

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "src"))

from runner_agent.capture.screen import MssScreenCapture
from runner_agent.control.adb_touch import AdbTouchController


def _write_jpg(path: Path, bgr: np.ndarray) -> None:
    ok, buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    if ok:
        path.write_bytes(buf.tobytes())


def _thumb_signature(bgr: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    return cv2.resize(gray, (72, 128), interpolation=cv2.INTER_AREA)


def _is_motion_frame(prev_thumb: np.ndarray | None, curr_thumb: np.ndarray, min_diff: float = 3.0) -> bool:
    """Skip static/paused/menu frames so sampled captures stay diverse and informative."""
    if prev_thumb is None or min_diff <= 0:
        return True
    diff = float(np.mean(np.abs(curr_thumb.astype(np.int16) - prev_thumb.astype(np.int16))))
    return diff >= min_diff


def _probe_mumu_adb() -> None:
    try:
        ctrl = AdbTouchController.auto_connect()
    except Exception as exc:
        print(f"[INFO] MuMu ADB 探测跳过（仅采图不受影响）：{exc}")
        return
    if ctrl is None:
        print("[INFO] 暂未探测到 MuMu ADB 触控通道（仅采图不受影响；后续开启自动控制前再检查 ADB 即可）。")
        return
    try:
        print(f"[INFO] MuMu ADB 触控已就绪: {ctrl.serial} ({ctrl.screen_w}x{ctrl.screen_h})")
    finally:
        ctrl.close()


def record_mumu_dataset(
    *,
    game: str = "bear-run",
    out_root: Path | None = None,
    sample_every: int = 10,
    fps_limit: float = 15.0,
    max_sampled: int = 1500,
    min_diff: float = 3.0,
    resnip: bool = False,
) -> Path:
    if resnip:
        capture = MssScreenCapture.visual_snip_selection()
    else:
        capture = MssScreenCapture.from_mumu_window()
        if capture is None:
            print("[WARN] 未检测到桌面上的 MuMu 游戏窗口，转为手动框选。")
            capture = MssScreenCapture.visual_snip_selection()

    print(f"[INFO] 已锁定采集区域: {capture.region}")
    if capture.region["width"] > capture.region["height"]:
        print(
            f"[WARN] 当前锁定区域是横屏 ({capture.region['width']}x{capture.region['height']})！"
            "若锁到的是 MuMu 大厅而不是竖屏游戏窗口，请先点开《熊大快跑》竖屏窗口再重跑，或执行 run_bear_capture.bat --resnip 手动框选。"
        )
    _probe_mumu_adb()

    base_out = out_root or (ROOT_DIR / "datasets" / game / "raw_capture")
    session_dir = base_out / time.strftime("%Y%m%d_%H%M%S")
    sampled_dir = session_dir / "sampled"
    bursts_root = session_dir / "bursts"
    sampled_dir.mkdir(parents=True, exist_ok=True)
    bursts_root.mkdir(parents=True, exist_ok=True)

    print(f"[OK] 纯净采图模式启动（0 GPU 占用，目标目录：{session_dir}）")
    print("[INFO] 后台自动采图已开始：熊大跑起来后自动每 10 帧存 1 张（静止主页/弹窗自动跳过）。")
    print("[INFO] 遇到新障碍/关键画面按 [空格 Space] 连拍 ~2s，全部跑完按 [ESC] 结束。")

    history: deque[tuple[int, np.ndarray]] = deque(maxlen=30)
    saved_sampled: deque[Path] = deque(maxlen=max_sampled)
    prev_thumb: np.ndarray | None = None
    last_burst_key = False
    burst_dir: Path | None = None
    burst_remaining = 0
    burst_count = 0
    total_sampled = 0
    frame_idx = 0
    min_dt = 1.0 / max(1.0, fps_limit)
    last_sync = time.monotonic()

    try:
        while True:
            t0 = time.monotonic()
            if win32api.GetAsyncKeyState(win32con.VK_ESCAPE) & 0x8000:
                print("[OK] 已按 ESC，结束采图。")
                break

            burst_down = bool(win32api.GetAsyncKeyState(win32con.VK_SPACE) & 0x8000)
            burst_pressed = burst_down and not last_burst_key
            last_burst_key = burst_down

            if not resnip and t0 - last_sync >= 0.25:
                last_sync = t0
                capture.refresh_mumu_window()

            frame = capture.grab()
            history.append((frame_idx, frame.copy()))

            if burst_pressed:
                burst_count += 1
                burst_dir = bursts_root / (time.strftime("%H%M%S") + f"_f{frame_idx:05d}")
                burst_dir.mkdir(parents=True, exist_ok=True)
                for b_idx, b_img in list(history)[-10::2]:
                    _write_jpg(burst_dir / f"frame_{b_idx:05d}.jpg", b_img)
                burst_remaining = 26
                print(f"[BOOKMARK #{burst_count}] 空格触发连拍（追溯前序 + 续拍 ~2s）-> {burst_dir}")

            if burst_remaining > 0 and burst_dir is not None:
                if burst_remaining % 2 == 0:
                    _write_jpg(burst_dir / f"frame_{frame_idx:05d}.jpg", frame)
                burst_remaining -= 1
                if burst_remaining == 0:
                    cnt = len(list(burst_dir.glob("*.jpg")))
                    print(f"[BOOKMARK #{burst_count}] 本波连拍完成，共 {cnt} 张 -> {burst_dir}")

            if sample_every > 0 and frame_idx % sample_every == 0:
                thumb = _thumb_signature(frame)
                if _is_motion_frame(prev_thumb, thumb, min_diff=min_diff):
                    out_jpg = sampled_dir / f"frame_{frame_idx:05d}.jpg"
                    if len(saved_sampled) == saved_sampled.maxlen:
                        saved_sampled.popleft().unlink(missing_ok=True)
                    _write_jpg(out_jpg, frame)
                    saved_sampled.append(out_jpg)
                    prev_thumb = thumb
                    total_sampled += 1
                    if total_sampled == 1 or total_sampled % 10 == 0:
                        print(f"[AUTO] 已自动采集 {total_sampled} 张运动帧 -> {sampled_dir}")

            frame_idx += 1
            sleep_for = min_dt - (time.monotonic() - t0)
            if sleep_for > 0:
                time.sleep(sleep_for)
    finally:
        capture.close()
    print(f"[DONE] 采图完成：sampled={len(saved_sampled)} 张，F10 连拍={burst_count} 波，目录={session_dir}")
    return session_dir


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean zero-GPU MuMu dataset collector.")
    parser.add_argument("--game", default="bear-run", help="Dataset folder name under datasets/")
    parser.add_argument("--sample-every", type=int, default=10, help="Save 1 background frame every N grabs (0 to disable)")
    parser.add_argument("--fps", type=float, default=15.0)
    parser.add_argument("--min-diff", type=float, default=3.0, help="Min pixel diff for automatic sampled frames")
    parser.add_argument("--resnip", action="store_true", help="Manually snip region instead of auto-locking MuMu")
    args = parser.parse_args()
    record_mumu_dataset(
        game=args.game,
        sample_every=args.sample_every,
        fps_limit=args.fps,
        min_diff=args.min_diff,
        resnip=args.resnip,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
