"""
Subway Surfers Autonomous AI Driver - Live Cast Web Stream Edition
==================================================================
Runs Subway Surfers inside a dedicated Chromium browser sandbox while
broadcasting the processed frames to a local web live-room:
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
    print("  1. AI 在专属后台沙盒中运行，实际处理帧率以本机实测为准。")
    print("  2. 本地 Web 直播服务已启动，您可以在浏览器或手机中实时观看 AI 第一人称视界！")
    print("  3. 投屏地址: http://127.0.0.1:18765\n")

    # 1. Start Live Stream Broadcaster
    streamer = LiveStreamBroadcaster(host="127.0.0.1", port=18765)
    streamer.start()

    # 2. Init AI Perception & Decision Pipeline
    print(f"[*] 正在加载训练权重: {WEIGHTS_PATH}")
    detector = RunnerDetector(weights_path=WEIGHTS_PATH, conf_threshold=0.22, imgsz=640, tracking=True)
    detector.warmup()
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
        print("\n[*] ====== 🔴 AI 直播投屏已开启！======")
        print(" -> 请打开浏览器访问: http://127.0.0.1:18765 观看实时画面！")
        print(" -> 按 Q 键退出投屏会话。\n")

        while True:
            # 1. Grab raw game frame via sub-10ms WebGL toDataURL
            captured_at = time.monotonic()
            frame = session.grab()
            if frame is None or frame.size == 0:
                continue

            # 2. Perception (YOLO detection)
            entities, raw_result = detector.detect(frame)
            status = session.read_game_status()
            if status['phase'] != 'running':
                print(f"[!] 跑局中断: {status['phase']}")
                break
            session._require_normal_mode(status)

            # 3. Decision (3D perspective threat scoring)
            decision = decision_engine.evaluate(entities, captured_at=captured_at, frame=frame,
                observed_lane=status.get('observed_lane'),
                observed_grounded=status.get('observed_grounded'),
                road_projection=session.last_road_projection,
                observed_height=status.get('hero_y'), observed_jumping=status.get('jumping'))

            # 4. Action (Virtual DOM keystroke dispatch)
            sent = session.send_action(decision.action)
            decision_engine.acknowledge(decision, sent)
            if decision.action != "NOOP" and not sent:
                decision.reason += f" [未派发: {session.last_action_error}]"

            # 5. Visual Telemetry Overlay
            annotated_frame = raw_result.plot()
            if hud:
                hud_frame = hud.render(annotated_frame, decision, mapper=mapper)
            else:
                hud_frame = annotated_frame

            # 6. Broadcast each processed frame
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
