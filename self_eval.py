"""
Autonomous Evaluation and Incident Blackbox Recorder (self_eval.py)
===================================================================
Runs an autonomous test flight in the Playwright sandbox without human intervention:
1. Boots dedicated browser and starts Subway Surfers.
2. Tracks every frame, YOLO detection, decision rationale, and threat scores.
3. Automatically snapshots critical close-call / high-danger moments.
4. Generates an automated diagnostic flight report.
"""

import sys
import time
import json
from pathlib import Path
import cv2
import numpy as np

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runner_agent import (
    PlaywrightBrowserSession,
    RunnerDetector,
    PerspectiveMapper,
    SubwayDecisionEngine,
)

WEIGHTS_PATH = Path(__file__).resolve().parent / "datasets" / "subway-surfers" / "runs" / "benchmark-real" / "weights" / "best.pt"
OUTPUT_DIR = Path(__file__).resolve().parent / "artifacts" / "self-eval"

def run_autonomous_flight(duration_seconds: int = 50):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    print("=" * 70)
    print(f" 🛸 开始自主无人值守长程飞行巡检 (Autonomous Endurance Test: {duration_seconds}s)")
    print("=" * 70)

    detector = RunnerDetector(weights_path=WEIGHTS_PATH, conf_threshold=0.22, imgsz=640)
    mapper = PerspectiveMapper()
    decision_engine = SubwayDecisionEngine(mapper=mapper)

    session = PlaywrightBrowserSession(
        url="https://poki.com/en/g/subway-surfers",
        headless=False,
        window_width=920,
        window_height=860,
        cooldown_seconds=0.20
    )

    flight_log = {
        "start_time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "target_duration": duration_seconds,
        "total_frames": 0,
        "action_counts": {"NOOP": 0, "UP": 0, "DOWN": 0, "LEFT": 0, "RIGHT": 0},
        "decision_counts": {"NOOP": 0, "UP": 0, "DOWN": 0, "LEFT": 0, "RIGHT": 0},
        "frames": [],
        "critical_incidents": [],
        "elapsed_seconds": 0.0,
        "survival_time": None,
        "is_game_over": None,
        "game_over_detection": "not_implemented"
    }

    critical_snapshots_saved = 0
    last_progress_log = 0.0
    last_entities_count = 0
    empty_entities_streak = 0
    raw_result = None

    try:
        session.start()
        print("[*] 正在向游戏 Canvas 注入开跑指令 (Space)...")
        session.trigger_game_start()
        time.sleep(1.2)

        start_t = time.monotonic()
        print(f"[*] 巡检开始！目标时长: {duration_seconds}s ...\n")

        frame_idx = 0
        while True:
            now = time.monotonic()
            elapsed = now - start_t
            if elapsed >= duration_seconds:
                print(f"\n[+] 达到预定巡检时长 ({duration_seconds}s)，安全收刀！")
                break

            captured_at = time.monotonic()
            frame = session.grab()
            if frame is None or frame.size == 0:
                continue

            frame_idx += 1
            entities, raw_result = detector.detect(frame)
            decision = decision_engine.evaluate(entities, captured_at=captured_at)

            # Record action
            act = decision.action
            flight_log["decision_counts"][act] += 1
            sent = session.send_action(act)
            decision_engine.acknowledge(decision, sent)
            if sent:
                flight_log["action_counts"][act] += 1

            # Telemetry record
            max_threat = max(decision.lane_threats) if decision.lane_threats else 0.0
            record = {
                "frame": frame_idx,
                "elapsed": round(elapsed, 2),
                "action": act,
                "dispatched": sent,
                "dispatch_error": session.last_action_error,
                "reason": decision.reason,
                "target_lane": decision.target_lane,
                "threats": [round(x, 2) for x in decision.lane_threats],
                "obstacles": [e.name for e in entities]
            }
            flight_log["frames"].append(record)

            # Periodic progress logging
            if now - last_progress_log >= 5.0:
                print(f"  -> [进度] {elapsed:.1f}s / {duration_seconds}s | 帧数: {frame_idx} | 当前决策: {act} ({decision.reason})")
                last_progress_log = now

            # High-danger / critical incident capture (threat > 0.60 or active evasion)
            if max_threat > 0.60 and act != "NOOP" and critical_snapshots_saved < 5:
                critical_snapshots_saved += 1
                annotated = raw_result.plot()
                # Telemetry banner
                cv2.putText(annotated, f"INCIDENT #{critical_snapshots_saved}: {act} | {decision.reason}",
                            (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 255, 255), 2)
                cv2.putText(annotated, f"Threats: L:{record['threats'][0]} C:{record['threats'][1]} R:{record['threats'][2]}",
                            (10, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (200, 240, 255), 1)

                snap_path = OUTPUT_DIR / f"self_eval_critical_{critical_snapshots_saved}.jpg"
                cv2.imwrite(str(snap_path), annotated)
                flight_log["critical_incidents"].append({
                    "id": critical_snapshots_saved,
                    "frame": frame_idx,
                    "elapsed": round(elapsed, 2),
                    "action": act,
                    "reason": decision.reason,
                    "threats": record["threats"],
                    "snapshot": snap_path.name
                })
                print(f"  [!] 捕捉到关键避障事件 #{critical_snapshots_saved} (第 {elapsed:.1f}s): {act} - {decision.reason}")

        flight_log["elapsed_seconds"] = round(time.monotonic() - start_t, 2)
        flight_log["total_frames"] = frame_idx
        flight_log["fps"] = round(frame_idx / max(1, flight_log["elapsed_seconds"]), 1)

        # Save final frame snapshot
        if raw_result is not None:
            final_frame = raw_result.plot()
            final_path = OUTPUT_DIR / "self_eval_final_frame.jpg"
            cv2.imwrite(str(final_path), final_frame)
            flight_log["final_snapshot"] = final_path.name

    finally:
        session.close()

    # Save diagnostic JSON
    report_path = OUTPUT_DIR / "self_eval_report.json"
    report_path.write_text(json.dumps(flight_log, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[+] 自检长程飞行报告已生成: {report_path}")
    print(f"    - 总观测时长: {flight_log['elapsed_seconds']} 秒 (未实现死亡检测，不推断存活时长)")
    print(f"    - 总处理帧数: {flight_log['total_frames']} 帧 (平均 {flight_log.get('fps', 0)} FPS)")
    print(f"    - 动作分布统计: {flight_log['action_counts']}")
    print(f"    - 记录关键避障切片: {len(flight_log['critical_incidents'])} 处")
    return flight_log

if __name__ == "__main__":
    dur = 45
    if len(sys.argv) > 1:
        try:
            dur = int(sys.argv[1])
        except ValueError:
            pass
    run_autonomous_flight(duration_seconds=dur)
