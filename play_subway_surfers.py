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

    print("\n请选择游戏截屏捕获模式：")
    print(" [1] 浏览器全屏模式 (极力推荐)：在 Poki 页面右下角点击全屏 [ ]，按 1 自动锁定中央垂直画幅")
    print(" [2] 窗口居中捕获模式：直接在未全屏的普通网页窗口中运行")
    print(" [3] 鼠标自定义区域：手动移动鼠标划定游戏四角")

    choice = input("请输入选项 (默认 1): ").strip() or "1"
    mode_map = {"1": "fullscreen", "2": "windowed", "3": "interactive"}
    capture_mode = mode_map.get(choice, "fullscreen")

    capture = MssScreenCapture.create_subway_surfers_preset(mode=capture_mode)
    print(f"\n[+] 截图监控区域已锚定: Left={capture.region['left']}, Top={capture.region['top']}, Width={capture.width}, Height={capture.height}")

    print(f"[*] 正在加载训练权重: {WEIGHTS_PATH}")
    detector = RunnerDetector(weights_path=WEIGHTS_PATH, conf_threshold=0.22, imgsz=480)
    print("[+] YOLO11n 跑酷感知模型加载成功！")

    mapper = PerspectiveMapper()
    decision_engine = SubwayDecisionEngine(mapper=mapper)
    controller = KeyboardActionController(cooldown_seconds=0.20)
    hud = RunnerHUD(
        screen_w=capture.screen_w,
        screen_h=capture.screen_h,
        auto_dock="right",
        topmost=True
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
            frame = capture.grab()

            # 2. Perception (YOLO detection)
            entities, raw_result = detector.detect(frame)

            # 3. Decision (3D Perspective threat scoring & lane choice)
            decision = decision_engine.evaluate(entities)

            # 4. Action (Debounced physical keyboard stroke)
            controller.execute(decision.action)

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
