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

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runner_agent import (
    PlaywrightBrowserSession,
    RunnerDetector,
    PerspectiveMapper,
    SubwayDecisionEngine,
    DecisionConfig,
)

ROOT_DIR = Path(__file__).resolve().parent
GPU_ONNX_WEIGHTS = ROOT_DIR / "datasets" / "subway-surfers" / "runs" / "gpu-finetune-50e-w0-20261027" / "weights" / "best.onnx"
GPU_PT_WEIGHTS = ROOT_DIR / "datasets" / "subway-surfers" / "runs" / "gpu-finetune-50e-w0-20261027" / "weights" / "best.pt"
BENCHMARK_WEIGHTS = ROOT_DIR / "datasets" / "subway-surfers" / "runs" / "benchmark-real" / "weights" / "best.pt"
WEIGHTS_PATH = GPU_ONNX_WEIGHTS if GPU_ONNX_WEIGHTS.is_file() else (GPU_PT_WEIGHTS if GPU_PT_WEIGHTS.is_file() else BENCHMARK_WEIGHTS)
COIN_WEIGHTS_PATH = ROOT_DIR / "datasets" / "subway-surfers-coin-hero" / "runs" / "coin-hero-45e" / "weights" / "best.pt"
OUTPUT_DIR = ROOT_DIR / "artifacts" / "self-eval"


def _draw_aux_entities(image, entities):
    for ent in entities:
        if ent.is_coin or ent.is_player:
            x1, y1, x2, y2 = ent.box
            color = (0, 215, 255) if ent.is_coin else (80, 220, 80)
            cv2.rectangle(image, (x1, y1), (x2, y2), color, 2)
            cv2.putText(image, f"{ent.name} {ent.confidence:.2f}",
                        (x1, max(12, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)
    return image

def invalid_run_reason(status, previous_z=None):
    """A tutorial rewind is not survival, even if onGameover never fires."""
    if status.get("tutorial_enabled") is not False or status.get("tutorial_completed") is not True:
        return "tutorial_or_unverified_mode"
    z = status.get("hero_z")
    if status.get("phase") == "running" and z is not None and previous_z is not None and z > previous_z + 1.0:
        return "distance_rewind"
    return None

def run_autonomous_flight(duration_seconds: int = 50, *, weights_path: Path = WEIGHTS_PATH,
                          coin_weights_path: Path | None = COIN_WEIGHTS_PATH if COIN_WEIGHTS_PATH.is_file() else None):
    output_dir = OUTPUT_DIR / time.strftime("%Y%m%d-%H%M%S")
    output_dir.mkdir(parents=True, exist_ok=True)
    print("=" * 70)
    print(f" 🛸 开始自主无人值守长程飞行巡检 (Autonomous Endurance Test: {duration_seconds}s)")
    print("=" * 70)

    aux_weights = coin_weights_path if (coin_weights_path is not None and Path(coin_weights_path).is_file()) else None
    imgsz = (384, 640) if Path(weights_path).suffix == ".onnx" else 640
    print(f"[*] 主权重: {weights_path}")
    if aux_weights is not None:
        print(f"[*] 辅助金币/人物权重: {aux_weights}")
    detector = RunnerDetector(weights_path=weights_path, conf_threshold=0.22, imgsz=imgsz, tracking=True,
                              aux_weights_path=aux_weights)
    print("[*] 开跑前预热模型...")
    detector.warmup()
    mapper = PerspectiveMapper()
    decision_engine = SubwayDecisionEngine(
        mapper=mapper,
        config=DecisionConfig(coin_chase_enabled=aux_weights is not None),
    )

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
        "game_over_detection": "engine_signal",
        "normal_mode_verified": False,
        "end_reason": "unknown"
    }

    critical_snapshots_saved = 0
    last_sample_time = -1.0
    last_progress_log = 0.0
    raw_result = None
    previous_z = None

    try:
        session.start()
        print("[*] 正在明确开跑并等待 Running 状态...")
        session.trigger_game_start()
        flight_log["initial_runtime"] = session.read_game_status()

        start_t = time.monotonic()
        print(f"[*] 巡检开始！目标时长: {duration_seconds}s ...\n")

        frame_idx = 0
        while True:
            now = time.monotonic()
            elapsed = now - start_t
            if elapsed >= duration_seconds:
                flight_log["end_reason"] = "duration"
                print(f"\n[+] 达到预定巡检时长 ({duration_seconds}s)，安全收刀！")
                break

            status = session.read_game_status()
            if status["phase"] != "running":
                flight_log["end_reason"] = status["phase"]
                print(f"[!] 跑局已中断: {status}")
                break

            captured_at = time.monotonic()
            frame = session.grab()
            if frame is None or frame.size == 0:
                continue

            frame_idx += 1
            entities, raw_result = detector.detect(frame)
            status = session.read_game_status()
            if status["phase"] != "running":
                flight_log["end_reason"] = status["phase"]
                print(f"[!] 推理期间跑局已中断: {status}")
                break
            invalid = invalid_run_reason(status, previous_z)
            if invalid:
                flight_log["end_reason"] = invalid
                flight_log["invalid_runtime"] = status
                print(f"[!] 本次跑局不可计入正常模式验收: {invalid}")
                break
            previous_z = status.get("hero_z")
            decision = decision_engine.evaluate(entities, captured_at=captured_at, frame=frame,
                                                observed_lane=status.get("observed_lane"),
                                                observed_grounded=status.get("observed_grounded"),
                                                road_projection=session.last_road_projection,
                                                observed_height=status.get("hero_y"),
                                                observed_jumping=status.get("jumping"),
                                                roof_observation=status.get("roof_support"),
                                                powerups=status.get("powerups"))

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
                "source_lane": decision.source_lane,
                "runtime": status,
                "frame_age_ms": round((time.monotonic() - captured_at) * 1000, 1),
                "geometry": mapper.diagnostics(),
                "motion_stable": decision_engine.motion_stable,
                "road_projection": session.last_road_projection,
                "threats": [round(x, 2) for x in decision.lane_threats],
                "lane_ttc": decision.lane_ttc,
                "obstacles": [e.name for e in entities],
                "detections": [{"name": e.name, "confidence": round(e.confidence, 3),
                                "x": round(e.norm_center_x, 3), "y": round(e.norm_bottom_y, 3),
                                "box": e.box,
                                "track_id": e.track_id,
                                "lane": decision_engine.locate_obstacle(e)[0],
                                "occupied_lanes": decision_engine.locate_obstacle(e)[1]} for e in entities]
            }
            flight_log["frames"].append(record)
            if elapsed - last_sample_time >= 1.0:
                sample_path = output_dir / f"frame_{frame_idx:05d}.jpg"
                cv2.imwrite(str(sample_path), frame)
                record["snapshot"] = sample_path.name
                last_sample_time = elapsed

            # Periodic progress logging
            if now - last_progress_log >= 5.0:
                print(f"  -> [进度] {elapsed:.1f}s / {duration_seconds}s | 帧数: {frame_idx} | 当前决策: {act} ({decision.reason})")
                last_progress_log = now

            # High-danger / critical incident capture (threat > 0.60 or active evasion)
            if max_threat > 0.60 and act != "NOOP" and critical_snapshots_saved < 5:
                critical_snapshots_saved += 1
                annotated = _draw_aux_entities(raw_result.plot(), entities)
                # Telemetry banner
                cv2.putText(annotated, f"INCIDENT #{critical_snapshots_saved}: {act} | {decision.reason}",
                            (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 255, 255), 2)
                cv2.putText(annotated, f"Threats: L:{record['threats'][0]} C:{record['threats'][1]} R:{record['threats'][2]}",
                            (10, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (200, 240, 255), 1)

                snap_path = output_dir / f"self_eval_critical_{critical_snapshots_saved}.jpg"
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
        if flight_log["end_reason"] == "collision":
            from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
            try:
                session.game_frame.wait_for_function(
                    "() => window.__runnerObservation && window.__runnerObservation.gameOver",
                    timeout=3500)
            except PlaywrightTimeoutError:
                flight_log["outcome_wait_timed_out"] = True
        flight_log["final_runtime"] = session.read_game_status()
        invalid = invalid_run_reason(flight_log["final_runtime"], previous_z)
        if invalid:
            flight_log["end_reason"] = invalid
        flight_log["normal_mode_verified"] = (
            bool(flight_log["frames"]) and
            flight_log["end_reason"] not in {"tutorial_or_unverified_mode", "distance_rewind"} and
            invalid_run_reason(flight_log["initial_runtime"]) is None and invalid is None)
        if flight_log["final_runtime"]["game_over"]:
            flight_log["end_reason"] = "game_over"
        flight_log["is_game_over"] = flight_log["final_runtime"]["game_over"]
        flight_log["death_count"] = flight_log["final_runtime"]["death_count"]
        if flight_log["is_game_over"] is not None and flight_log["normal_mode_verified"]:
            flight_log["survival_time"] = flight_log["elapsed_seconds"]
        flight_log["duration_completed"] = (flight_log["end_reason"] == "duration" and
                                            flight_log["normal_mode_verified"])
        if not flight_log["duration_completed"] and not flight_log["is_game_over"]:
            flight_log["is_game_over"] = None
            flight_log["survival_time"] = None
        flight_log["total_frames"] = frame_idx
        flight_log["fps"] = round(frame_idx / max(1, flight_log["elapsed_seconds"]), 1)

        # Save final frame snapshot
        if raw_result is not None:
            final_frame = session.grab()
            final_path = output_dir / "self_eval_final_frame.jpg"
            if final_frame is not None:
                cv2.imwrite(str(final_path), final_frame)
                flight_log["final_snapshot"] = final_path.name
            cv2.imwrite(str(output_dir / "last_detection.jpg"), _draw_aux_entities(raw_result.plot(), entities))

    finally:
        session.close()

    # Save diagnostic JSON
    report_path = output_dir / "self_eval_report.json"
    report_path.write_text(json.dumps(flight_log, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[+] 自检长程飞行报告已生成: {report_path}")
    print(f"    - 局内观测时长: {flight_log['elapsed_seconds']} 秒，结束原因: {flight_log['end_reason']}")
    print(f"    - 引擎死亡事件: {flight_log['death_count']}")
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
