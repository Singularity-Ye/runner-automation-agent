"""Windows AR launcher. Saved ROI starts directly; --resnip opens the selector."""

import argparse
import importlib
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
WEIGHTS_PATH = ROOT_DIR / "datasets/subway-surfers/runs/benchmark-real/weights/best.pt"


def configure_console():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def check_runtime(weights_path: Path = WEIGHTS_PATH) -> bool:
    problems = []
    if sys.platform != "win32":
        problems.append("AR Mask requires Windows.")
    for name in ("cv2", "mss", "pyautogui", "win32api", "tkinter", "ultralytics", "lap"):
        try:
            importlib.import_module(name)
        except (ImportError, OSError, RuntimeError) as exc:
            problems.append(f"{name}: {exc}")
    if not weights_path.is_file():
        problems.append(f"Model weights not found: {weights_path}")
    print(f"[INFO] Python: {sys.executable}")
    print(f"[INFO] Weights: {weights_path}")
    if problems:
        for problem in problems:
            print(f"[ERROR] {problem}", file=sys.stderr)
        print('[HINT] Install desktop dependencies: python -m pip install -e ".[desktop,tracking]"',
              file=sys.stderr)
        return False
    print("[OK] Desktop dependencies and model file are present.")
    return True


def run_ar_session(resnip: bool = False, auto_start_autopilot: bool = True, *,
                   initial_lane: int = 1, max_frames: int | None = None,
                   start_delay: float = 3.0, weights_path: Path = WEIGHTS_PATH):
    from runner_agent import (
        MssScreenCapture, RunnerDetector, PerspectiveMapper,
        SubwayDecisionEngine, KeyboardActionController, SubwayARMask,
    )

    while True:
        capture = None
        ar_mask = None
        re_snip = False
        try:
            print("[AR] 地铁跑酷战术目镜启动。F8 开关控制，F9 重新框选，ESC 退出。")
            saved_roi = MssScreenCapture.load_saved_roi()
            capture = (MssScreenCapture.visual_snip_selection()
                       if resnip or saved_roi is None else MssScreenCapture(region=saved_roi))
            region = capture.region
            print(f"[INFO] ROI: {region} (使用 --resnip 可重新框选)")
            detector = RunnerDetector(weights_path=weights_path, conf_threshold=0.22, imgsz=640, tracking=True)
            detector.warmup()
            mapper = PerspectiveMapper()
            engine = SubwayDecisionEngine(mapper=mapper, initial_lane=initial_lane)
            controller = KeyboardActionController(cooldown_seconds=0.20)
            names = detector.model.names
            class_names = set(names.values() if isinstance(names, dict) else names)
            if not class_names & engine.PLAYER_CLASSES:
                print("[WARN] 当前模型没有人物类别：车道按已派发指令估计，不能确认被障碍挡回。")
                print("[INFO] 请从指定车道启动；默认中道，可用 --initial-lane 修改。")
            if auto_start_autopilot and start_delay:
                print(f"[INFO] {start_delay:g} 秒后开启按键；请切回游戏并激活焦点。")
                time.sleep(start_delay)
            ar_mask = SubwayARMask(region=region, mapper=mapper)
            ar_mask.autopilot_enabled = auto_start_autopilot
            print(f"[OK] AR 已启动，自动控制: {'ON' if auto_start_autopilot else 'OFF'}")

            frame_count = 0
            fps_count = 0
            fps_start = time.monotonic()
            fps = 0.0
            while ar_mask.poll_hotkeys():
                if not auto_start_autopilot:
                    ar_mask.autopilot_enabled = False
                captured_at = time.monotonic()
                frame = capture.grab()
                entities, _ = detector.detect(frame)
                latency_ms = (time.monotonic() - captured_at) * 1000.0
                decision = engine.evaluate(entities, captured_at=captured_at, frame=frame)
                sent = controller.execute(decision.action) if ar_mask.autopilot_enabled else False
                engine.acknowledge(decision, sent)
                frame_count += 1
                fps_count += 1
                elapsed = time.monotonic() - fps_start
                if elapsed >= 0.5:
                    fps = fps_count / elapsed
                    fps_count = 0
                    fps_start = time.monotonic()
                ar_mask.render(entities, decision, fps=fps, latency_ms=latency_ms)
                if max_frames is not None and frame_count >= max_frames:
                    print(f"[OK] Completed {frame_count} frames; input enabled: {ar_mask.autopilot_enabled}")
                    break
            re_snip = ar_mask.resnip_requested
        finally:
            if ar_mask is not None:
                ar_mask.close()
            if capture is not None:
                capture.close()
        if not re_snip:
            print("[OK] AR 会话已关闭。")
            return
        resnip = True


def main(argv=None):
    configure_console()
    parser = argparse.ArgumentParser(description="Subway Surfers Tactical AR Mask")
    parser.add_argument("--resnip", action="store_true", help="Select a new screen ROI")
    parser.add_argument("--no-autopilot", action="store_true", help="Vision only; send no keys")
    parser.add_argument("--check-runtime", action="store_true", help="Check dependencies and weights, then exit")
    parser.add_argument("--initial-lane", choices=("left", "center", "right"), default="center")
    parser.add_argument("--max-frames", type=int, help="Exit after this many frames (diagnostics)")
    parser.add_argument("--start-delay", type=float, default=3.0, help="Seconds to focus the game before control")
    parser.add_argument("--weights", type=Path, default=WEIGHTS_PATH)
    args = parser.parse_args(argv)
    if args.max_frames is not None and args.max_frames < 1:
        parser.error("--max-frames must be positive")
    if args.start_delay < 0:
        parser.error("--start-delay cannot be negative")
    if not check_runtime(args.weights):
        return 1
    if args.check_runtime:
        return 0
    try:
        run_ar_session(
            resnip=args.resnip, auto_start_autopilot=not args.no_autopilot,
            initial_lane=("left", "center", "right").index(args.initial_lane),
            max_frames=args.max_frames, start_delay=args.start_delay, weights_path=args.weights)
    except KeyboardInterrupt:
        print("[INFO] Interrupted by user.")
        return 130
    except Exception as exc:
        print(f"[ERROR] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
