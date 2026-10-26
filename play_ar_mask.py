"""
Subway Surfers Tactical AR Mask (战术目镜透视系统)
======================================================
Architecture:
  MssScreenCapture (Exclusion) -> RunnerDetector (640px) -> SubwayDecisionEngine -> KeyboardActionController -> SubwayARMask
"""

import argparse
import os
import sys
import time
from pathlib import Path

# Ensure src is in sys.path
SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runner_agent import (
    MssScreenCapture,
    RunnerDetector,
    PerspectiveMapper,
    SubwayDecisionEngine,
    KeyboardActionController,
    SubwayARMask,
)

WEIGHTS_PATH = Path(__file__).resolve().parent / "datasets" / "subway-surfers" / "runs" / "benchmark-real" / "weights" / "best.pt"

def run_ar_session(resnip: bool = False, auto_start_autopilot: bool = True):
    print("=" * 65)
    print(" 🕶️ 地铁跑酷 · 战术目镜 AR 覆盖透视系统 (AR HUD Mask v1.0)")
    print("=" * 65)

    saved_roi = MssScreenCapture.load_saved_roi()
    if resnip or saved_roi is None:
        capture = MssScreenCapture.visual_snip_selection()
    else:
        print(f"\n[+] 检测到已保存的框选区域: Left={saved_roi['left']}, Top={saved_roi['top']}, Width={saved_roi['width']}, Height={saved_roi['height']}")
        print("    [0] 沿用此区域启动 AR 目镜覆盖 (默认)")
        print("    [1] 重新拖拽拉框定位")
        choice = input("    请选择 (按回车直接使用 0): ").strip()
        if choice == "1":
            capture = MssScreenCapture.visual_snip_selection()
        else:
            capture = MssScreenCapture(region=saved_roi)

    region = capture.region
    print(f"\n[+] 目标画面已锚定: Left={region['left']}, Top={region['top']}, Width={region['width']}, Height={region['height']}")
    print(f"[*] 正在载入 YOLO 感知模型 (640px 工业精度): {WEIGHTS_PATH.name} ...")

    detector = RunnerDetector(weights_path=WEIGHTS_PATH, conf_threshold=0.22, imgsz=640)
    mapper = PerspectiveMapper()
    decision_engine = SubwayDecisionEngine(mapper=mapper)
    controller = KeyboardActionController(cooldown_seconds=0.20)

    print("[*] 正在装配透明战术目镜 (Topmost Layered AR Visor)...")
    ar_mask = SubwayARMask(region=region, mapper=mapper)
    ar_mask.autopilot_enabled = auto_start_autopilot

    print("\n" + "=" * 65)
    print(" [✓] 战术目镜已吸附并精确覆盖在游戏画面上方！")
    print("     - 背景 100% 透明，完全不遮挡原生 Edge 游戏画质")
    print("     - 鼠标点击穿透：可自由点击游戏内 RESUME、设置或菜单")
    print("     - [F8]  开关 AI 自动代练 (当前: 开)")
    print("     - [F9]  重新框选识别区域")
    print("     - [ESC] 安全退出目镜")
    print("=" * 65 + "\n")

    frame_count = 0
    t_start = time.time()
    fps = 0.0

    try:
        while True:
            t0 = time.time()

            # 1. Hotkey check
            if not ar_mask.poll_hotkeys():
                break

            # 2. Screen Capture (MSS excludes AR Mask window automatically)
            frame = capture.grab()

            # 3. Perception (YOLO11n-640)
            entities, _ = detector.detect(frame)
            latency_ms = (time.time() - t0) * 1000.0

            # 4. Decision (Subway Engine)
            decision = decision_engine.evaluate(entities)

            # 5. Action Injection (if autopilot enabled)
            if ar_mask.autopilot_enabled:
                controller.execute(decision.action)

            # 6. FPS Calculation
            frame_count += 1
            elapsed = time.time() - t_start
            if elapsed >= 0.5:
                fps = frame_count / elapsed
                frame_count = 0
                t_start = time.time()

            # 7. Render AR Mask HUD
            ar_mask.render(entities, decision, fps=fps, latency_ms=latency_ms)

    finally:
        re_snip = ar_mask.resnip_requested
        ar_mask.close()
        capture.close()
        if re_snip:
            print("\n[*] 正在重新启动框选器...")
            return run_ar_session(resnip=True, auto_start_autopilot=auto_start_autopilot)
        print("\n[+] 战术目镜已安全退出。祝仙尊仙福永享，道业大成！")

def main():
    parser = argparse.ArgumentParser(description="Subway Surfers Tactical AR Mask")
    parser.add_argument("--resnip", action="store_true", help="Force interactive screen snip selection")
    parser.add_argument("--no-autopilot", action="store_true", help="Start in pure vision assist mode (no keyboard actions)")
    args = parser.parse_args()

    run_ar_session(resnip=args.resnip, auto_start_autopilot=not args.no_autopilot)

if __name__ == "__main__":
    main()
