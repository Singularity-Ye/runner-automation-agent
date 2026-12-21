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
import numpy as np
from pathlib import Path
from collections import deque

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runner_agent import (
    RunnerDetector,
    PerspectiveMapper,
    SubwayDecisionEngine,
    DecisionConfig,
    RunnerHUD,
    DecisionResult,
)
from runner_agent.ui.window_layout import desktop_work_area, split_work_area
from runner_agent.capture.browser_worker import BrowserSessionWorker as PlaywrightBrowserSession

ROOT_DIR = Path(__file__).resolve().parent
GPU_BEST_WEIGHTS = ROOT_DIR / "datasets" / "subway-surfers" / "runs" / "gpu-finetune-50e-w0-20261027" / "weights" / "best.pt"
BENCHMARK_WEIGHTS = ROOT_DIR / "datasets" / "subway-surfers" / "runs" / "benchmark-real" / "weights" / "best.pt"
WEIGHTS_PATH = GPU_BEST_WEIGHTS if GPU_BEST_WEIGHTS.is_file() else BENCHMARK_WEIGHTS
COIN_WEIGHTS_PATH = ROOT_DIR / "datasets" / "subway-surfers-coin-hero" / "runs" / "coin-hero-45e" / "weights" / "best.pt"

def main(argv=None):
    parser = argparse.ArgumentParser(description='Independent game and AI observer windows')
    parser.add_argument('--weights',type=Path,default=WEIGHTS_PATH)
    parser.add_argument('--coin-weights',type=Path,default=COIN_WEIGHTS_PATH if COIN_WEIGHTS_PATH.is_file() else None)
    parser.add_argument('--no-coins',action='store_true',help='Disable auxiliary coin/character model and coin chasing')
    parser.add_argument('--target-fps',type=float,default=30,help='Maximum loop FPS; actual measured FPS is shown')
    parser.add_argument('--observe',action='store_true',help='Start without automatic inputs')
    parser.add_argument('--max-frames',type=int,default=0,help='Exit after N displayed frames (0: unlimited)')
    args = parser.parse_args(argv)
    if args.target_fps <= 0:
        parser.error("--target-fps must be positive")
    cv2.setNumThreads(1)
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

    aux_weights = None if args.no_coins else (args.coin_weights if args.coin_weights and args.coin_weights.is_file() else None)
    print(f"[*] 正在加载训练权重: {args.weights}")
    detector = RunnerDetector(
        weights_path=args.weights, conf_threshold=0.22,
        imgsz=(384,640) if args.weights.suffix==".onnx" else 640,
        tracking=True, aux_weights_path=aux_weights,
    )
    detector.warmup()
    print(f"[*] 推理设备: {detector.model.predictor.device}")
    if args.weights.suffix=='.onnx' and detector.half:
        providers=detector.model.predictor.model.session.get_providers()
        if 'CUDAExecutionProvider' not in providers:
            raise RuntimeError(f'ONNX GPU 未启用，实际运行时: {providers}')
    print("[+] YOLO 跑酷感知模型加载成功！" + (f" (含金币/人物辅助: {aux_weights.name})" if aux_weights else ""))

    mapper = PerspectiveMapper()
    decision_engine = SubwayDecisionEngine(mapper=mapper, config=DecisionConfig(coin_chase_enabled=aux_weights is not None))
    hud = RunnerHUD(window_bounds=ai_bounds)

    # Launch Playwright dedicated sandbox
    session = PlaywrightBrowserSession(
        url="https://poki.com/en/g/subway-surfers",
        headless=False,
        window_width=920,
        window_height=860,
        cooldown_seconds=0.20,
        initial_window_bounds=game_bounds.browser_bounds(scale)
    )

    try:
        session.start()
        warm_frame = session.grab()
        if warm_frame is not None:
            detector.detect(warm_frame)
            detector.reset_tracking()
        print("\n[*] 正在激活游戏初始焦点...")
        session.trigger_game_start()
        print("[*] 左侧 WASD/方向键手动操作，R 开局；空格切换托管，Q/Esc 退出。")
        previous_phase = None
        frames = 0
        inference_frames = 0
        evidence_dir = Path("artifacts/live-view") / time.strftime("%Y%m%d-%H%M%S")
        evidence_dir.mkdir(parents=True, exist_ok=True)
        (evidence_dir / "metadata.json").write_text(json.dumps({
            "weights":str(args.weights.resolve()),"device":str(detector.model.predictor.device),
            "autopilot_at_start":autopilot,"target_fps":args.target_fps,
            "imgsz":[384,640] if args.weights.suffix=='.onnx' else [640,640],
        },ensure_ascii=False,indent=2),encoding='utf-8')
        log = (evidence_dir / "frames.jsonl").open("w", encoding="utf-8")

        manual_action = None
        recent_frames = deque(maxlen=60)
        last_good_frame = warm_frame
        while True:
            stop_request = Path("artifacts/live-view/stop.request")
            if stop_request.is_file():
                stop_request.unlink()
                break
            restart_request = Path("artifacts/live-view/restart.request")
            if restart_request.is_file():
                restart_request.unlink()
                session.restart_trial()
                previous_phase = None
                manual_action = None
                recent_frames.clear()
                log.write(json.dumps({'event':'explicit_trial_restart'},ensure_ascii=False)+'\n')
                log.flush()
            # 1. Grab raw game frame directly from canvas
            captured_at = time.monotonic()
            frame = session.grab()
            before = session.last_game_status
            capture_ms = (time.monotonic()-captured_at)*1000
            inference_started = time.monotonic()
            if frame is None or frame.size == 0:
                frozen = last_good_frame if last_good_frame is not None else np.zeros((360,640,3),np.uint8)
                manual_action = None
                if hud.toggle_requested:
                    autopilot = not autopilot
                    hud.toggle_requested = False
                unavailable = DecisionResult('NOOP',
                    f"采集不可用：控制暂停，显示最后画面。{session.last_capture_error}",
                    decision_engine.current_lane,list(decision_engine.smooth_threats),blocked=True)
                preview = hud.render(frozen,unavailable,runtime={'phase':'capture_unavailable'},
                                     autopilot=autopilot,telemetry={'inferred':False,'inference_frames':inference_frames})
                log.write(json.dumps({'event':'capture_unavailable','error':session.last_capture_error},ensure_ascii=False)+'\n')
                log.flush()
                if not hud.show(preview):
                    break
                previous_phase = 'capture_unavailable'
                time.sleep(.01)
                continue
            started = session.last_capture_started_at
            if isinstance(started,(int,float)):
                captured_at = started
            last_good_frame = frame

            if before['phase']=='running' and previous_phase!='running':
                decision_engine.reset(before.get('observed_lane') if before.get('observed_lane') is not None else 1)
                detector.reset_tracking()
            if before['phase']=='running':
                if decision_engine.movement.phase != 'ground' and before.get('observed_grounded') is True:
                    detector.reset_tracking()
                entities, raw_result = detector.detect(frame)
                inference_frames += 1
            else:
                entities, raw_result = [],None
            inference_ms = (time.monotonic()-inference_started)*1000
            status = before

            # 3. Decision (3D perspective threat scoring)
            if status['phase']=='running':
                session._require_normal_mode(status)
                decision = decision_engine.evaluate(entities, captured_at=captured_at, frame=frame,
                                                observed_lane=status.get("observed_lane"),
                                                observed_grounded=status.get("observed_grounded"),
                                                road_projection=session.last_road_projection,
                                                observed_height=status.get("hero_y"),
                                                observed_jumping=status.get("jumping"),
                                                roof_observation=status.get("roof_support"),
                                                powerups=status.get('powerups'))
            else:
                lane = status.get('observed_lane')
                lane = decision_engine.current_lane if lane is None else lane
                decision = DecisionResult('NOOP',('菜单：点击右侧开局，或在左侧按 R' if status['phase']=='menu' else f"{status['phase']}：控制已停止，可在右侧重新开跑"),
                                          lane,list(decision_engine.smooth_threats),source_lane=lane)

            status = dict(status, movement_phase=decision_engine.movement.phase)
            # Explicit user inputs take priority over the autonomous policy.
            manual = manual_action in {'LEFT','RIGHT','UP','DOWN'}
            if manual and status['phase']=='running':
                lane = status.get('observed_lane')
                lane = decision_engine.current_lane if lane is None else lane
                target = max(0,min(2,lane + {'LEFT':-1,'RIGHT':1}.get(manual_action,0)))
                decision = DecisionResult(manual_action,'手动按键优先',target,list(decision_engine.smooth_threats),source_lane=lane)
            sent = session.send_action(decision.action) if (autopilot or manual) and status['phase']=='running' else False
            manual_action = None
            decision_engine.acknowledge(decision, sent)
            if autopilot and decision.action != "NOOP" and not sent:
                decision.reason += f" [未派发: {session.last_action_error}]"

            render_started = time.monotonic()
            # 5. Visual Telemetry Overlay
            annotated_frame = raw_result.plot() if raw_result is not None else frame
            if raw_result is not None:
                for ent in entities:
                    if ent.is_coin or ent.is_player:
                        x1, y1, x2, y2 = ent.box
                        color = (0, 215, 255) if ent.is_coin else (80, 220, 80)
                        cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), color, 2)
                        cv2.putText(annotated_frame, f"{ent.name} {ent.confidence:.2f}",
                                    (x1, max(12, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)
            hud_frame = hud.render(annotated_frame, decision, mapper=mapper if status["phase"]=="running" else None,runtime=status,
                                   latency_ms=(time.monotonic()-captured_at)*1000,autopilot=autopilot,
                                   telemetry={"inferred": raw_result is not None,
                                              "inference_frames": inference_frames,"target_count": len(entities)})

            log.write(json.dumps({"frame": frames, "captured_at": captured_at, "latency_ms": (time.monotonic()-captured_at)*1000, "capture_ms": capture_ms, "inference_ms": inference_ms, "render_ms": (time.monotonic()-render_started)*1000, "inference_frames": inference_frames,
                                  "targets": [{"name": e.name, "confidence": e.confidence, "box": e.box, "track_id": e.track_id} for e in entities],
                                  "status": status, "action": decision.action, "sent": sent,
                                  "reason": decision.reason, "lane_threats":decision.lane_threats,
                                  "lane_ttc":decision.lane_ttc,"source_lane":decision.source_lane,
                                  "lane_releases":decision_engine.lane_releases,
                                  "blocked":decision.blocked,"projection":session.last_road_projection,
                                  "mapper":mapper.diagnostics()},ensure_ascii=False)+"\n")
            log.flush()
            if status['phase']=='running':
                recent_frames.append((frames,frame.copy()))
            if status['phase']=='collision' and previous_phase=='running':
                incident = evidence_dir / f"incident-{frames}"
                incident.mkdir(exist_ok=True)
                for index,raw in recent_frames:
                    cv2.imwrite(str(incident / f"raw-{index}.jpg"),raw)
                cv2.imwrite(str(incident / f"raw-{frames}.jpg"),frame)
                recent_frames.clear()
            if frames == 0 or (status['phase'] != previous_phase):
                cv2.imwrite(str(evidence_dir / f"frame-{frames}-{status['phase']}.jpg"),hud_frame)
            if frames % 30 == 0:
                print(f"[YOLO #{inference_frames}] {status['phase']} targets={len(entities)} action={decision.action} sent={sent}",flush=True)
            if not hud.show(hud_frame):
                break
            manual_action = hud.manual_action
            if hud.restart_requested and status['phase']=='menu':
                session.trigger_game_start()
                hud.restart_requested = False
            if hud.toggle_requested:
                autopilot = not autopilot
                hud.toggle_requested = False
                decision_engine.reset(status.get('observed_lane') if status.get('observed_lane') is not None else 1)
            previous_phase = status['phase']
            frames += 1
            if args.max_frames and frames >= args.max_frames:
                break
            remaining = 1/args.target_fps - (time.monotonic()-captured_at)
            if remaining > 0:
                time.sleep(remaining)
    finally:
        if "log" in locals():
            log.close()
        hud.close()
        session.close()
        print("\n[+] 沙盒会话已安全关闭，感谢仙尊使用！")

if __name__ == "__main__":
    main()
