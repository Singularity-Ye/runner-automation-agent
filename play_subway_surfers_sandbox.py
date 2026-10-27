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
import argparse
import json
import cv2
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
    DecisionResult,
)
from runner_agent.ui.window_layout import desktop_work_area, split_work_area

WEIGHTS_PATH = Path(__file__).resolve().parent / "datasets" / "subway-surfers" / "runs" / "benchmark-real" / "weights" / "best.pt"

def main(argv=None):
    parser = argparse.ArgumentParser(description='Independent game and AI observer windows')
    parser.add_argument('--observe',action='store_true',help='Start without automatic inputs')
    parser.add_argument('--max-frames',type=int,default=0,help='Exit after N displayed frames (0: unlimited)')
    args = parser.parse_args(argv)
    area, scale = desktop_work_area()
    ai_bounds, game_bounds = split_work_area(area)
    autopilot = not args.observe
    print("=" * 68)
    print(" 🚀 地铁跑酷 AI 自动游玩灵傀 (Playwright 独立沙盒自治版)")
    print("=" * 68)
    print("[*] 特性说明：")
    print("  1. 专属独立浏览器窗口，直接提取 Canvas 画布，无需拉框与对齐！")
    print("  2. 独立游戏控制接口派发动作，不占用物理键盘与鼠标。")
    print("  3. 运行期间您可以自由打字、写代码、看视频，AI 在沙盒内自主狂飙！\n")

    print(f"[*] 正在加载训练权重: {WEIGHTS_PATH}")
    detector = RunnerDetector(weights_path=WEIGHTS_PATH, conf_threshold=0.22, imgsz=640, tracking=True)
    detector.warmup()
    print("[+] YOLO11n 跑酷感知模型加载成功！")

    mapper = PerspectiveMapper()
    decision_engine = SubwayDecisionEngine(mapper=mapper)
    hud = RunnerHUD(window_bounds=ai_bounds)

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
        session.place_window(game_bounds.browser_bounds(scale))
        print("\n[*] 正在激活游戏初始焦点...")
        session.trigger_game_start()
        print("[*] 左侧 AI 观察 / 右侧游戏原画；空格切换托管，Q/Esc 退出。")
        previous_phase = None
        frames = 0
        inference_frames = 0
        evidence_dir = Path("artifacts/live-view") / time.strftime("%Y%m%d-%H%M%S")
        evidence_dir.mkdir(parents=True, exist_ok=True)
        log = (evidence_dir / "frames.jsonl").open("w", encoding="utf-8")

        while True:
            # 1. Grab raw game frame directly from canvas
            captured_at = time.monotonic()
            before = session.read_game_status()
            frame = session.grab()
            if frame is None or frame.size == 0:
                continue

            if before['phase']=='running' and previous_phase!='running':
                decision_engine.reset(before.get('observed_lane') if before.get('observed_lane') is not None else 1)
                detector.reset_tracking()
            if before['phase'] in {'running','collision'}:
                entities, raw_result = detector.detect(frame)
                inference_frames += 1
            else:
                entities, raw_result = [], None
            status = session.read_game_status()

            # 3. Decision (3D perspective threat scoring)
            if status['phase']=='running':
                session._require_normal_mode(status)
                decision = decision_engine.evaluate(entities, captured_at=captured_at, frame=frame,
                                                observed_lane=status.get("observed_lane"),
                                                observed_grounded=status.get("observed_grounded"),
                                                road_projection=session.last_road_projection,
                                                observed_height=status.get("hero_y"),
                                                observed_jumping=status.get("jumping"))
            else:
                lane = status.get('observed_lane')
                lane = decision_engine.current_lane if lane is None else lane
                decision = DecisionResult('NOOP',f"{status['phase']}：控制已停止，可在右侧重新开跑",
                                          lane,list(decision_engine.smooth_threats),source_lane=lane)

            # 4. Action (Virtual DOM keystroke dispatch)
            sent = session.send_action(decision.action) if autopilot and status['phase']=='running' else False
            decision_engine.acknowledge(decision, sent)
            if autopilot and decision.action != "NOOP" and not sent:
                decision.reason += f" [未派发: {session.last_action_error}]"

            # 5. Visual Telemetry Overlay
            annotated_frame = raw_result.plot() if raw_result is not None else frame
            hud_frame = hud.render(annotated_frame, decision, mapper=mapper,runtime=status,
                                   latency_ms=(time.monotonic()-captured_at)*1000,autopilot=autopilot,
                                   telemetry={"inferred": raw_result is not None,
                                              "inference_frames": inference_frames,"target_count": len(entities)})

            log.write(json.dumps({"frame": frames, "captured_at": captured_at, "latency_ms": (time.monotonic()-captured_at)*1000, "inference_frames": inference_frames,
                                  "targets": [{"name": e.name, "confidence": e.confidence, "box": e.box, "track_id": e.track_id} for e in entities],
                                  "status": status, "action": decision.action, "sent": sent,
                                  "reason": decision.reason},ensure_ascii=False)+"\n")
            log.flush()
            if frames == 0 or (status['phase'] != previous_phase):
                cv2.imwrite(str(evidence_dir / f"frame-{frames}-{status['phase']}.jpg"),hud_frame)
            if frames % 30 == 0:
                print(f"[YOLO #{inference_frames}] {status['phase']} targets={len(entities)} action={decision.action} sent={sent}",flush=True)
            if not hud.show(hud_frame):
                break
            if hud.toggle_requested:
                autopilot = not autopilot
                hud.toggle_requested = False
                decision_engine.reset(status.get('observed_lane') if status.get('observed_lane') is not None else 1)
            previous_phase = status['phase']
            frames += 1
            if args.max_frames and frames >= args.max_frames:
                break
            if status['phase'] not in {'running','collision'}:
                time.sleep(.03)
    finally:
        if "log" in locals():
            log.close()
        hud.close()
        session.close()
        print("\n[+] 沙盒会话已安全关闭，感谢仙尊使用！")

if __name__ == "__main__":
    main()
