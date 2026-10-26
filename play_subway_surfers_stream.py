"""
Subway Surfers Autonomous AI Driver - Live Cast Web Stream Edition
==================================================================
Runs Subway Surfers inside a dedicated Chromium browser sandbox while
broadcasting a real-time 30-45 FPS video stream to a local web live-room:
  http://127.0.0.1:18765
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
    LiveStreamBroadcaster,
)

WEIGHTS_PATH = Path(__file__).resolve().parent / "datasets" / "subway-surfers" / "runs" / "benchmark-real" / "weights" / "best.pt"

def main():
    print("=" * 70)
    print(" 🔴 地铁跑酷 AI 自动驾驶 · 实时投屏直播系统 (Live Stream Edition)")
    print("=" * 70)
    print("[*] 特性说明：")
    print("  1. AI 在专属后台沙盒中高速自治运转 (30-45 FPS)，绝不抢占您的真实键鼠！")
    print("  2. 本地 Web 直播服务已启动，您可以在浏览器或手机中实时观看 AI 第一人称视界！")
    print("  3. 投屏地址: http://127.0.0.1:18765\n")

    # 1. Start Live Stream Broadcaster
    streamer = LiveStreamBroadcaster(host="127.0.0.1", port=18765)
    streamer.start()

    # 2. Init AI Perception & Decision Pipeline
    print(f"[*] 正在加载训练权重: {WEIGHTS_PATH}")
    detector = RunnerDetector(weights_path=WEIGHTS_PATH, conf_threshold=0.22, imgsz=480)
    print("[+] YOLO11n 跑酷感知模型加载成功！")

    show_window = "--no-window" not in sys.argv

    mapper = PerspectiveMapper()
    decision_engine = SubwayDecisionEngine(mapper=mapper)
    hud = RunnerHUD(preview_width=460)

    # 3. Launch dedicated sandbox
    session = PlaywrightBrowserSession(
        url="https://poki.com/en/g/subway-surfers",
        headless=False,
        window_width=920,
        window_height=860,
        cooldown_seconds=0.18
    )

    try:
        session.start()
        print("\n[*] 正在激活游戏初始焦点...")
        session.trigger_game_start()
        time.sleep(1.0)
        print("\n[*] ====== 🔴 AI 直播投屏已开启！======")
        print(" -> 请打开浏览器访问: http://127.0.0.1:18765 观看实时画面！")
        print(" -> 按 Q 键退出投屏会话。\n")

        empty_streak = 0
        while True:
            # 1. Grab raw game frame via sub-10ms WebGL toDataURL
            frame = session.grab()
            if frame is None or frame.size == 0:
                continue

            # 2. Perception (YOLO detection)
            entities, raw_result = detector.detect(frame)

            # Auto-restart if game over (no obstacles on screen for >2.5s)
            if len(entities) == 0:
                empty_streak += 1
                if empty_streak > 100:
                    session.trigger_game_start()
                    empty_streak = 0
            else:
                empty_streak = 0

            # 3. Decision (3D perspective threat scoring)
            decision = decision_engine.evaluate(entities)

            # 4. Action (Virtual DOM keystroke dispatch)
            session.send_action(decision.action)

            # 5. Visual Telemetry Overlay
            annotated_frame = raw_result.plot()
            if hud:
                hud_frame = hud.render(annotated_frame, decision, mapper=mapper)
            else:
                hud_frame = annotated_frame

            # 6. Broadcast to Web Live Stream (30-45 FPS)
            streamer.update_frame(hud_frame, quality=75)

            # 7. Local OpenCV Window (if enabled)
            if show_window and hud:
                try:
                    if not hud.show(hud_frame):
                        break
                except Exception:
                    pass
            else:
                time.sleep(0.005)
    finally:
        if hud:
            hud.close()
        session.close()
        streamer.stop()
        print("\n[+] 投屏直播会话已安全退出，服务已关闭。")

if __name__ == "__main__":
    main()
