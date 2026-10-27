"""
Subway Surfers Autonomous AI Driver - Sandboxed Playwright Edition
=================================================================
Runs Subway Surfers inside a dedicated Chromium browser sandbox:
- Direct WebGL Canvas extraction (zero desktop coordinate clipping)
- Virtual DOM keyboard events (zero physical keyboard/mouse hijacking)
- Real-time YOLO HUD overlay with 3D perspective & multi-lane threat scoring
"""

import sys
import time
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runner_agent import (
    PlaywrightBrowserSession,
    RunnerDetector,
    PerspectiveMapper,
    SubwayDecisionEngine,
    RunnerHUD,
)

WEIGHTS_PATH = Path(__file__).resolve().parent / "datasets" / "subway-surfers" / "runs" / "benchmark-real" / "weights" / "best.pt"

def main():
    print("=" * 68)
    print(" 🚀 地铁跑酷 AI 自动游玩灵傀 (Playwright 独立沙盒自治版)")
    print("=" * 68)
    print("[*] 特性说明：")
    print("  1. 专属独立浏览器窗口，直接提取 Canvas 画布，无需拉框与对齐！")
    print("  2. 虚拟 DOM 事件派发按键，绝对不占用您的物理键盘与鼠标！")
    print("  3. 运行期间您可以自由打字、写代码、看视频，AI 在沙盒内自主狂飙！\n")

    print(f"[*] 正在加载训练权重: {WEIGHTS_PATH}")
    detector = RunnerDetector(weights_path=WEIGHTS_PATH, conf_threshold=0.22, imgsz=640)
    detector.warmup()
    print("[+] YOLO11n 跑酷感知模型加载成功！")

    mapper = PerspectiveMapper()
    decision_engine = SubwayDecisionEngine(mapper=mapper)
    hud = RunnerHUD(preview_width=440)

    # Launch Playwright dedicated sandbox
    session = PlaywrightBrowserSession(
        url="https://poki.com/en/g/subway-surfers",
        headless=False,
        window_width=920,
        window_height=860,
        cooldown_seconds=0.20
    )

    try:
        session.start()
        print("\n[*] 正在激活游戏初始焦点...")
        session.trigger_game_start()
        print("[*] ====== AI 自动化沙盒托管已启动 (按 Q 键退出监控 HUD) ======")

        while True:
            # 1. Grab raw game frame directly from canvas
            captured_at = time.monotonic()
            frame = session.grab()
            if frame is None or frame.size == 0:
                continue

            # 2. Perception (YOLO detection)
            entities, raw_result = detector.detect(frame)
            status = session.read_game_status()
            if status["phase"] != "running":
                print(f"[!] 跑局中断: {status['phase']}")
                break
            session._require_normal_mode(status)

            # 3. Decision (3D perspective threat scoring)
            decision = decision_engine.evaluate(entities, captured_at=captured_at, frame=frame,
                                                observed_lane=status.get("observed_lane"),
                                                observed_grounded=status.get("observed_grounded"),
                                                road_projection=session.last_road_projection,
                                                observed_height=status.get("hero_y"),
                                                observed_jumping=status.get("jumping"))

            # 4. Action (Virtual DOM keystroke dispatch)
            sent = session.send_action(decision.action)
            decision_engine.acknowledge(decision, sent)
            if decision.action != "NOOP" and not sent:
                decision.reason += f" [未派发: {session.last_action_error}]"

            # 5. Visual Telemetry Overlay
            annotated_frame = raw_result.plot()
            hud_frame = hud.render(annotated_frame, decision, mapper=mapper)

            if not hud.show(hud_frame):
                break
    finally:
        hud.close()
        session.close()
        print("\n[+] 沙盒会话已安全关闭，感谢仙尊使用！")

if __name__ == "__main__":
    main()
