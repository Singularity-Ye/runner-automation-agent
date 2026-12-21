"""Clean standalone Bear Run MuMu autopilot & debug AR HUD (decoupled from Subway Surfers)."""
from __future__ import annotations

import argparse
from collections import deque
import json
import os
from pathlib import Path
import queue
import shutil
import statistics
import subprocess
import sys
import threading
import time

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

ROOT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT_DIR / "src"))

DEFAULT_WEIGHTS = (
    ROOT_DIR / "weights" / "bear-run-v6.pt"
    if (ROOT_DIR / "weights" / "bear-run-v6.pt").is_file()
    else ROOT_DIR / "weights" / "bear-run-v5.pt"
)


def _prune_old_dirs(parent: Path, max_keep: int = 16) -> None:
    if not parent.is_dir():
        return
    dirs = sorted((p for p in parent.iterdir() if p.is_dir()), key=lambda p: p.name)
    for old in dirs[: max(0, len(dirs) - max_keep)]:
        shutil.rmtree(old, ignore_errors=True)


def _save_burst(out_dir: Path, frames: list[tuple[int, object, object | None]]) -> Path:
    import cv2

    raw_dir = out_dir / "raw"
    prev_dir = out_dir / "preview"
    raw_dir.mkdir(parents=True, exist_ok=True)
    prev_dir.mkdir(parents=True, exist_ok=True)
    for idx, raw, dbg in frames:
        ok, buf = cv2.imencode(".jpg", raw, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
        if ok:
            (raw_dir / f"frame_{idx:05d}.jpg").write_bytes(buf.tobytes())
        if dbg is not None:
            ok2, buf2 = cv2.imencode(".jpg", dbg, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
            if ok2:
                (prev_dir / f"frame_{idx:05d}.jpg").write_bytes(buf2.tobytes())
    return out_dir


class SplitScreenRecorder:
    """Zero-lag background recorder stitching [MuMu Raw | YOLO+FSM Overlay] side by side into compact H.264 MP4."""

    def __init__(self, out_dir: Path, target_fps: float = 25.0) -> None:
        self.out_dir = out_dir
        self.target_fps = max(12.0, min(30.0, float(target_fps)))
        self.active = False
        self.started_at = 0.0
        self.frame_count = 0
        self._queue: queue.Queue | None = None
        self._thread: threading.Thread | None = None
        self._pending_threads: list[threading.Thread] = []
        self._tmp_path: Path | None = None
        self._final_path: Path | None = None

    @property
    def elapsed_s(self) -> float:
        return (time.monotonic() - self.started_at) if self.active else 0.0

    def start(self, tag: str = "run") -> Path:
        if self.active:
            return self._final_path or self.out_dir
        self.out_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        safe_tag = "".join(ch if (ch.isalnum() or ch in ("_", "-")) else "_" for ch in tag)[:24] or "run"
        self._tmp_path = self.out_dir / f".tmp_split_{stamp}_{safe_tag}.mp4"
        self._final_path = self.out_dir / f"split_{stamp}_{safe_tag}.mp4"
        self._queue = queue.Queue(maxsize=90)
        self.active = True
        self.started_at = time.monotonic()
        self.frame_count = 0
        self._thread = threading.Thread(
            target=self._writer_loop,
            args=(self._queue, self._tmp_path, self._final_path, self.target_fps),
            daemon=True,
        )
        self._thread.start()
        print(f"[REC] 开始双屏录屏 (按 F7 结束) -> {self._final_path}")
        return self._final_path

    def push(self, raw_bgr, vis_bgr, screen_state: str) -> None:
        if not self.active or self._queue is None or vis_bgr is None:
            return
        try:
            self._queue.put_nowait((raw_bgr.copy(), vis_bgr.copy(), screen_state, self.elapsed_s))
            self.frame_count += 1
        except queue.Full:
            pass

    def stop(self, *, wait: bool = False) -> Path | None:
        if not self.active:
            if wait:
                self.wait_all()
            return None
        self.active = False
        q = self._queue
        t = self._thread
        final_p = self._final_path
        self._queue = None
        self._thread = None
        if q is not None:
            try:
                q.put_nowait(None)
            except queue.Full:
                # Drop oldest queued frame to signal stop immediately without blocking the live autopilot loop
                try:
                    q.get_nowait()
                except queue.Empty:
                    pass
                try:
                    q.put_nowait(None)
                except queue.Full:
                    pass
        if t is not None:
            self._pending_threads = [th for th in self._pending_threads if th.is_alive()]
            self._pending_threads.append(t)
            if wait:
                self.wait_all()
            else:
                print("[REC] 已停止采集，后台异步压制 H.264 中（不阻塞当前跑酷）...")
        return final_p

    def wait_all(self, timeout: float = 15.0) -> None:
        deadline = time.monotonic() + timeout
        for th in list(self._pending_threads):
            rem = max(0.1, deadline - time.monotonic())
            th.join(timeout=rem)
        self._pending_threads = [th for th in self._pending_threads if th.is_alive()]

    @staticmethod
    def _compose_pair(raw_bgr, vis_bgr, screen_state: str, elapsed_s: float):
        import cv2
        import numpy as np

        rh, rw = raw_bgr.shape[:2]
        vh, vw = vis_bgr.shape[:2]
        bar_h = max(0, vh - rh)
        if bar_h > 0:
            raw_hdr = np.full((bar_h, rw, 3), (18, 22, 30), dtype=np.uint8)
            mm, ss = divmod(int(elapsed_s), 60)
            cv2.putText(
                raw_hdr,
                f"MuMu RAW | {screen_state} | REC {mm:02d}:{ss:02d}",
                (10, max(22, bar_h - 12)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.52,
                (235, 240, 250),
                2,
                cv2.LINE_AA,
            )
            left = np.vstack([raw_hdr, raw_bgr])
        else:
            left = raw_bgr
        if left.shape[0] != vh:
            left = cv2.resize(left, (round(left.shape[1] * vh / max(1, left.shape[0])), vh))
        divider = np.full((vh, 4, 3), (12, 16, 22), dtype=np.uint8)
        pair = np.hstack([left, divider, vis_bgr])
        # Keep dimensions even and reasonably compact (~960px tall max) for fast H.264 playback in HTML
        ph, pw = pair.shape[:2]
        if ph > 960:
            scale = 960.0 / ph
            pw = max(2, int(round(pw * scale)) // 2 * 2)
            ph = 960
            pair = cv2.resize(pair, (pw, ph), interpolation=cv2.INTER_AREA)
        else:
            even_w = pw - (pw % 2)
            even_h = ph - (ph % 2)
            if even_w != pw or even_h != ph:
                pair = pair[:even_h, :even_w]
        return pair

    @classmethod
    def _writer_loop(cls, q: queue.Queue, tmp_path: Path, final_path: Path, fps: float) -> None:
        import cv2

        writer = None
        written = 0
        try:
            while True:
                item = q.get()
                if item is None:
                    break
                raw_bgr, vis_bgr, state, elapsed_s = item
                pair = cls._compose_pair(raw_bgr, vis_bgr, state, elapsed_s)
                if writer is None:
                    h, w = pair.shape[:2]
                    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                    writer = cv2.VideoWriter(str(tmp_path), fourcc, fps, (w, h))
                writer.write(pair)
                written += 1
        finally:
            if writer is not None:
                writer.release()

        if written == 0 or not tmp_path.is_file():
            tmp_path.unlink(missing_ok=True)
            print("[REC] 未录制到有效帧，已取消保存。")
            return

        ffmpeg_bin = shutil.which("ffmpeg")
        if ffmpeg_bin:
            cmd = [
                ffmpeg_bin,
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(tmp_path),
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(final_path),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode == 0 and final_path.is_file():
                tmp_path.unlink(missing_ok=True)
                mb = final_path.stat().st_size / (1024 * 1024)
                print(f"[REC] 双屏录屏已压缩保存 ({written} 帧, {mb:.2f} MB, H.264) -> {final_path}")
                return
        # Fallback if ffmpeg unavailable or failed
        tmp_path.replace(final_path)
        mb = final_path.stat().st_size / (1024 * 1024)
        print(f"[REC] 双屏录屏已保存 ({written} 帧, {mb:.2f} MB) -> {final_path}")


def render_bear_debug(
    frame,
    mapper,
    entities,
    decision,
    *,
    screen_state: str,
    autopilot: bool,
    fps: float,
    bear_pose: str | None = None,
    topmost: bool = False,
):
    import cv2
    import numpy as np

    vis = frame.copy()
    h, w = vis.shape[:2]

    # Draw boardwalk 3-lane guides
    y_top, y_bot = int(mapper.horizon_y * h), h
    tl, tr = mapper.get_lane_boundaries(mapper.horizon_y)
    bl, br = mapper.get_lane_boundaries(1.0)
    cv2.line(vis, (int(tl * w), y_top), (int(bl * w), y_bot), (255, 220, 80), 2)
    cv2.line(vis, (int(tr * w), y_top), (int(br * w), y_bot), (255, 220, 80), 2)

    # Ego lane marker near Bear's feet
    ego_l, ego_r = mapper.get_lane_boundaries(0.70)
    ego_cx = [ego_l * 0.5, (ego_l + ego_r) * 0.5, (ego_r + 1.0) * 0.5][decision.source_lane]
    cv2.circle(vis, (int(ego_cx * w), int(0.73 * h)), 10, (0, 255, 180), -1)

    for ent in entities:
        x1, y1, x2, y2 = ent.box
        if ent.is_player:
            color = (255, 235, 60) if ent.name == "bear_air" else (60, 165, 255) if ent.name == "bear_roll" else (140, 255, 140)
        elif ent.is_coin:
            color = (0, 225, 255)
        elif ent.is_mushroom:
            color = (0, 215, 255)
        elif ent.is_lethal:
            color = (60, 60, 255)
        elif ent.is_roll:
            color = (0, 165, 255)
        elif ent.name in ("rolling_log", "gopher_pit"):
            color = (255, 195, 60)
        else:
            color = (60, 230, 100)
        cv2.rectangle(vis, (x1, y1), (x2, y2), color, 2)
        lbl = f"{ent.name} {ent.confidence:.2f}"
        cv2.putText(vis, lbl, (x1, max(18, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

    bar_h = 38
    header = np.full((bar_h, w, 3), (18, 22, 30), dtype=np.uint8)
    mode_tag = "AUTO ON" if autopilot else "DRY RUN"
    pin_tag = " [PIN]" if topmost else ""
    pose_tag = f" | {bear_pose}" if bear_pose else ""
    hud = f"{mode_tag}{pin_tag} | {screen_state}{pose_tag} | L{decision.source_lane}->{decision.target_lane} | {decision.action} | {fps:.0f}fps"
    cv2.putText(header, hud, (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (240, 245, 255), 2, cv2.LINE_AA)
    return np.vstack([header, vis])


def _is_bear_window_focused() -> bool:
    """Allow W/A/S/D & Space hotkeys only when MuMu or the Bear Run preview window is in foreground."""
    try:
        import win32gui

        title = (win32gui.GetWindowText(win32gui.GetForegroundWindow()) or "").lower()
        return any(tok in title for tok in ("mumu", "bear run", "熊大"))
    except Exception:
        return True


def run_bear_session(
    *,
    weights: Path = DEFAULT_WEIGHTS,
    conf: float = 0.28,
    autopilot: bool = True,
    fps_limit: float = 35.0,
    swipe_duration_ms: int = 145,
    capture_mode: str = "auto",
    show_window: bool = True,
    topmost: bool = False,
    preview_height: int = 0,
    learn_timing: bool = True,
    reset_timing: bool = False,
    max_frames: int | None = None,
) -> int:
    import cv2
    import win32api
    import win32con

    from runner_agent.bear import (
        HOME_START_TAP,
        REVIVE_GIVEUP_TAP,
        SCORE_RESTART_TAP,
        BearDecision,
        BearPlannerConfig,
        BearRunPlanner,
        BearTimingLearner,
        BoardwalkMapper,
        classify_bear_screen,
        observe_bear_airborne,
        observe_bear_lane,
    )
    from runner_agent.capture import MssScreenCapture, MuMuIpcCapture
    from runner_agent.control.adb_touch import AdbTouchController
    from runner_agent.perception.detector import RunnerDetector

    capture = None
    if capture_mode in ("auto", "mumu-ipc"):
        capture = MuMuIpcCapture.auto_connect(max_height=960)
        if capture is not None:
            print(f"[INFO] 已接入 MuMu 后台直读引擎 (无遮挡模式): {capture.region}")
        elif capture_mode == "mumu-ipc":
            print("[ERROR] MuMu 后台直读引擎 (external_renderer_ipc.dll) 连接失败，请确认 MuMu 模拟器已启动。")
            return 1

    if capture is None:
        capture = MssScreenCapture.from_mumu_window()
        if capture is None:
            print("[ERROR] 未检测到 MuMu《熊大快跑》游戏窗口，请先打开竖屏游戏窗口再试。")
            return 1
        print(f"[INFO] 已锁定 Bear Run 窗口 (桌面截屏回退模式): {capture.region}")

    controller = None
    if autopilot:
        controller = AdbTouchController.auto_connect(cooldown_seconds=0.16, swipe_duration_ms=swipe_duration_ms)
        if controller is None:
            print("[WARN] 未连接 MuMu ADB，自动降级为纯识别演示模式（--no-autopilot）。")
            autopilot = False
        else:
            print(f"[INFO] MuMu ADB 就绪: {controller.serial} ({controller.screen_w}x{controller.screen_h}, swipe={swipe_duration_ms}ms)")

    detector = RunnerDetector(weights, conf_threshold=conf)
    detector.warmup()
    mapper = BoardwalkMapper()
    learner = BearTimingLearner(
        log_path=ROOT_DIR / "datasets" / "bear-run" / "human_timing.jsonl",
        profile_path=ROOT_DIR / "datasets" / "bear-run" / "timing_profile.json",
        persist=learn_timing,
    )
    if reset_timing:
        learner.reset()
    base_cfg = BearPlannerConfig()
    planner = BearRunPlanner(mapper, config=learner.apply_to_config(base_cfg))

    vine_profile_path = ROOT_DIR / "datasets" / "bear-run" / "vine_timing.json"
    vine_hold_ms = 750
    vine_release_s = 0.65
    vine_start_delay_s = 0.08
    vine_sequence: list[dict[str, float]] = []
    vine_hold_samples: list[int] = []
    vine_gap_samples: list[float] = []
    if vine_profile_path.is_file():
        try:
            vp = json.loads(vine_profile_path.read_text(encoding="utf-8"))
            vine_hold_ms = max(350, min(1300, int(vp.get("hold_ms", vine_hold_ms))))
            vine_release_s = max(0.16, min(1.10, float(vp.get("release_s", vine_release_s))))
            vine_start_delay_s = max(0.0, min(1.0, float(vp.get("start_delay_s", vine_start_delay_s))))
            vine_hold_samples = [int(x) for x in vp.get("hold_samples", [])][-20:]
            vine_gap_samples = [float(x) for x in vp.get("gap_samples", [])][-20:]
            if isinstance(vp.get("sequence"), list) and vp["sequence"]:
                vine_sequence = [
                    {
                        "gap_s": max(0.0, float(step.get("gap_s", vine_release_s))),
                        "hold_ms": max(300, min(1300, int(step.get("hold_ms", vine_hold_ms)))),
                    }
                    for step in vp["sequence"]
                ]
            elif len(vine_hold_samples) >= 2 and vine_gap_samples:
                # Bootstrap per-vine sequence from recorded holds/gaps (e.g. [925ms, gap 0.78s, 578ms])
                vine_sequence = [{"gap_s": vine_start_delay_s, "hold_ms": vine_hold_samples[0]}]
                for idx_h in range(1, len(vine_hold_samples)):
                    g = vine_gap_samples[min(idx_h - 1, len(vine_gap_samples) - 1)]
                    vine_sequence.append({"gap_s": g, "hold_ms": vine_hold_samples[idx_h]})
        except Exception:
            pass

    print(f"[OK] 模型已就绪: {weights.name} (conf={conf})")
    print(
        f"[INFO] 触发时机: jump_y={planner.cfg.jump_trigger_y:.3f} roll_y={planner.cfg.roll_trigger_y:.3f} "
        f"| 人工样本(jump={learner.profile.human_jump_n}, roll={learner.profile.human_roll_n}) ADB~{learner.profile.avg_adb_ms:.0f}ms"
    )
    seq_desc = (
        " -> ".join(f"等{s['gap_s']*1000:.0f}ms/按{s['hold_ms']}ms" for s in vine_sequence)
        if vine_sequence
        else f"起手{vine_start_delay_s*1000:.0f}ms / 按{vine_hold_ms}ms / 放{vine_release_s*1000:.0f}ms"
    )
    print(f"[INFO] 峡谷藤蔓序列: {seq_desc} (进峡谷按 F8 或直接左键长按即可同步录制起手时机与每段节奏)")
    print("[INFO] 热键: [F6] 窗口置顶开关 | [F7] 开始/结束双屏录屏 | [F8] 开关自动控制 | [Space] 手动抓连拍 | [F9] 退出")

    key_bindings = {
        "UP": (win32con.VK_UP, ord("W")),
        "DOWN": (win32con.VK_DOWN, ord("S")),
        "LEFT": (win32con.VK_LEFT, ord("A")),
        "RIGHT": (win32con.VK_RIGHT, ord("D")),
    }
    last_human_down = {act: False for act in key_bindings}

    history: deque[tuple[int, object, object | None]] = deque(maxlen=165)
    state_streak_name = "unknown"
    state_streak = 0
    was_playing = False
    run_started_at = 0.0
    run_action_count = 0
    last_crash_at = -99.0
    last_ui_tap_at = 0.0
    last_vine_at = 0.0
    last_vine_seen_at = -99.0
    canyon_entered_at: float | None = None
    ai_vine_step_idx = 0
    last_lmb_down = False
    human_vine_press_at: float | None = None
    human_vine_release_at: float | None = None
    human_run_sequence: list[dict[str, float]] = []
    last_f6 = False
    last_f7 = False
    last_f8 = False
    last_space = False
    topmost_dirty = bool(topmost)
    recorder = SplitScreenRecorder(ROOT_DIR / "runs" / "recordings", target_fps=min(25.0, fps_limit))
    last_sync = time.monotonic()
    frame_idx = 0
    window_placed = False
    last_aspect_portrait: bool | None = None
    phys_w = max(1280, int(win32api.GetSystemMetrics(0)))
    phys_h = max(720, int(win32api.GetSystemMetrics(1)))
    fps = 0.0
    min_dt = 1.0 / max(1.0, fps_limit)

    try:
        while max_frames is None or frame_idx < max_frames:
            t0 = time.monotonic()
            if win32api.GetAsyncKeyState(win32con.VK_F9) & 0x8000:
                print("[OK] 已按 F9，退出 Bear Run 自动跑酷。")
                break

            f6_down = bool(win32api.GetAsyncKeyState(win32con.VK_F6) & 0x8000)
            if f6_down and not last_f6 and show_window:
                topmost = not topmost
                topmost_dirty = True
                print(f"[WIN] 预览窗口置顶已切换为: {'ON (置顶悬浮)' if topmost else 'OFF (普通窗口)'}")
            last_f6 = f6_down

            f7_down = bool(win32api.GetAsyncKeyState(win32con.VK_F7) & 0x8000)
            if f7_down and not last_f7:
                if recorder.active:
                    recorder.stop()
                else:
                    recorder.start(tag=state_streak_name or "run")
            last_f7 = f7_down

            f8_down = bool(win32api.GetAsyncKeyState(win32con.VK_F8) & 0x8000)
            if f8_down and not last_f8 and controller is not None:
                autopilot = not autopilot
                planner.reset()
                print(f"[MODE] 自动控制已切换为: {'ON' if autopilot else 'OFF (仅预览)'}")
            last_f8 = f8_down

            focused = _is_bear_window_focused()
            space_down = bool(win32api.GetAsyncKeyState(win32con.VK_SPACE) & 0x8000) if focused else False
            space_pressed = space_down and not last_space
            last_space = space_down
            lmb_down = bool(win32api.GetAsyncKeyState(win32con.VK_LBUTTON) & 0x8000) if focused else False

            human_actions: list[str] = []
            for h_act, vks in key_bindings.items():
                is_down = any(bool(win32api.GetAsyncKeyState(vk) & 0x8000) for vk in vks) if focused else False
                if is_down and not last_human_down[h_act]:
                    human_actions.append(h_act)
                last_human_down[h_act] = is_down

            if t0 - last_sync >= 0.35:
                last_sync = t0
                capture.refresh_mumu_window()

            frame = capture.grab()
            state = classify_bear_screen(frame)
            if state == state_streak_name:
                state_streak += 1
            else:
                state_streak_name = state
                state_streak = 1

            entities = []
            decision = BearDecision("NOOP", "idle", planner.ego_lane, planner.ego_lane, [0.0, 0.0, 0.0])

            if state == "play":
                if state_streak >= 5 and not was_playing:
                    was_playing = True
                    run_started_at = t0
                    run_action_count = 0
                if not planner.is_mushroom_airborne(t0) and planner.last_bear_pose != "bear_air":
                    vis_lane = observe_bear_lane(frame, mapper)
                    if planner.sync_visual_lane(vis_lane, now=t0):
                        print(f"[SYNC] 视觉校准当前车道 -> L{planner.ego_lane}")
                    mapper.update(frame, observed_lane=planner.mapper_lane(vis_lane, now=t0), now=t0)
                entities, _ = detector.detect(frame)
                for h_act in human_actions:
                    row = learner.record_human_action(
                        h_act, entities, ego_lane=planner.ego_lane, mapper=mapper, fps=fps
                    )
                    planner.cfg = learner.apply_to_config(base_cfg)
                    if row is not None:
                        print(
                            f"[HUMAN] {h_act} {row['cls_name']} @ y={row['bottom_y']:.3f} -> "
                            f"校准 jump={planner.cfg.jump_trigger_y:.3f} roll={planner.cfg.roll_trigger_y:.3f}"
                        )
                    if not autopilot:
                        planner.notify_executed(h_act, now=t0)
                vis_airborne = observe_bear_airborne(frame)
                decision = planner.decide(entities, now=t0, visual_airborne=vis_airborne)
                if autopilot and controller is not None and decision.action != "NOOP":
                    if controller.execute(decision.action):
                        planner.notify_executed(decision.action, now=time.monotonic())
                        run_action_count += 1
                        adb_ms = getattr(controller, "last_swipe_latency_ms", float(swipe_duration_ms))
                        learner.record_ai_action(
                            decision.action,
                            entities,
                            ego_lane=decision.source_lane,
                            mapper=mapper,
                            adb_ms=adb_ms,
                            fps=fps,
                        )
                        print(
                            f"[ACT] {decision.action} ({decision.reason}) L{decision.source_lane}->L{decision.target_lane} [adb~{adb_ms:.0f}ms]"
                        )
            # Keep executing the final vine swing (#4) even if the far green cliff archway causes state to briefly flip
            # from `canyon_vine` to `unknown` right before grabbing the 4th vine!
            vine_bridge_active = (
                state == "unknown"
                and canyon_entered_at is not None
                and 0 < ai_vine_step_idx < max(4, len(vine_sequence))
                and (t0 - last_vine_seen_at) <= 1.35
            )
            if state == "canyon_vine" or vine_bridge_active:
                if state == "canyon_vine":
                    last_vine_seen_at = t0
                if canyon_entered_at is None and state == "canyon_vine" and state_streak >= 2:
                    canyon_entered_at = t0
                    ai_vine_step_idx = 0
                    human_run_sequence = []
                # Record human mouse-hold ONLY in manual teaching mode (`not autopilot`), so dragging/clicking
                # the floating preview window during AUTO ON can NEVER corrupt our locked 4-vine sequence!
                if not autopilot and lmb_down and not last_lmb_down:
                    human_vine_press_at = t0
                elif not autopilot and not lmb_down and last_lmb_down and human_vine_press_at is not None:
                    hold_ms = int(round((t0 - human_vine_press_at) * 1000.0))
                    press_t = human_vine_press_at
                    human_vine_press_at = None
                    if 220 <= hold_ms <= 1600:
                        if not human_run_sequence:
                            anchor_t = canyon_entered_at if canyon_entered_at is not None else press_t
                            gap_s = round(max(0.0, min(1.0, press_t - anchor_t)), 3)
                            vine_start_delay_s = gap_s
                        else:
                            gap_s = round(max(0.10, min(1.20, press_t - (human_vine_release_at or press_t))), 3)
                            vine_gap_samples.append(gap_s)
                            vine_gap_samples = vine_gap_samples[-20:]
                            vine_release_s = round(float(statistics.median(vine_gap_samples)), 3)
                        human_vine_release_at = t0
                        human_run_sequence.append({"gap_s": gap_s, "hold_ms": hold_ms})
                        vine_hold_samples.append(hold_ms)
                        vine_hold_samples = vine_hold_samples[-20:]
                        vine_hold_ms = max(350, min(1300, int(round(statistics.median(vine_hold_samples)))))
                        vine_sequence = list(human_run_sequence)
                        vine_profile_path.parent.mkdir(parents=True, exist_ok=True)
                        vine_profile_path.write_text(
                            json.dumps(
                                {
                                    "start_delay_s": vine_start_delay_s,
                                    "hold_ms": vine_hold_ms,
                                    "release_s": vine_release_s,
                                    "sequence": vine_sequence,
                                    "hold_samples": vine_hold_samples,
                                    "gap_samples": vine_gap_samples,
                                },
                                ensure_ascii=False,
                                indent=2,
                            ),
                            encoding="utf-8",
                        )
                        print(
                            f"[HUMAN-VINE] 第{len(vine_sequence)}根藤: 起手/间隔={gap_s*1000:.0f}ms 按住={hold_ms}ms "
                            f"-> 已写入精确回放序列!"
                        )
                # Replay exact per-vine sequence anchored to canyon_entered_at (compensating ~40ms ADB startup lead).
                if (
                    was_playing
                    and autopilot
                    and controller is not None
                    and canyon_entered_at is not None
                    and (state == "canyon_vine" or ai_vine_step_idx < max(4, len(vine_sequence)))
                ):
                    if vine_sequence:
                        step_cfg = vine_sequence[min(ai_vine_step_idx, len(vine_sequence) - 1)]
                        wait_s = max(0.0, float(step_cfg["gap_s"]) - 0.04) if ai_vine_step_idx == 0 else max(0.14, float(step_cfg["gap_s"]) - 0.04)
                        step_hold_ms = int(step_cfg["hold_ms"])
                    else:
                        wait_s = max(0.0, vine_start_delay_s - 0.04) if ai_vine_step_idx == 0 else max(0.14, vine_release_s - 0.04)
                        step_hold_ms = vine_hold_ms
                    ref_t = canyon_entered_at if ai_vine_step_idx == 0 else last_vine_at
                    if t0 < last_vine_at:
                        decision = BearDecision("VINE_HOLD", f"vine#{ai_vine_step_idx}_holding", 1, 1, [0.0, 0.0, 0.0])
                    elif (t0 - ref_t) >= wait_s:
                        controller.hold(0.50, 0.55, duration_ms=step_hold_ms)
                        # Async hold returns immediately without freezing preview/recorder; advance last_vine_at to exact release time.
                        is_async = bool(getattr(controller, "async_swipe", False))
                        last_vine_at = time.monotonic() + ((step_hold_ms / 1000.0) + 0.04 if is_async else 0.0)
                        ai_vine_step_idx += 1
                        decision = BearDecision(
                            "VINE_HOLD",
                            f"vine#{ai_vine_step_idx}_{step_hold_ms}ms",
                            1,
                            1,
                            [0.0, 0.0, 0.0],
                        )
                        print(f"[ACT] VINE_HOLD (#{ai_vine_step_idx}: wait={wait_s*1000:.0f}ms hold={step_hold_ms}ms state={state})")
            elif state != "play":
                # Reset canyon state once back on road or menus
                if not lmb_down and (t0 - last_vine_seen_at) > 1.5:
                    canyon_entered_at = None
                    ai_vine_step_idx = 0
                    human_vine_press_at = None
                    human_vine_release_at = None
                    human_run_sequence = []
            else:
                # Capture LMB press ONLY in manual teaching mode (`not autopilot`).
                if not autopilot and lmb_down and not last_lmb_down:
                    human_vine_press_at = t0
                elif (autopilot or not lmb_down) and (t0 - last_vine_seen_at) > 1.5:
                    canyon_entered_at = None
                    ai_vine_step_idx = 0
                    human_vine_press_at = None
                    human_vine_release_at = None
                    human_run_sequence = []
            last_lmb_down = lmb_down

            if state in ("revive", "score", "home"):
                if was_playing and state in ("revive", "score") and history and (t0 - last_crash_at) >= 3.0:
                    stamp = time.strftime("%Y%m%d_%H%M%S")
                    crash_dir = ROOT_DIR / "datasets" / "bear-run" / "crashes" / stamp
                    saved_frames = list(history)[-140:]
                    _save_burst(crash_dir, saved_frames)
                    _prune_old_dirs(ROOT_DIR / "datasets" / "bear-run" / "crashes", max_keep=16)
                    print(f"[CRASH] 已保存死亡前 {len(saved_frames)} 帧复盘样本 -> {crash_dir}")
                    # Permanently archive long showcase runs (>= 120s or >= 45 actions) so crash pruning never deletes records.
                    if (t0 - run_started_at) >= 120.0 or run_action_count >= 45:
                        rec_dir = ROOT_DIR / "datasets" / "bear-run" / "records" / f"{stamp}_{run_action_count}acts"
                        _save_burst(rec_dir, saved_frames)
                        print(f"[RECORD] 长里程高光局已永久存档 -> {rec_dir}")
                    was_playing = False
                    run_action_count = 0
                    last_crash_at = t0
                planner.reset()
                needed_streak = 5 if state == "home" else 4
                if autopilot and controller is not None and state_streak >= needed_streak and (t0 - last_ui_tap_at) >= 1.25:
                    tx, ty = (
                        REVIVE_GIVEUP_TAP
                        if state == "revive"
                        else SCORE_RESTART_TAP
                        if state == "score"
                        else HOME_START_TAP
                    )
                    controller.tap(tx, ty)
                    last_ui_tap_at = t0
                    decision = BearDecision(f"TAP_{state.upper()}", "auto_menu", 1, 1, [0.0, 0.0, 0.0])

            vis = (
                render_bear_debug(
                    frame,
                    mapper,
                    entities,
                    decision,
                    screen_state=state,
                    autopilot=autopilot,
                    fps=fps,
                    bear_pose=planner.last_bear_pose,
                    topmost=topmost,
                )
                if (show_window or recorder.active)
                else None
            )
            if recorder.active and vis is not None:
                recorder.push(frame, vis, state)
                mm, ss = divmod(int(recorder.elapsed_s), 60)
                cv2.circle(vis, (vis.shape[1] - 92, 19), 6, (40, 40, 240), -1)
                cv2.putText(
                    vis,
                    f"REC {mm:02d}:{ss:02d}",
                    (vis.shape[1] - 80, 25),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.50,
                    (110, 120, 255),
                    2,
                    cv2.LINE_AA,
                )
            if state in ("play", "canyon_vine", "ocean"):
                history.append((frame_idx, frame.copy(), vis.copy() if vis is not None else None))

            if space_pressed and history and state in ("play", "canyon_vine", "ocean"):
                bdir = ROOT_DIR / "datasets" / "bear-run" / "live_bursts" / time.strftime("%Y%m%d_%H%M%S")
                _save_burst(bdir, list(history)[-18:])
                print(f"[BURST] Space 手动抓拍最近 {min(18, len(history))} 帧 -> {bdir}")

            if vis is not None:
                target_h = preview_height if preview_height > 0 else max(960, int(phys_h * 0.88))
                aspect = vis.shape[1] / max(1, vis.shape[0])
                disp_h = min(int(phys_h * 0.92), target_h)
                disp_w = max(320, round(disp_h * aspect))
                if disp_w > int(phys_w * 0.55):
                    disp_w = int(phys_w * 0.55)
                    disp_h = max(320, round(disp_w / max(0.2, aspect)))
                is_portrait = vis.shape[0] >= vis.shape[1]
                orientation_changed = window_placed and (last_aspect_portrait != is_portrait)
                if orientation_changed:
                    try:
                        cv2.destroyWindow("Bear Run Autopilot")
                    except Exception:
                        pass
                    window_placed = False
                if not window_placed:
                    cv2.namedWindow("Bear Run Autopilot", cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
                cv2.imshow("Bear Run Autopilot", cv2.resize(vis, (disp_w, disp_h)))
                if not window_placed or orientation_changed:
                    cv2.resizeWindow("Bear Run Autopilot", disp_w, disp_h)
                    cv2.moveWindow("Bear Run Autopilot", 40, 40)
                    window_placed = True
                    last_aspect_portrait = is_portrait
                    topmost_dirty = True
                if topmost_dirty:
                    try:
                        cv2.setWindowProperty("Bear Run Autopilot", cv2.WND_PROP_TOPMOST, 1.0 if topmost else 0.0)
                    except Exception:
                        pass
                    try:
                        import win32gui

                        hwnd = win32gui.FindWindow(None, "Bear Run Autopilot")
                        if hwnd:
                            flag = win32con.HWND_TOPMOST if topmost else win32con.HWND_NOTOPMOST
                            win32gui.SetWindowPos(
                                hwnd,
                                flag,
                                0,
                                0,
                                0,
                                0,
                                win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE,
                            )
                    except Exception:
                        pass
                    topmost_dirty = False
                cv2.waitKey(1)

            frame_idx += 1
            elapsed = time.monotonic() - t0
            if elapsed < min_dt:
                time.sleep(min_dt - elapsed)
            inst_fps = 1.0 / max(1e-4, time.monotonic() - t0)
            fps = inst_fps if fps == 0.0 else (0.85 * fps + 0.15 * inst_fps)
    finally:
        recorder.stop(wait=True)
        capture.close()
        if controller is not None:
            controller.close()
        if show_window:
            cv2.destroyAllWindows()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean Bear Run MuMu CV autopilot.")
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--conf", type=float, default=0.28)
    parser.add_argument("--no-autopilot", action="store_true", help="Run CV & HUD preview without sending ADB swipes")
    parser.add_argument("--fps", type=float, default=35.0)
    parser.add_argument("--swipe-ms", type=int, default=145, help="ADB swipe duration in ms for Bear Run")
    parser.add_argument(
        "--capture",
        choices=("auto", "mumu-ipc", "mss"),
        default="auto",
        help="Capture backend: auto prefers MuMu background IPC, falls back to mss window grab",
    )
    parser.add_argument("--preview-height", type=int, default=0, help="Preview window height in px (0 = auto ~88%% screen height)")
    parser.add_argument("--no-learn-timing", action="store_true", help="Do not persist human keypress timing calibration")
    parser.add_argument("--reset-timing", action="store_true", help="Reset saved human timing profile before start")
    parser.add_argument("--no-window", action="store_true")
    parser.add_argument("--topmost", action="store_true", help="Pin preview window always-on-top (toggle anytime with F6)")
    parser.add_argument("--max-frames", type=int, default=None)
    args = parser.parse_args()
    return run_bear_session(
        weights=args.weights,
        conf=args.conf,
        autopilot=not args.no_autopilot,
        fps_limit=args.fps,
        swipe_duration_ms=args.swipe_ms,
        capture_mode=args.capture,
        show_window=not args.no_window,
        topmost=args.topmost,
        preview_height=args.preview_height,
        learn_timing=not args.no_learn_timing,
        reset_timing=args.reset_timing,
        max_frames=args.max_frames,
    )


if __name__ == "__main__":
    raise SystemExit(main())
