"""
Subway Surfers Autonomous AI Driver (v3 - Clean Modular Pipeline)
================================================================
Architecture:
  MssScreenCapture -> RunnerDetector -> SubwayDecisionEngine -> KeyboardActionController -> RunnerHUD
"""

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
    RunnerHUD,
)

WEIGHTS_PATH = Path(__file__).resolve().parent / "datasets" / "subway-surfers" / "runs" / "benchmark-real" / "weights" / "best.pt"

def main():
    print("=" * 65)
    print(" 🚀 地铁跑酷 AI 自动游玩灵傀 (模块化透视避障架构 v3.0)")
    print("=" * 65)

    saved_roi = MssScreenCapture.load_saved_roi()
    print("\n请选择游戏画面捕获方式：")
    if saved_roi is not None:
        print(f" [0] 沿用上次保存的框选区域 (Left={saved_roi['left']}, Top={saved_roi['top']}, W={saved_roi['width']}, H={saved_roi['height']}) [推荐]")
    print(" [1] 鼠标拖拽截图框选 (像微信截图一样按住左键拉框，空格/回车确认) [极力推荐-完美适配当前网页]")
    print(" [2] Poki 原生全屏模式 (需在网页内点击画面右下角的四角全屏 [ ] 按钮)")
    print(" [3] 普通网页居中预设画幅")

    default_choice = "0" if saved_roi else "1"
    choice = input(f"请输入选项 (默认 {default_choice}): ").strip() or default_choice

    if choice == "0" and saved_roi is not None:
        capture = MssScreenCapture(region=saved_roi)
        print(f"[+] 已直接载入历史框选区域: {saved_roi}")
    elif choice == "1":
        capture = MssScreenCapture.visual_snip_selection()
    elif choice == "2":
        capture = MssScreenCapture.create_subway_surfers_preset(mode="fullscreen")
    else:
        capture = MssScreenCapture.create_subway_surfers_preset(mode="windowed")

    print(f"\n[+] 截图监控区域已锚定: Left={capture.region['left']}, Top={capture.region['top']}, Width={capture.width}, Height={capture.height}")

    print(f"[*] 正在加载训练权重: {WEIGHTS_PATH}")
    detector = RunnerDetector(weights_path=WEIGHTS_PATH, conf_threshold=0.22, imgsz=640, tracking=True)
    detector.warmup()
    print("[+] YOLO11n 跑酷感知模型加载成功！")

    mapper = PerspectiveMapper()
    decision_engine = SubwayDecisionEngine(mapper=mapper)
    controller = KeyboardActionController(cooldown_seconds=0.20)
    hud = RunnerHUD(
        screen_w=capture.screen_w,
        screen_h=capture.screen_h,
        preview_width=460
    )
    print("[+] 实时目标检测与 AI 遥测视界已开启【强制置顶悬浮】并自动停靠在屏幕右侧空白区！")

    print("\n[!] 倒计时 3 秒启动！请切换回浏览器地铁跑酷窗口，并点击一下画面激活按键...")
    for i in range(3, 0, -1):
        print(f"    >>> {i} ...")
        time.sleep(1)

    print("\n[*] ====== AI 自动化托管已启动 (按 Q 键退出监控 HUD) ======")

    try:
        while True:
            # 1. Capture screen
            captured_at = time.monotonic()
            frame = capture.grab()

            # 2. Perception (YOLO detection)
            entities, raw_result = detector.detect(frame)

            # 3. Decision (3D Perspective threat scoring & lane choice)
            decision = decision_engine.evaluate(entities, captured_at=captured_at, frame=frame)

            # 4. Action (Debounced physical keyboard stroke)
            sent = controller.execute(decision.action)
            decision_engine.acknowledge(decision, sent)

            # 5. Telemetry & HUD Visualization
            annotated_frame = raw_result.plot()
            hud_frame = hud.render(annotated_frame, decision, mapper=mapper)

            if not hud.show(hud_frame):
                break
    finally:
        hud.close()
        capture.close()
        print("\n[+] AI 游玩会话已安全退出。")

if __name__ == "__main__":
    main()
