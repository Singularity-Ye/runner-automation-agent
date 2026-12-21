"""Windows AR launcher. Saved ROI starts directly; --resnip opens the selector."""

import argparse
import importlib
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
MUMU_FINETUNED_WEIGHTS = ROOT_DIR / "weights/subway-mumu-wall-v1.pt"
GPU_BEST_WEIGHTS = ROOT_DIR / "datasets/subway-surfers/runs/gpu-finetune-50e-w0-20261027/weights/best.pt"
BENCHMARK_WEIGHTS = ROOT_DIR / "datasets/subway-surfers/runs/benchmark-real/weights/best.pt"
WEIGHTS_PATH = (
    MUMU_FINETUNED_WEIGHTS
    if MUMU_FINETUNED_WEIGHTS.is_file()
    else (GPU_BEST_WEIGHTS if GPU_BEST_WEIGHTS.is_file() else BENCHMARK_WEIGHTS)
)
COIN_WEIGHTS_PATH = ROOT_DIR / "datasets/subway-surfers-coin-hero/runs/coin-hero-45e/weights/best.pt"


def configure_console():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def check_runtime(weights_path: Path = WEIGHTS_PATH) -> bool:
    problems = []
    if sys.platform != "win32":
        problems.append("AR Mask requires Windows.")
    for name in ("cv2", "mss", "pyautogui", "win32api", "tkinter", "ultralytics", "lap"):
        try:
            importlib.import_module(name)
        except (ImportError, OSError, RuntimeError) as exc:
            problems.append(f"{name}: {exc}")
    if not weights_path.is_file():
        problems.append(f"Model weights not found: {weights_path}")
    print(f"[INFO] Python: {sys.executable}")
    print(f"[INFO] Weights: {weights_path}")
    if problems:
        for problem in problems:
            print(f"[ERROR] {problem}", file=sys.stderr)
        print('[HINT] Install desktop dependencies: python -m pip install -e ".[desktop,tracking]"',
              file=sys.stderr)
        return False
    print("[OK] Desktop dependencies and model file are present.")
    return True


def _prune_mumu_runs(runs_root: Path, *, max_runs: int = 3) -> None:
    if not runs_root.is_dir():
        return
    import shutil
    dirs = sorted((p for p in runs_root.iterdir() if p.is_dir()), key=lambda p: p.name)
    for stale in dirs[:-max_runs] if max_runs > 0 else dirs:
        shutil.rmtree(stale, ignore_errors=True)


def _save_crash_snapshot(
    crashes_root: Path,
    crash_index: int,
    crash_frame: int,
    frames: list,
    *,
    raw_frames: list | None = None,
    max_crashes: int = 16,
) -> Path:
    """Persist annotated and clean pre-crash frames in an isolated directory that won't be evicted."""
    import cv2

    crashes_root.mkdir(parents=True, exist_ok=True)
    _prune_mumu_runs(crashes_root, max_runs=max(1, max_crashes - 1))
    crash_dir = crashes_root / f"crash_{crash_index:03d}_f{crash_frame:05d}"
    crash_dir.mkdir(parents=True, exist_ok=True)
    for frame_idx, vis in frames:
        cv2.imwrite(str(crash_dir / f"frame_{frame_idx:05d}.jpg"), vis, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if raw_frames:
        raw_dir = crash_dir / "raw"
        raw_dir.mkdir(parents=True, exist_ok=True)
        for frame_idx, raw in raw_frames:
            cv2.imwrite(str(raw_dir / f"frame_{frame_idx:05d}.jpg"), raw, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return crash_dir


def is_mumu_play_screen(frame, mapper) -> bool:
    """Detect the Subway Surfers end-of-run/menu screen with bottom green PLAY + blue HOME buttons."""
    if frame is None or not hasattr(frame, "shape") or mapper.is_ready():
        return False
    h, w = frame.shape[:2]
    if h < 120 or w < 80:
        return False
    import cv2

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    play = hsv[int(h * 0.90):int(h * 0.955), int(w * 0.62):int(w * 0.93)]
    home = hsv[int(h * 0.90):int(h * 0.955), int(w * 0.05):int(w * 0.24)]
    if play.size == 0 or home.size == 0:
        return False
    green_ratio = float(
        ((play[:, :, 0] >= 35) & (play[:, :, 0] <= 80) & (play[:, :, 1] >= 80) & (play[:, :, 2] >= 60)).mean()
    )
    blue_ratio = float(
        ((home[:, :, 0] >= 95) & (home[:, :, 0] <= 128) & (home[:, :, 1] >= 80) & (home[:, :, 2] >= 60)).mean()
    )
    return green_ratio >= 0.40 and blue_ratio >= 0.35


def is_mumu_save_me_screen(frame, mapper) -> bool:
    """Detect the Subway Surfers post-crash 'Save Me / 繼續嗎？' countdown modal."""
    if frame is None or not hasattr(frame, "shape") or mapper.is_ready():
        return False
    h, w = frame.shape[:2]
    if h < 120 or w < 80:
        return False
    import cv2

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    card_top = hsv[int(h * 0.34):int(h * 0.45), int(w * 0.15):int(w * 0.78)]
    blue_key = hsv[int(h * 0.49):int(h * 0.55), int(w * 0.25):int(w * 0.70)]
    green_ad = hsv[int(h * 0.595):int(h * 0.655), int(w * 0.20):int(w * 0.62)]
    bottom_dark = hsv[int(h * 0.78):int(h * 0.92), int(w * 0.10):int(w * 0.55)]
    if card_top.size == 0 or blue_key.size == 0 or green_ad.size == 0 or bottom_dark.size == 0:
        return False
    white_ratio = float(((card_top[:, :, 1] <= 38) & (card_top[:, :, 2] >= 165)).mean())
    blue_ratio = float(
        ((blue_key[:, :, 0] >= 92) & (blue_key[:, :, 0] <= 122)
         & (blue_key[:, :, 1] >= 90) & (blue_key[:, :, 2] >= 70)).mean()
    )
    green_ratio = float(
        ((green_ad[:, :, 0] >= 35) & (green_ad[:, :, 0] <= 80)
         & (green_ad[:, :, 1] >= 80) & (green_ad[:, :, 2] >= 70)).mean()
    )
    gray_ratio = float(
        ((green_ad[:, :, 1] <= 35) & (green_ad[:, :, 2] >= 90) & (green_ad[:, :, 2] <= 210)).mean()
    )
    dark_v = float(bottom_dark[:, :, 2].mean())
    return (
        white_ratio >= 0.45
        and blue_ratio >= 0.55
        and (green_ratio >= 0.35 or gray_ratio >= 0.40)
        and dark_v <= 65.0
    )


def is_mumu_ad_unavailable_screen(frame, mapper) -> bool:
    """Detect the '廣告目前不可用' blue popup with top-right red close (X) button."""
    if frame is None or not hasattr(frame, "shape") or mapper.is_ready():
        return False
    h, w = frame.shape[:2]
    if h < 120 or w < 80:
        return False
    import cv2

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    blue_top = hsv[int(h * 0.325):int(h * 0.42), int(w * 0.12):int(w * 0.85)]
    blue_mid = hsv[int(h * 0.43):int(h * 0.56), int(w * 0.12):int(w * 0.35)]
    red_x = hsv[int(h * 0.30):int(h * 0.34), int(w * 0.88):int(w * 0.95)]
    bottom_dark = hsv[int(h * 0.78):int(h * 0.92), int(w * 0.10):int(w * 0.55)]
    if blue_top.size == 0 or blue_mid.size == 0 or red_x.size == 0 or bottom_dark.size == 0:
        return False
    top_blue = float(
        ((blue_top[:, :, 0] >= 95) & (blue_top[:, :, 0] <= 122)
         & (blue_top[:, :, 1] >= 90) & (blue_top[:, :, 2] >= 90)).mean()
    )
    mid_blue = float(
        ((blue_mid[:, :, 0] >= 95) & (blue_mid[:, :, 0] <= 122)
         & (blue_mid[:, :, 1] >= 90) & (blue_mid[:, :, 2] >= 90)).mean()
    )
    red_btn = float(
        (((red_x[:, :, 0] <= 10) | (red_x[:, :, 0] >= 165))
         & (red_x[:, :, 1] >= 120) & (red_x[:, :, 2] >= 120)).mean()
    )
    dark_v = float(bottom_dark[:, :, 2].mean())
    return top_blue >= 0.50 and mid_blue >= 0.60 and red_btn >= 0.20 and dark_v <= 65.0


def _render_debug_frame(frame, mapper, entities, decision, fps: float):
    import cv2

    vis = frame.copy()
    h, w = vis.shape[:2]
    hy = int(mapper.horizon_y * h)
    ny = int(mapper.near_y * h)
    lb_far, rb_far = mapper.get_lane_boundaries(mapper.horizon_y)
    lb_near, rb_near = mapper.get_lane_boundaries(mapper.near_y)
    cv2.line(vis, (int(lb_far * w), hy), (int(lb_near * w), ny), (255, 176, 0), 2)
    cv2.line(vis, (int(rb_far * w), hy), (int(rb_near * w), ny), (255, 176, 0), 2)
    for ent in entities:
        x1, y1, x2, y2 = ent.box
        color = (0, 0, 255) if ent.is_lethal else (
            (0, 145, 255) if ent.is_jump else (
                (251, 64, 224) if ent.is_roll else (
                    (0, 214, 255) if ent.is_coin else (255, 229, 0)
                )
            )
        )
        cv2.rectangle(vis, (x1, y1), (x2, y2), color, 2)
        cv2.putText(vis, f"{ent.name} {ent.confidence:.2f}", (x1, max(16, y1 - 4)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)
    cv2.rectangle(vis, (0, 0), (w, 54), (16, 20, 30), -1)
    th = [round(x, 2) for x in decision.lane_threats]
    cv2.putText(
        vis,
        f"L:{decision.source_lane}->{decision.target_lane} {decision.action} sent={decision.dispatched} {th}",
        (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 230, 118) if not decision.blocked else (68, 23, 255), 1, cv2.LINE_AA,
    )
    cv2.putText(
        vis,
        f"FPS:{fps:.1f} ready={mapper.is_ready()} {decision.reason[:42]}",
        (8, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1, cv2.LINE_AA,
    )
    return vis


def run_ar_session(resnip: bool = False, auto_start_autopilot: bool = True, *,
                   auto_mumu: bool = False, use_adb: bool | None = None,
                   record: bool | None = None, auto_restart: bool = False,
                   initial_lane: int = 1, max_frames: int | None = None,
                   start_delay: float = 3.0, weights_path: Path = WEIGHTS_PATH,
                   coin_weights_path: Path | None = COIN_WEIGHTS_PATH if COIN_WEIGHTS_PATH.is_file() else None):
    from runner_agent import (
        MssScreenCapture, RunnerDetector, PerspectiveMapper,
        SubwayDecisionEngine, KeyboardActionController, SubwayARMask, DecisionConfig,
    )

    while True:
        capture = None
        ar_mask = None
        controller = None
        record_file = None
        re_snip = False
        try:
            print("[AR] 地铁跑酷战术目镜启动。F8 开关控制，F9 重新框选，F10 连拍砖墙/难例，ESC 退出。")
            saved_roi = MssScreenCapture.load_saved_roi()
            if auto_mumu:
                capture = MssScreenCapture.from_mumu_window()
                if capture is None:
                    print("[WARN] 未检测到桌面上的 MuMu / 地铁跑酷窗口，转为手动框选。")
                    capture = MssScreenCapture.visual_snip_selection()
            elif resnip or saved_roi is None:
                capture = MssScreenCapture.visual_snip_selection()
            else:
                capture = MssScreenCapture(region=saved_roi)
            region = capture.region
            print(f"[INFO] ROI: {region} (使用 --mumu 自动锁定并实时跟随 MuMu 窗口，或 --resnip 手动框选)")
            aux_weights = coin_weights_path if (coin_weights_path is not None and Path(coin_weights_path).is_file()) else None
            detector = RunnerDetector(
                weights_path=weights_path, conf_threshold=0.22, imgsz=640, tracking=True,
                aux_weights_path=aux_weights, aux_stride=2 if auto_mumu else 1,
            )
            detector.warmup()
            mapper = PerspectiveMapper(ready_timeout_seconds=0.80 if auto_mumu else 0.35)
            coin_enabled = aux_weights is not None
            decision_cfg = (
                DecisionConfig(
                    lane_change_seconds=0.22,
                    lethal_trigger_y=0.40,
                    jump_trigger_y=0.58,
                    roll_trigger_y=0.58,
                    dual_barrier_trigger_y=0.50,
                    single_lane_lethal_confirmation_seconds=0.04,
                    uncertain_lethal_confirmation_seconds=0.10,
                    coin_chase_enabled=coin_enabled,
                    coin_max_lane_threat=0.05,
                    coin_max_any_threat=0.35,
                    coin_switch_min_gain=2.5,
                    coin_cooldown_seconds=1.4,
                    player_min_confidence=0.44,
                    allow_corridor_barrier_vertical=True,
                    allow_double_lane_escape=True,
                    allow_vertical_during_lateral=True,
                )
                if auto_mumu
                else DecisionConfig(coin_chase_enabled=coin_enabled, allow_corridor_barrier_vertical=True)
            )
            engine = SubwayDecisionEngine(
                mapper=mapper,
                config=decision_cfg,
                initial_lane=initial_lane,
            )
            adb_enabled = auto_mumu if use_adb is None else use_adb
            if adb_enabled:
                from runner_agent import AdbTouchController
                controller = AdbTouchController.auto_connect(cooldown_seconds=0.13, swipe_duration_ms=22)
                if controller is not None:
                    print(
                        f"[INFO] 已直连 MuMu ADB 触控通道: {controller.serial} "
                        f"({controller.screen_w}x{controller.screen_h}) -> 绕过桌面按键拦截，原生划屏注入！"
                    )
                else:
                    print("[WARN] 未连上 MuMu ADB，回退到 Win32 硬件按键注入。")
            if controller is None:
                controller = KeyboardActionController(cooldown_seconds=0.20)
            names = detector.model.names
            class_names = {str(n).lower() for n in (names.values() if isinstance(names, dict) else names)}
            if aux_weights is not None:
                print(f"[INFO] 已挂载金币/人物专精模型: {Path(aux_weights).name} (安全优先贪金已开启)")
            elif not class_names & engine.PLAYER_CLASSES:
                print("[WARN] 当前模型没有人物类别：车道按已派发指令估计，不能确认被障碍挡回。")
                print("[INFO] 请从指定车道启动；默认中道，可用 --initial-lane 修改。")

            from collections import deque

            record_enabled = (auto_mumu if record is None else record) and max_frames is None
            record_dir = None
            saved_jpgs = None
            active_history = deque(maxlen=40) if max_frames is None else None
            burst_root = ROOT_DIR / "datasets" / "mumu-manual-bursts"
            burst_dir = None
            burst_remaining = 0
            crash_count = 0
            if record_enabled:
                runs_root = ROOT_DIR / "artifacts" / "mumu_runs"
                runs_root.mkdir(parents=True, exist_ok=True)
                _prune_mumu_runs(runs_root, max_runs=3)
                run_tag = time.strftime("%Y%m%d_%H%M%S")
                record_dir = runs_root / run_tag
                record_dir.mkdir(parents=True, exist_ok=True)
                (record_dir / "raw").mkdir(parents=True, exist_ok=True)
                record_file = (record_dir / "decisions.jsonl").open("w", encoding="utf-8")
                saved_jpgs = deque(maxlen=1500)
                print(
                    f"[INFO] 自动录屏与回溯日志已开启 (最多保留3局/每局1500帧，失败自动冻结死前帧到 crashes/): {record_dir}"
                )

            if auto_start_autopilot and start_delay:
                print(f"[INFO] {start_delay:g} 秒后开启按键；请切回游戏并激活焦点。")
                time.sleep(start_delay)
            ar_mask = SubwayARMask(region=region, mapper=mapper)
            ar_mask.autopilot_enabled = auto_start_autopilot
            print(f"[OK] AR 已启动，自动控制: {'ON' if auto_start_autopilot else 'OFF'}")

            frame_count = 0
            fps_count = 0
            fps_start = time.monotonic()
            last_window_sync = fps_start
            fps = 0.0
            last_status_note = None
            menu_since = None
            save_me_since = None
            ad_unavail_since = None
            last_skip_save_me_at = float("-inf")
            last_close_ad_at = float("-inf")
            last_restart_at = float("-inf")
            mumu_visible = True
            was_occluded = False
            menu_seen_recently = False
            opening_grace_until = 0.0
            run_active = False
            ready_streak = 0
            crash_not_ready_since = None
            crash_start_frame = None
            while ar_mask.poll_hotkeys():
                if not auto_start_autopilot:
                    ar_mask.autopilot_enabled = False
                now_ts = time.monotonic()
                if auto_mumu and now_ts - last_window_sync >= 0.15:
                    last_window_sync = now_ts
                    if capture.refresh_mumu_window() is True:
                        ar_mask.update_region(capture.region)
                    mumu_visible = capture.is_mumu_window_visible()
                if auto_mumu and not mumu_visible:
                    if not was_occluded:
                        was_occluded = True
                        print("[PAUSE] MuMu 窗口被其他窗口遮挡，暂停识图录制与自动按键。")
                    time.sleep(0.06)
                    continue
                if was_occluded:
                    was_occluded = False
                    print("[RESUME] MuMu 窗口已切回前台，恢复识图与自动控制。")
                captured_at = time.monotonic()
                frame = capture.grab()
                entities, _ = detector.detect(frame)
                latency_ms = (time.monotonic() - captured_at) * 1000.0
                decision = engine.evaluate(entities, captured_at=captured_at, frame=frame)
                on_ad_unavail = is_mumu_ad_unavailable_screen(frame, mapper) if auto_mumu else False
                on_save_me = (
                    is_mumu_save_me_screen(frame, mapper)
                    if (auto_mumu and not on_ad_unavail)
                    else False
                )
                on_play_menu = (
                    is_mumu_play_screen(frame, mapper)
                    if (auto_mumu and not on_ad_unavail and not on_save_me)
                    else False
                )
                if on_ad_unavail:
                    if ad_unavail_since is None:
                        ad_unavail_since = now_ts
                else:
                    ad_unavail_since = None
                if on_save_me:
                    if save_me_since is None:
                        save_me_since = now_ts
                else:
                    save_me_since = None
                if on_play_menu:
                    if menu_since is None:
                        menu_since = now_ts
                else:
                    menu_since = None

                on_modal = on_play_menu or on_save_me or on_ad_unavail
                if auto_mumu:
                    if on_modal:
                        menu_seen_recently = True
                    if mapper.is_ready() and not on_modal:
                        ready_streak += 1
                        if ready_streak >= 8:
                            run_active = True
                        if menu_seen_recently:
                            engine.reset(initial_lane=initial_lane)
                            opening_grace_until = now_ts + 0.75
                            menu_seen_recently = False
                            print("[SYNC] 检测到新局开场切换，等待 0.75s 镜头落位后接管。")
                        crash_not_ready_since = None
                        crash_start_frame = None
                    else:
                        ready_streak = 0
                        if run_active:
                            if crash_not_ready_since is None:
                                crash_not_ready_since = now_ts
                                crash_start_frame = frame_count
                            ad_confirmed = on_ad_unavail and (ad_unavail_since is not None and now_ts - ad_unavail_since >= 0.20)
                            save_me_confirmed = on_save_me and (save_me_since is not None and now_ts - save_me_since >= 0.20)
                            menu_confirmed = on_play_menu and (menu_since is not None and now_ts - menu_since >= 0.25)
                            lost_road = now_ts - crash_not_ready_since >= 2.8
                            if ad_confirmed or save_me_confirmed or menu_confirmed or lost_road:
                                c_frame = crash_start_frame if crash_start_frame is not None else frame_count
                                crash_count += 1
                                trigger_src = (
                                    "广告不可用弹窗" if ad_confirmed else (
                                        "繼續嗎弹窗" if save_me_confirmed else (
                                            "结算主页" if menu_confirmed else "丢轨超时"
                                        )
                                    )
                                )
                                if record_dir is not None and active_history:
                                    pre_items = [
                                        (idx, raw, ents, dec)
                                        for idx, raw, ents, dec in active_history
                                        if idx <= c_frame + 2
                                    ][-24:]
                                    pre_frames = [
                                        (idx, _render_debug_frame(raw, mapper, ents, dec, fps))
                                        for idx, raw, ents, dec in pre_items
                                    ]
                                    pre_raw = [(idx, raw) for idx, raw, _, _ in pre_items]
                                    if pre_frames:
                                        c_dir = _save_crash_snapshot(
                                            record_dir / "crashes", crash_count, c_frame, pre_frames,
                                            raw_frames=pre_raw,
                                        )
                                        print(
                                            f"[CRASH] 判定本局结束/失败 ({trigger_src}, 起于帧 f={c_frame:05d})，"
                                            f"已冻结死前 {len(pre_frames)} 帧 -> {c_dir}"
                                        )
                                    active_history.clear()
                                else:
                                    print(f"[CRASH] 判定本局结束/失败 ({trigger_src}, 起于帧 f={c_frame:05d})。")
                                run_active = False
                                menu_seen_recently = True
                                crash_not_ready_since = None
                                crash_start_frame = None
                if on_ad_unavail and auto_restart and ar_mask.autopilot_enabled:
                    if ad_unavail_since is not None and now_ts - ad_unavail_since >= 0.25 and now_ts - last_close_ad_at >= 2.5:
                        if hasattr(controller, "tap"):
                            controller.tap(0.915, 0.320)
                        else:
                            import pyautogui
                            pyautogui.press("y")
                        last_close_ad_at = now_ts
                        print("[AD-CLOSE] 检测到「廣告目前不可用」弹窗，关闭返回结算页！")
                elif on_save_me and auto_restart and ar_mask.autopilot_enabled:
                    if save_me_since is not None and now_ts - save_me_since >= 0.25 and now_ts - last_skip_save_me_at >= 2.5:
                        if hasattr(controller, "tap"):
                            controller.tap(0.36, 0.82)
                        else:
                            import pyautogui
                            pyautogui.press("x")
                        last_skip_save_me_at = now_ts
                        print("[CRASH-SKIP] 检测到「繼續嗎？」弹窗，轻点空白区跳过倒计时直达首页！")
                elif on_play_menu and auto_restart and ar_mask.autopilot_enabled:
                    if menu_since is not None and now_ts - menu_since >= 0.6 and now_ts - last_restart_at >= 4.0:
                        if hasattr(controller, "tap"):
                            controller.tap(0.77, 0.92)
                        else:
                            import pyautogui
                            pyautogui.press("space")
                        engine.reset(initial_lane=initial_lane)
                        last_restart_at = now_ts
                        menu_since = None
                        menu_seen_recently = True
                        run_active = False
                        ready_streak = 0
                        print("[RESTART] 检测到本局结束（结算页），自动点击「遊玩」重开下一局！")
                in_opening_grace = auto_mumu and now_ts < opening_grace_until
                if in_opening_grace:
                    engine.reset(initial_lane=initial_lane)
                sent = (
                    controller.execute(decision.action)
                    if (ar_mask.autopilot_enabled and not in_opening_grace and not on_modal)
                    else False
                )
                engine.acknowledge(decision, sent)
                if decision.action != "NOOP":
                    print(
                        f"[ACT] {decision.action:12s} sent={sent} "
                        f"lane={decision.source_lane}->{decision.target_lane} "
                        f"threats={[round(x, 2) for x in decision.lane_threats]} | {decision.reason}"
                    )
                    last_status_note = None
                    blocked_changed = False
                elif decision.blocked and decision.reason != last_status_note:
                    print(f"[BLOCK] {decision.reason} | threats={[round(x, 2) for x in decision.lane_threats]}")
                    last_status_note = decision.reason
                    blocked_changed = True
                else:
                    blocked_changed = False

                if active_history is not None and not on_modal and (mapper.is_ready() or run_active):
                    active_history.append((frame_count, frame.copy(), list(entities), decision))

                if getattr(ar_mask, "capture_burst_requested", False) is True:
                    ar_mask.capture_burst_requested = False
                    if not on_modal:
                        import cv2

                        burst_tag = time.strftime("%Y%m%d_%H%M%S") + f"_f{frame_count:05d}"
                        burst_dir = burst_root / burst_tag
                        (burst_dir / "raw").mkdir(parents=True, exist_ok=True)
                        (burst_dir / "preview").mkdir(parents=True, exist_ok=True)
                        seeded = 0
                        if active_history:
                            for idx, raw, ents, dec in list(active_history)[-12::2]:
                                ok_r, buf_r = cv2.imencode(".jpg", raw, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
                                if ok_r:
                                    (burst_dir / "raw" / f"frame_{idx:05d}.jpg").write_bytes(buf_r.tobytes())
                                vis_b = _render_debug_frame(raw, mapper, ents, dec, fps)
                                ok_v, buf_v = cv2.imencode(".jpg", vis_b, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
                                if ok_v:
                                    (burst_dir / "preview" / f"frame_{idx:05d}.jpg").write_bytes(buf_v.tobytes())
                                seeded += 1
                        burst_remaining = 28
                        if hasattr(ar_mask, "set_status_banner"):
                            ar_mask.set_status_banner("F10 连拍取样中 (2.5s)...", 2.5)
                        print(f"[BOOKMARK] F10 触发主动连拍 (先追溯 {seeded} 帧，再续拍 ~2.5s): {burst_dir}")

                if burst_remaining > 0 and burst_dir is not None:
                    if on_modal:
                        burst_remaining = 0
                    else:
                        if burst_remaining % 2 == 0 or decision.action != "NOOP":
                            import cv2

                            ok_r, buf_r = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
                            if ok_r:
                                (burst_dir / "raw" / f"frame_{frame_count:05d}.jpg").write_bytes(buf_r.tobytes())
                            vis_b = _render_debug_frame(frame, mapper, entities, decision, fps)
                            ok_v, buf_v = cv2.imencode(".jpg", vis_b, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
                            if ok_v:
                                (burst_dir / "preview" / f"frame_{frame_count:05d}.jpg").write_bytes(buf_v.tobytes())
                        burst_remaining -= 1
                        if burst_remaining == 0:
                            saved_total = len(list((burst_dir / "raw").glob("*.jpg")))
                            print(f"[BOOKMARK] F10 本波连拍完成，共保存 {saved_total} 张纯净帧 -> {burst_dir}")

                if record_dir is not None and record_file is not None and not on_modal:
                    import json as _json
                    record_file.write(_json.dumps({
                        "frame": frame_count,
                        "t": round(captured_at, 3),
                        "action": decision.action,
                        "sent": bool(sent),
                        "source_lane": decision.source_lane,
                        "target_lane": decision.target_lane,
                        "blocked": bool(decision.blocked),
                        "threats": [round(float(x), 3) for x in decision.lane_threats],
                        "reason": decision.reason,
                        "mapper_ready": bool(mapper.is_ready()),
                        "detections": [
                            {"name": e.name, "conf": round(e.confidence, 2), "box": list(e.box)}
                            for e in entities
                        ],
                    }, ensure_ascii=False) + "\n")
                    if decision.action != "NOOP" or blocked_changed or frame_count % 8 == 0:
                        import cv2
                        img_path = record_dir / f"frame_{frame_count:05d}.jpg"
                        raw_path = record_dir / "raw" / f"frame_{frame_count:05d}.jpg"
                        if saved_jpgs is not None and len(saved_jpgs) == saved_jpgs.maxlen:
                            oldest = saved_jpgs.popleft()
                            oldest.unlink(missing_ok=True)
                            (record_dir / "raw" / oldest.name).unlink(missing_ok=True)
                        vis = _render_debug_frame(frame, mapper, entities, decision, fps)
                        cv2.imwrite(str(img_path), vis, [cv2.IMWRITE_JPEG_QUALITY, 80])
                        cv2.imwrite(str(raw_path), frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
                        if saved_jpgs is not None:
                            saved_jpgs.append(img_path)

                frame_count += 1
                fps_count += 1
                elapsed = time.monotonic() - fps_start
                if elapsed >= 0.5:
                    fps = fps_count / elapsed
                    fps_count = 0
                    fps_start = time.monotonic()
                ar_mask.render(entities, decision, fps=fps, latency_ms=latency_ms)
                if max_frames is not None and frame_count >= max_frames:
                    print(f"[OK] Completed {frame_count} frames; input enabled: {ar_mask.autopilot_enabled}")
                    break
            re_snip = ar_mask.resnip_requested
        finally:
            if record_file is not None:
                record_file.close()
            if controller is not None and hasattr(controller, "close"):
                controller.close()
            if ar_mask is not None:
                ar_mask.close()
            if capture is not None:
                capture.close()
        if not re_snip:
            print("[OK] AR 会话已关闭。")
            return
        resnip = True
        auto_mumu = False


def main(argv=None):
    configure_console()
    parser = argparse.ArgumentParser(description="Subway Surfers Tactical AR Mask")
    parser.add_argument("--resnip", action="store_true", help="Select a new screen ROI")
    parser.add_argument("--mumu", action="store_true", help="Auto-detect and follow MuMu / Subway Surfers window")
    parser.add_argument("--adb", dest="use_adb", action="store_true", default=None, help="Force MuMu ADB touch swipes")
    parser.add_argument("--no-adb", dest="use_adb", action="store_false", help="Disable ADB touch swipes and use keyboard keys")
    parser.add_argument("--record", dest="record", action="store_true", default=None, help="Save annotated frames and decisions.jsonl")
    parser.add_argument("--no-record", dest="record", action="store_false", help="Disable debug frame recording")
    parser.add_argument("--auto-restart", action="store_true", help="Automatically tap PLAY on end-of-run screen")
    parser.add_argument("--no-autopilot", action="store_true", help="Vision only; send no keys")
    parser.add_argument("--check-runtime", action="store_true", help="Check dependencies and weights, then exit")
    parser.add_argument("--initial-lane", choices=("left", "center", "right"), default="center")
    parser.add_argument("--max-frames", type=int, help="Exit after this many frames (diagnostics)")
    parser.add_argument("--start-delay", type=float, default=3.0, help="Seconds to focus the game before control")
    parser.add_argument("--weights", type=Path, default=WEIGHTS_PATH)
    parser.add_argument("--coin-weights", type=Path, default=COIN_WEIGHTS_PATH if COIN_WEIGHTS_PATH.is_file() else None)
    parser.add_argument("--no-coins", action="store_true", help="Disable auxiliary coin/character model and coin chasing")
    args = parser.parse_args(argv)
    if args.max_frames is not None and args.max_frames < 1:
        parser.error("--max-frames must be positive")
    if args.start_delay < 0:
        parser.error("--start-delay cannot be negative")
    if not check_runtime(args.weights):
        return 1
    if args.check_runtime:
        return 0
    try:
        run_ar_session(
            resnip=args.resnip, auto_start_autopilot=not args.no_autopilot,
            auto_mumu=args.mumu, use_adb=args.use_adb, record=args.record,
            auto_restart=args.auto_restart,
            initial_lane=("left", "center", "right").index(args.initial_lane),
            max_frames=args.max_frames, start_delay=args.start_delay, weights_path=args.weights,
            coin_weights_path=None if args.no_coins else args.coin_weights)
    except KeyboardInterrupt:
        print("[INFO] Interrupted by user.")
        return 130
    except Exception as exc:
        print(f"[ERROR] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
