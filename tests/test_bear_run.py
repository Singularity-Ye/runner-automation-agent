"""Unit and real-frame sanity tests for the decoupled Bear Run autopilot stack."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from runner_agent.bear import (
    BearRunPlanner,
    BoardwalkMapper,
    classify_bear_screen,
    observe_bear_airborne,
    observe_bear_lane,
)
from runner_agent.control.adb_touch import AdbTouchController
from runner_agent.perception.detector import (
    COIN_CLASSES,
    JUMP_CLASSES,
    LETHAL_CLASSES,
    MUSHROOM_CLASSES,
    PLAYER_CLASSES,
    POWERUP_CLASSES,
    ROLL_CLASSES,
)
from runner_agent.perception.schema import ObstacleEntity


def _ent(
    name: str,
    cx: float,
    by: float,
    w: float = 0.14,
    conf: float = 0.90,
    box: tuple[int, int, int, int] = (0, 0, 10, 10),
) -> ObstacleEntity:
    low = name.lower()
    return ObstacleEntity(
        name=name,
        cls_id=0,
        confidence=conf,
        box=box,
        norm_bottom_y=by,
        norm_center_x=cx,
        norm_w=w,
        is_lethal=low in LETHAL_CLASSES,
        is_jump=low in JUMP_CLASSES,
        is_roll=low in ROLL_CLASSES,
        is_coin=low in COIN_CLASSES,
        is_player=low in PLAYER_CLASSES,
        is_mushroom=low in MUSHROOM_CLASSES,
        is_powerup=low in POWERUP_CLASSES,
    )


class BearRunUnitTests(unittest.TestCase):
    def test_detector_semantic_sets_include_all_bear_classes(self):
        self.assertTrue({"block", "tiger", "excavator"} <= LETHAL_CLASSES)
        self.assertTrue({"jump_barrier", "ground_hazard"} <= JUMP_CLASSES)
        self.assertIn("roll_barrier", ROLL_CLASSES)
        self.assertIn("mushroom", MUSHROOM_CLASSES)
        self.assertTrue({"tiger_egg", "chest", "glider"} <= POWERUP_CLASSES)
        self.assertTrue({"bear_run", "bear_air", "bear_roll"} <= PLAYER_CLASSES)
        self.assertIn("coin", COIN_CLASSES)

    def test_boardwalk_mapper_lanes_and_footprints(self):
        mapper = BoardwalkMapper()
        self.assertEqual(mapper.classify_lane(0.25, 0.55), 0)
        self.assertEqual(mapper.classify_lane(0.50, 0.55), 1)
        self.assertEqual(mapper.classify_lane(0.75, 0.55), 2)
        # 2-lane excavator on left+center leaves lane 2 open
        self.assertEqual(mapper.occupied_lanes(0.36, 0.55, 0.36), (0, 1))
        # 3-lane wide rolling log / pit covers all 3 lanes
        self.assertEqual(mapper.occupied_lanes(0.50, 0.65, 0.85), (0, 1, 2))

    def test_boardwalk_mapper_fits_real_bear_images_if_present(self):
        samples = [
            ROOT / "datasets/bear-run/seed_v1/images/bear_00350.jpg",
            ROOT / "datasets/bear-run/seed_v1/images/bear_02816.jpg",
        ]
        existing = [p for p in samples if p.is_file()]
        if not existing:
            self.skipTest("Seed images not present in workspace")
        for p in existing:
            im = cv2.imread(str(p))
            mapper = BoardwalkMapper()
            self.assertTrue(mapper.update(im, now=1.0), f"Failed boardwalk fit on {p.name}")
            self.assertTrue(mapper.is_ready(now=1.1))

    def test_screen_classifier_synthetic_and_real_frames(self):
        # Synthetic revive screen
        revive = np.full((640, 360, 3), 60, dtype=np.uint8)
        revive[490:535, 40:155] = (45, 190, 50)   # green pill
        revive[490:535, 210:325] = (210, 140, 30)  # blue pill
        self.assertEqual(classify_bear_screen(revive), "revive")

        # Synthetic score screen
        score = np.full((640, 360, 3), 50, dtype=np.uint8)
        score[580:625, 115:245] = (35, 195, 225)   # yellow restart button
        self.assertEqual(classify_bear_screen(score), "score")

        # Real capture frames if present on disk
        raw = ROOT / "datasets/bear-run/raw_capture/20261129_203432"
        real_cases = [
            (ROOT / "datasets/bear-run/seed_v1/images/bear_00350.jpg", "play"),
            (raw / "sampled/frame_00780.jpg", "revive"),
            (raw / "sampled/frame_00830.jpg", "score"),
            (raw / "sampled/frame_00850.jpg", "home"),
            (raw / "sampled/frame_02030.jpg", "canyon_vine"),
            (ROOT / "datasets/bear-run/seed_v2_prelabeled/images/bear_00440.jpg", "play"),
        ]
        for path, expected in real_cases:
            if path.is_file():
                self.assertEqual(classify_bear_screen(cv2.imread(str(path))), expected, f"Mismatch on {path.name}")

    def test_planner_dodges_blocks_jumps_logs_and_chases_safe_mushrooms(self):
        planner = BearRunPlanner()
        # 1. Center lethal block -> dodge to open adjacent lane
        d1 = planner.decide([_ent("block", 0.50, 0.52, 0.14)], now=10.0)
        self.assertIn(d1.action, ("LEFT", "RIGHT"))

        # 2. 3-lane rolling log / gopher pit (including close by=0.80 right at feet) -> UP, while behind y=0.88 -> NOOP
        d2 = planner.decide([_ent("jump_barrier", 0.50, 0.60, 0.85)], now=12.0)
        self.assertEqual(d2.action, "UP")
        d2_close = planner.decide([_ent("jump_barrier", 0.50, 0.80, 0.90)], now=13.0)
        self.assertEqual(d2_close.action, "UP")
        d2_behind = planner.decide([_ent("jump_barrier", 0.50, 0.88, 0.90)], now=13.5)
        self.assertEqual(d2_behind.action, "NOOP")

        # 3. Bear_02816 timing: tiger closest in lane 0, distant rocks in lanes 1 & 2 -> step to lane 1
        planner.ego_lane = 0
        d3 = planner.decide(
            [
                _ent("tiger", 0.30, 0.50, 0.14),
                _ent("block", 0.50, 0.36, 0.12),
                _ent("block", 0.72, 0.42, 0.12),
            ],
            now=15.0,
        )
        self.assertEqual(d3.action, "RIGHT")
        self.assertEqual(d3.target_lane, 1)

        # 4. Roll barrier in ego lane with both neighbors blocked -> DOWN
        planner.ego_lane = 1
        d4 = planner.decide(
            [
                _ent("block", 0.25, 0.42, 0.14),
                _ent("roll_barrier", 0.50, 0.61, 0.14),
                _ent("block", 0.75, 0.42, 0.14),
            ],
            now=18.0,
        )
        self.assertEqual(d4.action, "DOWN")

        # 5. Mushroom in adjacent lane with clear track -> chase cleanly
        planner.ego_lane = 1
        d5 = planner.decide([_ent("mushroom", 0.25, 0.48, 0.18)], now=21.0)
        self.assertEqual(d5.action, "LEFT")
        self.assertEqual(d5.reason, "chase_mushroom")

        # 6. Mushroom STILL chased if block sits BEHIND it (launching Bear over), but NOT if block sits IN FRONT of it
        planner.ego_lane = 1
        d6_rear = planner.decide(
            [_ent("mushroom", 0.75, 0.48, 0.18), _ent("block", 0.75, 0.38, 0.14)],
            now=25.0,
        )
        self.assertEqual(d6_rear.action, "RIGHT")
        self.assertEqual(d6_rear.reason, "chase_mushroom")
        d6_front = BearRunPlanner().decide(
            [_ent("mushroom", 0.75, 0.42, 0.18), _ent("block", 0.75, 0.52, 0.14)],
            now=25.5,
        )
        self.assertEqual(d6_front.action, "NOOP")

        # 7. Single-lane jump_barrier at mid-range jumps UP rather than sidestepping
        planner.ego_lane = 0
        d7 = planner.decide([_ent("jump_barrier", 0.50, 0.58, 0.72)], now=28.0)
        self.assertEqual(d7.action, "UP")
        self.assertEqual(d7.reason, "jump_jump_barrier")

        # 8. Mushroom already in ego_lane + adjacent ground_hazard -> NOOP (stay on mushroom, no needless dodge)
        planner.ego_lane = 0
        d8 = planner.decide(
            [
                _ent("mushroom", 0.30, 0.38, 0.24),
                _ent("ground_hazard", 0.62, 0.39, 0.08),
            ],
            now=31.0,
        )
        self.assertEqual(d8.action, "NOOP")

        # 9. Early jump_barrier and roll_barrier triggers at y=0.46 (pre-ADB-lag anticipation)
        planner.ego_lane = 1
        d9_jump = planner.decide([_ent("jump_barrier", 0.50, 0.46, 0.14)], now=34.0)
        self.assertEqual(d9_jump.action, "UP")
        d9_roll = planner.decide([_ent("roll_barrier", 0.50, 0.46, 0.14)], now=35.0)
        self.assertEqual(d9_roll.action, "DOWN")

        # 10. L1 trap + L0 mushroom (with rear wall) + L2 trap -> LEFT onto L0 mushroom instead of RIGHT
        planner.ego_lane = 1
        d10 = planner.decide(
            [
                _ent("mushroom", 0.25, 0.45, 0.18),
                _ent("block", 0.25, 0.36, 0.14),
                _ent("ground_hazard", 0.50, 0.43, 0.10),
                _ent("ground_hazard", 0.75, 0.43, 0.10),
            ],
            now=37.0,
        )
        self.assertEqual(d10.action, "LEFT")
        self.assertEqual(d10.reason, "mushroom_dodge_hazard")

        # 11. Mounted Tiger powerup (centered under Bear at bottom_y >= 0.62) must NOT trigger self-dodge
        #     and 2+ consecutive mount frames pause obstacle dodging during rampage buff.
        planner.ego_lane = 1
        d11 = planner.decide([_ent("tiger", 0.49, 0.73, 0.22)], now=39.0)
        self.assertEqual(d11.action, "NOOP")
        d11_rampage = planner.decide(
            [_ent("tiger", 0.49, 0.73, 0.22), _ent("block", 0.50, 0.50, 0.14)],
            now=39.05,
        )
        self.assertEqual(d11_rampage.action, "NOOP")
        self.assertEqual(d11_rampage.reason, "tiger_mount_rampage")

        # 12. Wide 2-lane rolling log from 20261201_203726 (cx=0.76, norm_w=0.48, by=0.54) overlaps L1 -> UP
        planner_log = BearRunPlanner()
        d12 = planner_log.decide([_ent("jump_barrier", 0.76, 0.54, 0.48)], now=45.0)
        self.assertEqual(d12.action, "UP")
        self.assertEqual(d12.reason, "jump_jump_barrier")

        # 13. Bear in L2 (3道) with traps in L1 & L2 + mushroom in L0 (1道) -> DOUBLE_LEFT onto L0 mushroom
        planner_m2 = BearRunPlanner()
        planner_m2.ego_lane = 2
        d13 = planner_m2.decide(
            [
                _ent("mushroom", 0.25, 0.42, 0.18),
                _ent("block", 0.25, 0.32, 0.14),
                _ent("ground_hazard", 0.50, 0.40, 0.10),
                _ent("ground_hazard", 0.75, 0.40, 0.10),
            ],
            now=48.0,
        )
        self.assertEqual(d13.action, "DOUBLE_LEFT")
        self.assertEqual(d13.reason, "mushroom_escape2")

        # 14. Bear in L1 with early distant L0 mushroom (by=0.29) + L1 & L2 traps -> LEFT onto L0 mushroom
        planner_m3 = BearRunPlanner()
        planner_m3.ego_lane = 1
        d14 = planner_m3.decide(
            [
                _ent("mushroom", 0.28, 0.29, 0.15),
                _ent("ground_hazard", 0.50, 0.36, 0.10),
                _ent("ground_hazard", 0.72, 0.36, 0.10),
            ],
            now=51.0,
        )
        self.assertEqual(d14.action, "LEFT")
        self.assertEqual(d14.reason, "mushroom_dodge_hazard")

        # 15. Excavator leaning right (L1+L2 cab, bucket peeking into L1) steers LEFT away from body,
        #     and never reverses straight back into excavator during anti-ping-pong window.
        planner_ex = BearRunPlanner()
        planner_ex.ego_lane = 1
        d15 = planner_ex.decide([_ent("excavator", 0.56, 0.38, 0.12)], now=55.0)
        self.assertEqual(d15.action, "LEFT")
        planner_ex.notify_executed(d15.action, now=55.0)
        self.assertFalse(planner_ex.sync_visual_lane(1, now=55.20))
        d15_hold = planner_ex.decide([_ent("excavator", 0.62, 0.41, 0.12)], now=55.35)
        self.assertEqual(d15_hold.action, "NOOP")

        # 16. Bear in L2 (3道) seeing right-side excavator occupying L1+L2 even far away (by=0.36) -> immediate DOUBLE_LEFT!
        planner_ex2 = BearRunPlanner()
        planner_ex2.ego_lane = 2
        d16 = planner_ex2.decide([_ent("excavator", 0.75, 0.36, 0.42)], now=58.0)
        self.assertEqual(d16.action, "DOUBLE_LEFT")
        self.assertEqual(d16.reason, "early_escape2_excavator")

        # 17. Bear already in safe L0 must NOT dodge RIGHT into a right-side excavator
        planner_ex0 = BearRunPlanner()
        planner_ex0.ego_lane = 0
        d17 = planner_ex0.decide([_ent("excavator", 0.68, 0.54, 0.44)], now=60.0)
        self.assertEqual(d17.action, "NOOP")

        # 18. Wide rolling log (by=0.36, norm_w=0.40) triggers early UP across all lanes,
        #     even when Bear is in L0 and box sits right-shifted; narrow 1-lane sign at by=0.36 waits.
        planner_log_early = BearRunPlanner()
        planner_log_early.ego_lane = 0
        d18_narrow = planner_log_early.decide([_ent("jump_barrier", 0.25, 0.36, 0.12)], now=62.0)
        self.assertEqual(d18_narrow.action, "NOOP")
        d18_wide = planner_log_early.decide([_ent("jump_barrier", 0.72, 0.36, 0.40)], now=62.5)
        self.assertEqual(d18_wide.action, "UP")
        self.assertEqual(d18_wide.reason, "jump_jump_barrier")

        # 19. Right-leaning excavator from 20261201_212450 (cx=0.61, by=0.51, w=0.41) occupies ONLY (1, 2),
        #     so Bear in L1 escapes LEFT to L0 (and L0 stays NOOP!), never falsely marking L0 blocked.
        planner_ex_cap = BearRunPlanner()
        planner_ex_cap.ego_lane = 1
        d19 = planner_ex_cap.decide([_ent("excavator", 0.61, 0.51, 0.41)], now=65.0)
        self.assertEqual(d19.action, "LEFT")
        planner_ex_cap.notify_executed(d19.action, now=65.0)
        d19_safe = planner_ex_cap.decide([_ent("excavator", 0.61, 0.51, 0.41)], now=65.5)
        self.assertEqual(d19_safe.action, "NOOP")

        # 20. Stepping onto a giant mushroom (by >= 0.65, w >= 0.40) triggers airborne cooldown (NOOP on distant ground obstacles)
        planner_air = BearRunPlanner()
        planner_air.ego_lane = 1
        planner_air.decide([_ent("mushroom", 0.54, 0.78, 0.61)], now=70.0)
        d20 = planner_air.decide([_ent("excavator", 0.62, 0.50, 0.25)], now=70.8)
        self.assertEqual(d20.action, "NOOP")
        self.assertEqual(d20.reason, "mushroom_airborne")

        # 21. Single-lane upright jump_barrier in L1 overlapping seam (w=0.22, L1+L2) must NOT trigger jump in L0
        planner_seam = BearRunPlanner()
        planner_seam.ego_lane = 0
        d21 = planner_seam.decide([_ent("jump_barrier", 0.58, 0.50, 0.22)], now=74.0)
        self.assertEqual(d21.action, "NOOP")

    def test_timing_learner_calibrates_from_human_keys_and_adb_latency(self) -> None:
        from runner_agent.bear import BearPlannerConfig, BearTimingLearner

        learner = BearTimingLearner(persist=False)
        mapper = BoardwalkMapper()
        for t_y in (0.43, 0.45, 0.47):
            row = learner.record_human_action(
                "UP",
                [_ent("jump_barrier", 0.50, t_y, 0.14)],
                ego_lane=1,
                mapper=mapper,
                fps=30.0,
            )
            self.assertIsNotNone(row)
        for t_y in (0.44, 0.46, 0.48):
            row = learner.record_human_action(
                "DOWN",
                [_ent("roll_barrier", 0.50, t_y, 0.14)],
                ego_lane=1,
                mapper=mapper,
                fps=30.0,
            )
            self.assertIsNotNone(row)
        learner.record_ai_action(
            "UP",
            [_ent("jump_barrier", 0.50, 0.45, 0.14)],
            ego_lane=1,
            mapper=mapper,
            adb_ms=215.0,
            fps=30.0,
        )
        tuned = learner.apply_to_config(BearPlannerConfig())
        self.assertLess(tuned.jump_trigger_y, 0.45)
        self.assertLess(tuned.roll_trigger_y, 0.46)
        self.assertGreaterEqual(tuned.jump_trigger_y, 0.34)

    def test_edge_curb_lane_and_screen_guards(self) -> None:
        from runner_agent.bear.screen_state import classify_bear_screen

        mapper = BoardwalkMapper()
        seed_dir = ROOT / "datasets/bear-run/seed_v1/images"
        expected = {
            "bear_01790.jpg": (0, 0.85, 1.25),
            "bear_00350.jpg": (1, 0.42, 0.58),
            "bear_02410.jpg": (2, -0.25, 0.15),
            "bear_02816.jpg": (None, None, None),
        }
        for name, (want, cx_lo, cx_hi) in expected.items():
            img_path = seed_dir / name
            if img_path.exists():
                im = cv2.imread(str(img_path))
                self.assertEqual(observe_bear_lane(im, mapper), want, msg=name)
                if want is not None:
                    mapper.update(im, observed_lane=want)
                    near_cx = 0.5 * (mapper.near_left + mapper.near_right)
                    self.assertTrue(cx_lo <= near_cx <= cx_hi, msg=f"{name} near_cx={near_cx:.3f}")

        crash_play = ROOT / "datasets/bear-run/crashes/20261130_231425/raw/frame_01222.jpg"
        if crash_play.exists():
            im_play = cv2.imread(str(crash_play))
            self.assertEqual(classify_bear_screen(im_play), "play")

        intro_cut = ROOT / "datasets/bear-run/crashes/20261130_231422/raw/frame_01121.jpg"
        if intro_cut.exists():
            im_intro = cv2.imread(str(intro_cut))
            self.assertNotEqual(classify_bear_screen(im_intro), "play")

        # Synthetic score screen fallback (yellow banner >= 0.68 without pause button)
        yellow = np.full((320, 180, 3), (30, 210, 240), dtype=np.uint8)
        self.assertEqual(classify_bear_screen(yellow), "score")

    def test_visual_ego_lane_sync_heals_dropped_swipe(self):
        planner = BearRunPlanner()
        planner.notify_executed("LEFT", now=10.0)
        self.assertEqual(planner.ego_lane, 0)
        # During the 0.42s post-swipe window, ignore mismatch
        self.assertFalse(planner.sync_visual_lane(1, now=10.20))
        self.assertEqual(planner.ego_lane, 0)
        # After 3 consecutive mismatch frames beyond 0.42s, snap back to visual reality
        self.assertFalse(planner.sync_visual_lane(1, now=10.50))
        self.assertFalse(planner.sync_visual_lane(1, now=10.55))
        self.assertTrue(planner.sync_visual_lane(1, now=10.60))
        self.assertEqual(planner.ego_lane, 1)

        sample = ROOT / "datasets/bear-run/seed_v1/images/bear_00350.jpg"
        if sample.is_file():
            im = cv2.imread(str(sample))
            mapper = BoardwalkMapper()
            mapper.update(im, now=1.0)
            self.assertEqual(observe_bear_lane(im, mapper), 1)

    def test_adb_touch_hold_and_cli_help(self):
        fake_proc = MagicMock()
        fake_proc.poll.return_value = None
        fake_proc.stdin = MagicMock()
        fake_proc.stdout = MagicMock()
        fake_proc.stdout.readline.side_effect = [b"__ADB_READY__\n", b"__HOLD_OK__\n"]
        with patch("runner_agent.control.adb_touch.subprocess.Popen", return_value=fake_proc):
            ctrl = AdbTouchController("adb.exe", "127.0.0.1:16384", (1080, 1920), async_swipe=False)
            ctrl.hold(0.50, 0.55, duration_ms=420)
            written = fake_proc.stdin.write.call_args_list[-1][0][0].decode("ascii")
            self.assertIn("input swipe 540 1056 540 1056 420", written)
            ctrl.close()

        completed = subprocess.run(
            [sys.executable, "-S", "-B", str(ROOT / "play_bear_run.py"), "--help"],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=15,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn(b"--no-autopilot", completed.stdout)

    def test_v4_relabel_split_hotkeys_and_sync(self):
        import tempfile
        tools_dir = str(ROOT / "tools")
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        from prepare_v4_relabel_batch import V4_CLASSES, prepare_v4_workspaces, sync_review_to_master
        from quick_label_yolo import build_quick_classes

        quick, default_cls = build_quick_classes(V4_CLASSES)
        self.assertEqual(default_cls, 0)
        self.assertEqual(len(quick), 10)
        self.assertEqual(quick[7], ("8", 7, "rolling_log"))
        self.assertEqual(quick[8], ("9", 8, "gopher_pit"))
        self.assertEqual(quick[9], ("0", 9, "tiger_egg"))

        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            s1 = troot / "seed_v1"
            (s1 / "images").mkdir(parents=True)
            (s1 / "labels").mkdir(parents=True)
            (s1 / "images" / "a_sign.jpg").write_bytes(b"img1")
            (s1 / "labels" / "a_sign.txt").write_text("2 0.500 0.500 0.100 0.060\n", encoding="utf-8")
            (s1 / "images" / "b_log.jpg").write_bytes(b"img2")
            (s1 / "labels" / "b_log.txt").write_text("2 0.500 0.600 0.650 0.110\n", encoding="utf-8")
            (s1 / "images" / "c_box.jpg").write_bytes(b"img3")
            (s1 / "labels" / "c_box.txt").write_text("0 0.250 0.500 0.140 0.120\n", encoding="utf-8")

            master = troot / "seed_v4_master"
            review = troot / "seed_v4_review"
            stats = prepare_v4_workspaces([s1], master, review)
            self.assertEqual(stats["master_images"], 3)
            self.assertEqual(stats["review_images"], 2)  # c_box excluded from jump review
            self.assertTrue((review / "labels" / "a_sign.txt").read_text(encoding="utf-8").startswith("2 "))
            self.assertTrue((review / "labels" / "b_log.txt").read_text(encoding="utf-8").startswith("7 "))

            # Simulate user changing rolling_log -> gopher_pit (8) and adding powerup (9), then deleting a_sign
            (review / "labels" / "b_log.txt").write_text(
                "8 0.500000 0.600000 0.650000 0.110000\n9 0.200000 0.500000 0.080000 0.080000\n",
                encoding="utf-8",
            )
            (review / "excluded").mkdir(exist_ok=True)
            (review / "images" / "a_sign.jpg").rename(review / "excluded" / "a_sign.jpg")

            sync_stats = sync_review_to_master(review, master)
            self.assertEqual(sync_stats, {"synced_labels": 1, "excluded_moved": 1})
            self.assertIn("8 0.500000", (master / "labels" / "b_log.txt").read_text(encoding="utf-8"))
            self.assertFalse((master / "images" / "a_sign.jpg").exists())
            self.assertTrue((master / "excluded" / "a_sign.jpg").exists())

    def test_v4_split_jump_classes_and_build_train_v4(self):
        import tempfile
        from runner_agent.perception.detector import JUMP_CLASSES, LETHAL_CLASSES, ROLL_CLASSES
        tools_dir = str(ROOT / "tools")
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        from prepare_v4_relabel_batch import build_v4_train_dataset

        self.assertIn("rolling_log", JUMP_CLASSES)
        self.assertIn("gopher_pit", JUMP_CLASSES)
        self.assertNotIn("tiger_egg", JUMP_CLASSES | LETHAL_CLASSES | ROLL_CLASSES)

        # Rolling log triggers early at 0.36 (moves toward Bear), static gopher pit waits until 0.47 (avoiding premature jump into pit),
        # and narrow L1 ↑ sign or tiger_egg never triggers from L0.
        for cls_name, too_early_y, trigger_y in (("rolling_log", 0.33, 0.36), ("gopher_pit", 0.42, 0.47)):
            planner = BearRunPlanner()
            planner.ego_lane = 0
            early_ent = ObstacleEntity(
                cls_id=7 if cls_name == "rolling_log" else 8,
                name=cls_name,
                confidence=0.80,
                box=(180, 280, 300, 310),
                norm_center_x=0.50,
                norm_w=0.20,
                norm_bottom_y=too_early_y,
                is_lethal=False,
                is_jump=True,
                is_roll=False,
                is_coin=False,
                is_player=False,
                is_mushroom=False,
            )
            self.assertEqual(planner.decide([early_ent], now=10.0).action, "NOOP", msg=f"{cls_name} early")
            ent = ObstacleEntity(
                cls_id=early_ent.cls_id,
                name=cls_name,
                confidence=0.80,
                box=(180, 320, 300, 360),
                norm_center_x=0.50,
                norm_w=0.38,
                norm_bottom_y=trigger_y,
                is_lethal=False,
                is_jump=True,
                is_roll=False,
                is_coin=False,
                is_player=False,
                is_mushroom=False,
            )
            dec = planner.decide([ent], now=10.1)
            self.assertEqual(dec.action, "UP", msg=cls_name)
            self.assertEqual(dec.reason, f"jump_{cls_name}")
            planner.notify_executed("UP", now=10.1)
            # Jump lock stays active for 0.72s to prevent double-jump panic on landing
            self.assertEqual(planner.decide([ent], now=10.75).action, "NOOP", msg=f"{cls_name} lock")

        # Anti-pingpong: after DOUBLE_RIGHT (L0->L2) on excavator, do NOT reverse DOUBLE_LEFT within 0.95s;
        # and from L1 an excavator at y=0.28 already triggers early dodge.
        exc_early = ObstacleEntity(
            cls_id=5, name="excavator", confidence=0.90, box=(220, 180, 420, 260),
            norm_center_x=0.62, norm_w=0.42, norm_bottom_y=0.28,
            is_lethal=True, is_jump=False, is_roll=False,
        )
        p_exc = BearRunPlanner()
        p_exc.ego_lane = 1
        d_early = p_exc.decide([exc_early], now=1.0)
        self.assertEqual(d_early.action, "LEFT")
        self.assertEqual(d_early.reason, "early_dodge_excavator")

        p_ping = BearRunPlanner()
        p_ping.ego_lane = 0
        p_ping.notify_executed("DOUBLE_RIGHT", now=5.0)
        exc_mid = ObstacleEntity(
            cls_id=5, name="excavator", confidence=0.90, box=(200, 360, 450, 500),
            norm_center_x=0.62, norm_w=0.52, norm_bottom_y=0.55,
            is_lethal=True, is_jump=False, is_roll=False,
        )
        # During double-swipe lock (0.60s) and within 0.95s anti-reversal window, never DOUBLE_LEFT back to L0
        self.assertEqual(p_ping.decide([exc_mid], now=5.60).action, "NOOP")
        d_post = p_ping.decide([exc_mid], now=5.85)
        self.assertNotEqual(d_post.action, "DOUBLE_LEFT")

        planner_clear = BearRunPlanner()
        planner_clear.ego_lane = 0
        other_lane_sign = ObstacleEntity(
            cls_id=2,
            name="jump_barrier",
            confidence=0.85,
            box=(220, 360, 260, 420),
            norm_center_x=0.50,
            norm_w=0.08,
            norm_bottom_y=0.48,
            is_lethal=False,
            is_jump=True,
            is_roll=False,
            is_coin=False,
            is_player=False,
            is_mushroom=False,
        )
        egg = ObstacleEntity(
            cls_id=9,
            name="tiger_egg",
            confidence=0.85,
            box=(100, 360, 140, 400),
            norm_center_x=0.25,
            norm_w=0.08,
            norm_bottom_y=0.46,
            is_lethal=False,
            is_jump=False,
            is_roll=False,
            is_coin=False,
            is_player=False,
            is_mushroom=False,
        )
        self.assertEqual(planner_clear.decide([other_lane_sign, egg], now=10.0).action, "NOOP")

        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            master = troot / "seed_v4_master"
            (master / "images").mkdir(parents=True)
            (master / "labels").mkdir(parents=True)
            (master / "images" / "bear_00100.jpg").write_bytes(b"tr")
            (master / "labels" / "bear_00100.txt").write_text(
                "7 0.5 0.5 0.5 0.1\n9 0.2 0.4 0.1 0.08\n", encoding="utf-8"
            )
            (master / "images" / "v4_extra_10002.jpg").write_bytes(b"va")
            (master / "labels" / "v4_extra_10002.txt").write_text("7 0.5 0.5 0.5 0.1\n", encoding="utf-8")

            out = troot / "train_v4"
            stats = build_v4_train_dataset(master, out)
            self.assertEqual(stats["train_images"], 1)
            self.assertEqual(stats["valid_images"], 1)
            self.assertEqual(stats["train_counts"], {"rolling_log": 1})
            self.assertEqual(stats["valid_counts"], {"rolling_log": 1})
            self.assertIn("nc: 9", (out / "data.yaml").read_text(encoding="utf-8"))
            self.assertNotIn("9 ", (out / "train" / "labels" / "bear_00100.txt").read_text(encoding="utf-8"))

    def test_mushroom_first_and_post_move_lookahead(self) -> None:
        from runner_agent.bear.screen_state import classify_bear_screen

        # 1. River + L1 wide mushroom (w=0.31 overhanging L0) + distant block behind mushroom (by=0.26):
        #    Bear in L0 must IMMEDIATELY move RIGHT to L1 mushroom (never fooled by cap overhang or rear block).
        p1 = BearRunPlanner()
        p1.ego_lane = 0
        mush_l1 = _ent("mushroom", 0.51, 0.42, 0.31)
        rear_block = _ent("block", 0.50, 0.26, 0.04)
        d_mush = p1.decide([mush_l1, rear_block], now=1.0)
        self.assertEqual(d_mush.action, "RIGHT")
        self.assertEqual(d_mush.reason, "chase_mushroom")

        # 2. Mushroom 2 lanes away (Bear in L0, mushroom in L2, clear L1) -> DOUBLE_RIGHT chase_mushroom2
        p2 = BearRunPlanner()
        p2.ego_lane = 0
        d_mush2 = p2.decide([_ent("mushroom", 0.78, 0.40, 0.18)], now=2.0)
        self.assertEqual(d_mush2.action, "DOUBLE_RIGHT")
        self.assertEqual(d_mush2.reason, "chase_mushroom2")

        # 3. Mushroom-first overrides early_dodge on non-immediate hazard in ego lane
        p3 = BearRunPlanner()
        p3.ego_lane = 0
        d_override = p3.decide([_ent("tiger", 0.25, 0.37, 0.10), _ent("mushroom", 0.50, 0.40, 0.16)], now=3.0)
        self.assertEqual(d_override.action, "RIGHT")
        self.assertEqual(d_override.reason, "chase_mushroom")

        # 4. Post-action lookahead: L1 tiger at by=0.40 + L2 close jump_barrier at by=0.42 + L0 clear -> pick L0 (not L2!)
        p4 = BearRunPlanner()
        p4.ego_lane = 1
        d_look = p4.decide([_ent("tiger", 0.50, 0.40, 0.12), _ent("jump_barrier", 0.75, 0.42, 0.12)], now=4.0)
        self.assertEqual(d_look.action, "LEFT")

        # 5. Even under urgent lethal tiger (by=0.48) in L1, prefer L0 far block (0.30) over L2 close barrier (0.44)
        p5 = BearRunPlanner()
        p5.ego_lane = 1
        d_urgent = p5.decide(
            [
                _ent("tiger", 0.50, 0.48, 0.12),
                _ent("block", 0.25, 0.30, 0.10),
                _ent("jump_barrier", 0.75, 0.44, 0.12),
            ],
            now=5.0,
        )
        self.assertEqual(d_urgent.action, "LEFT")

        # 6. Synthetic yellow mushroom at bottom center WITH top-left pause icon must stay "play", not "score"
        frame = np.zeros((320, 180, 3), dtype=np.uint8)
        frame[int(320 * 0.020) : int(320 * 0.060), int(180 * 0.032) : int(180 * 0.092)] = (35, 95, 160)
        frame[int(320 * 0.030) : int(320 * 0.050), int(180 * 0.050) : int(180 * 0.056)] = (230, 230, 230)
        frame[int(320 * 0.030) : int(320 * 0.050), int(180 * 0.070) : int(180 * 0.076)] = (230, 230, 230)
        # Bright orange-yellow mushroom filling bottom center
        frame[int(320 * 0.74) : int(320 * 0.98), int(180 * 0.20) : int(180 * 0.80)] = (20, 200, 240)
        self.assertEqual(classify_bear_screen(frame), "play")


        # 7. Approaching rolling_log (y=0.33) must suppress 2-lane DOUBLE_RIGHT mushroom chase so UP isn't delayed
        p_log_guard = BearRunPlanner()
        p_log_guard.ego_lane = 0
        d_log_guard = p_log_guard.decide(
            [_ent("rolling_log", 0.50, 0.33, 0.45), _ent("mushroom", 0.78, 0.32, 0.16)],
            now=6.0,
        )
        self.assertEqual(d_log_guard.action, "NOOP")

    def test_powerup_priority_hierarchy(self):
        # 1. chest (rank 3) outranks mushroom (rank 1)
        p1 = BearRunPlanner()
        p1.ego_lane = 1
        d1 = p1.decide([_ent("mushroom", 0.25, 0.42), _ent("chest", 0.75, 0.38)], now=10.0)
        self.assertEqual(d1.action, "RIGHT")
        self.assertEqual(d1.reason, "chase_chest")

        # 2. tiger_egg (rank 2) outranks mushroom (rank 1)
        p2 = BearRunPlanner()
        p2.ego_lane = 1
        d2 = p2.decide([_ent("tiger_egg", 0.25, 0.36), _ent("mushroom", 0.75, 0.42)], now=10.0)
        self.assertEqual(d2.action, "LEFT")
        self.assertEqual(d2.reason, "chase_tiger_egg")

        # 3. chest already in ego lane ahead of a rear block holds lane instead of dodging early or veering to mushroom
        p3 = BearRunPlanner()
        p3.ego_lane = 1
        d3 = p3.decide(
            [_ent("chest", 0.50, 0.45), _ent("block", 0.50, 0.36), _ent("mushroom", 0.75, 0.40)],
            now=10.0,
        )
        self.assertEqual(d3.action, "NOOP")
        self.assertEqual(d3.reason, "hold_chest")

        # 4. Unsafe chest blocked in front yields to safe tiger_egg on the other side
        p4 = BearRunPlanner()
        p4.ego_lane = 1
        d4 = p4.decide(
            [_ent("chest", 0.75, 0.35), _ent("block", 0.75, 0.44), _ent("tiger_egg", 0.25, 0.38)],
            now=10.0,
        )
        self.assertEqual(d4.action, "LEFT")
        self.assertEqual(d4.reason, "chase_tiger_egg")

        # 5. Urgent lethal obstacle in ego lane overrides positive hold/chase and prefers chest side
        p5 = BearRunPlanner()
        p5.ego_lane = 1
        d5 = p5.decide(
            [_ent("block", 0.50, 0.48), _ent("chest", 0.75, 0.38)],
            now=10.0,
        )
        self.assertEqual(d5.action, "RIGHT")
        self.assertEqual(d5.reason, "dodge_block")

        # 6. glider (rank 4) outranks chest (rank 3) and aligns early from horizon y=0.20
        p6 = BearRunPlanner()
        p6.ego_lane = 1
        d6 = p6.decide([_ent("chest", 0.25, 0.42), _ent("glider", 0.75, 0.20)], now=10.0)
        self.assertEqual(d6.action, "RIGHT")
        self.assertEqual(d6.reason, "chase_glider")

    def test_v5_labeling_and_play_capture_filter(self):
        import tempfile

        tools_dir = str(ROOT / "tools")
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        from prepare_v5_prelabel_batch import V5_CLASSES, collect_play_frames_from_captures
        from prepare_v6_prelabel_batch import V6_CLASSES
        from quick_label_yolo import _box_color, _tk_key_event, build_quick_classes

        self.assertEqual(len(V5_CLASSES), 12)
        self.assertEqual(V5_CLASSES[10], "chest")
        self.assertEqual(V5_CLASSES[11], "glider")
        self.assertEqual(len(V6_CLASSES), 16)
        self.assertEqual(V6_CLASSES[12:], ["bear_run", "bear_air", "bear_roll", "coin"])
        quick6, _ = build_quick_classes(V6_CLASSES)
        self.assertEqual(quick6[12:], [("q", 12, "bear_run"), ("e", 13, "bear_air"), ("r", 14, "bear_roll"), ("t", 15, "coin")])
        self.assertEqual(_tk_key_event("q"), "<q>")
        quick, default_cls = build_quick_classes(V5_CLASSES)
        self.assertEqual(default_cls, 0)
        self.assertEqual(quick[-2], ("-", 10, "chest"))
        self.assertEqual(quick[-1], ("=", 11, "glider"))
        self.assertEqual(_tk_key_event("-"), "<KeyPress-minus>")
        self.assertEqual(_tk_key_event("="), "<KeyPress-equal>")
        self.assertNotEqual(_box_color(10, subway_mode=False), _box_color(2, subway_mode=False))
        self.assertNotEqual(_box_color(11, subway_mode=False), _box_color(10, subway_mode=False))

        play_frame = np.zeros((640, 360, 3), dtype=np.uint8)
        play_frame[int(640 * 0.020) : int(640 * 0.060), int(360 * 0.032) : int(360 * 0.092)] = (35, 95, 160)
        play_frame[int(640 * 0.028) : int(640 * 0.052), int(360 * 0.044) : int(360 * 0.056)] = (240, 240, 240)
        play_frame[int(640 * 0.028) : int(640 * 0.052), int(360 * 0.068) : int(360 * 0.080)] = (240, 240, 240)
        play_frame[int(640 * 0.65) : int(640 * 0.96), int(360 * 0.20) : int(360 * 0.80)] = (75, 130, 190)
        desk_frame = np.full((640, 360, 3), 240, dtype=np.uint8)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            burst_play = tmp_path / "live_bursts" / "20261204_132140" / "raw"
            burst_desk = tmp_path / "live_bursts" / "20261204_132350" / "raw"
            burst_play.mkdir(parents=True)
            burst_desk.mkdir(parents=True)
            for idx in range(7):
                ok, buf = cv2.imencode(".jpg", play_frame)
                self.assertTrue(ok)
                (burst_play / f"f{idx:05d}.jpg").write_bytes(buf.tobytes())
            ok2, buf2 = cv2.imencode(".jpg", desk_frame)
            self.assertTrue(ok2)
            (burst_desk / "f00000.jpg").write_bytes(buf2.tobytes())

            out_dir = tmp_path / "seed_v5_prelabeled"
            selected, stats = collect_play_frames_from_captures(
                tmp_path / "live_bursts",
                None,
                out_dir,
                prefix="20261204_",
                burst_stride=3,
            )
            self.assertEqual(stats["kept_dirs"], 1)
            self.assertEqual(stats["skipped_non_play_dirs"], 1)
            self.assertEqual(len(selected), 3)  # indices 0, 3, 6

    def test_ocean_state_and_seam_assisted_lane_sync(self):
        # 1. White desktop screen without pause HUD must classify as "unknown", never "canyon_vine"
        white_chat = np.full((640, 360, 3), 245, dtype=np.uint8)
        self.assertEqual(classify_bear_screen(white_chat), "unknown")

        # 2. Saturated cyan water WITH pause HUD classifies as "ocean"
        ocean_frame = np.zeros((640, 360, 3), dtype=np.uint8)
        ocean_frame[int(640 * 0.020) : int(640 * 0.060), int(360 * 0.032) : int(360 * 0.092)] = (35, 95, 160)
        ocean_frame[int(640 * 0.028) : int(640 * 0.052), int(360 * 0.044) : int(360 * 0.056)] = (240, 240, 240)
        ocean_frame[int(640 * 0.028) : int(640 * 0.052), int(360 * 0.068) : int(360 * 0.080)] = (240, 240, 240)
        ocean_frame[int(640 * 0.65) : int(640 * 0.96), :] = (210, 175, 45)
        self.assertEqual(classify_bear_screen(ocean_frame), "ocean")

        ocean_real = ROOT / "datasets/bear-run/live_bursts/20261204_133309/raw/frame_19311.jpg"
        if ocean_real.is_file():
            self.assertEqual(classify_bear_screen(cv2.imdecode(np.fromfile(str(ocean_real), dtype=np.uint8), cv2.IMREAD_COLOR)), "ocean")

        # 3. Center lane with symmetric plank seams at x=0.30 & x=0.70 resists partial edge shadow
        plank = np.zeros((320, 180, 3), dtype=np.uint8)
        plank[int(320 * 0.74) : int(320 * 0.94), :] = (75, 130, 190)
        plank[int(320 * 0.78) : int(320 * 0.90), int(180 * 0.30) - 1 : int(180 * 0.30) + 2] = (30, 50, 75)
        plank[int(320 * 0.78) : int(320 * 0.90), int(180 * 0.70) - 1 : int(180 * 0.70) + 2] = (30, 50, 75)
        plank[int(320 * 0.78) : int(320 * 0.90), int(180 * 0.02) : int(180 * 0.09)] = (25, 25, 25)  # shadow on left edge, no grass
        self.assertEqual(observe_bear_lane(plank), 1)

        # 4. Real beach barrier occlusion on right edge (L1) must NOT misclassify as L2, while true beach L0 detects 0
        barrier_l1 = ROOT / "datasets/bear-run/live_bursts/20261204_132331/raw/frame_05487.jpg"
        beach_l0 = ROOT / "datasets/bear-run/live_bursts/20261204_132331/raw/frame_05496.jpg"
        if barrier_l1.is_file():
            self.assertNotEqual(observe_bear_lane(cv2.imread(str(barrier_l1))), 2)
        if beach_l0.is_file():
            self.assertEqual(observe_bear_lane(cv2.imread(str(beach_l0))), 0)

    def test_two_deep_obstacle_lookahead_and_combo_trap_avoidance(self):
        # 1. Prefer 1-obstacle open corridor (L2) over 2-deep dead-end cluster (L0) even if L0 front is slightly further
        p1 = BearRunPlanner()
        p1.ego_lane = 1
        d1 = p1.decide(
            [
                _ent("block", 0.50, 0.48, 0.14),
                _ent("block", 0.25, 0.34, 0.14),
                _ent("excavator", 0.28, 0.25, 0.28),
                _ent("block", 0.75, 0.36, 0.14),
            ],
            now=10.0,
        )
        self.assertEqual(d1.action, "RIGHT")

        # 2. Avoid stepping into jump_barrier + tight lethal landing trap (L0) when L2 has a single dodgable block
        p2 = BearRunPlanner()
        p2.ego_lane = 1
        d2 = p2.decide(
            [
                _ent("block", 0.50, 0.48, 0.14),
                _ent("jump_barrier", 0.25, 0.35, 0.14),
                _ent("block", 0.25, 0.26, 0.14),
                _ent("block", 0.75, 0.36, 0.14),
            ],
            now=20.0,
        )
        self.assertEqual(d2.action, "RIGHT")

        # 3. Sidestep single-lane jump_barrier with tight rear lethal block into a clear lane instead of jumping into it
        p3 = BearRunPlanner()
        p3.ego_lane = 1
        d3 = p3.decide(
            [
                _ent("jump_barrier", 0.50, 0.45, 0.14),
                _ent("block", 0.50, 0.33, 0.06),
                _ent("block", 0.75, 0.35, 0.06),
            ],
            now=30.0,
        )
        self.assertEqual(d3.action, "LEFT")
        self.assertEqual(d3.reason, "sidestep_jump_barrier")

    def test_single_lane_tiger_arm_gopher_pit_rejump_and_airborne_state(self):
        # 1. Exact 20261211_103954 frame_04988 regression: L2 tiger waving arm (cx=0.71, w=0.28)
        #    must stay in L2 and never kick Bear off the L1 launchpad mushroom.
        p_tig = BearRunPlanner()
        p_tig.ego_lane = 1
        d_hold = p_tig.decide(
            [
                _ent("mushroom", 0.50, 0.42, 0.24),
                _ent("tiger", 0.71, 0.59, 0.28),
            ],
            now=10.0,
        )
        self.assertEqual(d_hold.action, "NOOP")

        # 2. Visual airborne detection separates mid-air jump (bear_00582) from ground running (bear_00571, bear_00350)
        air_img = ROOT / "datasets/bear-run/seed_v4_master/images/bear_00582.jpg"
        gnd_pit = ROOT / "datasets/bear-run/seed_v4_master/images/bear_00571.jpg"
        gnd_run = ROOT / "datasets/bear-run/seed_v1/images/bear_00350.jpg"
        if air_img.is_file():
            self.assertTrue(observe_bear_airborne(cv2.imread(str(air_img))))
        if gnd_pit.is_file():
            self.assertFalse(observe_bear_airborne(cv2.imread(str(gnd_pit))))
        if gnd_run.is_file():
            self.assertFalse(observe_bear_airborne(cv2.imread(str(gnd_run))))

        # 3. Single gopher_pit must NOT re-trigger UP while passing underfoot after a jump;
        #    a 2nd pit behind it waits while visual_airborne=True, then jumps cleanly once landed.
        p_pit = BearRunPlanner()
        p_pit.ego_lane = 0
        pit1 = _ent("gopher_pit", 0.50, 0.48, 0.36)
        self.assertEqual(p_pit.decide([pit1], now=20.0).action, "UP")
        p_pit.notify_executed("UP", now=20.0)
        # Same pit underfoot at y=0.70 after jump_lock_seconds -> NOOP (do not double-jump pit 1)
        pit1_under = _ent("gopher_pit", 0.50, 0.72, 0.90)
        self.assertEqual(p_pit.decide([pit1_under], now=20.85, visual_airborne=False).action, "NOOP")
        # Pit 2 approaching ahead while Bear is still visually airborne -> wait in air, then jump on landing
        pit2 = _ent("gopher_pit", 0.50, 0.48, 0.36)
        self.assertEqual(p_pit.decide([pit1_under, pit2], now=20.85, visual_airborne=True).action, "NOOP")
        d_pit2 = p_pit.decide([pit1_under, pit2], now=20.90, visual_airborne=False)
        self.assertEqual(d_pit2.action, "UP")
        self.assertEqual(d_pit2.reason, "jump_gopher_pit")

        # 4. Close urgent mushroom (by >= 0.40) bypasses stale mushroom cooldown once lateral lock clears
        p_urg = BearRunPlanner()
        p_urg.ego_lane = 1
        d_first = p_urg.decide([_ent("mushroom", 0.25, 0.38, 0.16)], now=30.0)
        self.assertEqual(d_first.action, "LEFT")
        p_urg.notify_executed("LEFT", now=30.0)
        d_second = p_urg.decide([_ent("mushroom", 0.50, 0.45, 0.20)], now=30.42)
        self.assertEqual(d_second.action, "RIGHT")
        self.assertEqual(d_second.reason, "chase_mushroom")

    def test_mushroom_flight_tiger_egg_guard_and_step_lead(self):
        # 1. Exact 20261220_194152 & 195417 regression: underfoot river mushroom at by=0.92 (above behind_y_cutoff=0.83)
        #    must still trigger 2.45s airborne hold so pitched-camera L0 blocks never cause a mid-air LEFT into the block.
        p_mush = BearRunPlanner()
        p_mush.ego_lane = 1
        d_takeoff = p_mush.decide([_ent("mushroom", 0.52, 0.92, 0.56)], now=10.0)
        self.assertEqual(d_takeoff.action, "NOOP")
        self.assertTrue(p_mush.is_mushroom_airborne(now=11.2))
        d_midair = p_mush.decide(
            [_ent("block", 0.42, 0.50, 0.09), _ent("tiger", 0.57, 0.44, 0.07)],
            now=11.3,
        )
        self.assertEqual(d_midair.action, "NOOP")
        self.assertEqual(d_midair.reason, "mushroom_airborne")
        self.assertFalse(p_mush.is_mushroom_airborne(now=12.6))

        # 2. Exact Run #2/#4 tiger_egg regression: eating tiger_egg on L1 must NOT panic-dodge the newly spawned mount tiger.
        p_egg = BearRunPlanner()
        p_egg.ego_lane = 0
        d_chase = p_egg.decide([_ent("tiger_egg", 0.50, 0.42, 0.10)], now=20.0)
        self.assertEqual(d_chase.action, "RIGHT")
        self.assertEqual(d_chase.reason, "chase_tiger_egg")
        p_egg.notify_executed("RIGHT", now=20.0)
        # 0.42s later: fresh mount tiger spawns centered under Bear at by=0.50 -> must rampage NOOP on L1, never dodge!
        d_spawn = p_egg.decide([_ent("tiger", 0.50, 0.50, 0.22)], now=20.42)
        self.assertEqual(d_spawn.action, "NOOP")
        self.assertEqual(d_spawn.reason, "tiger_mount_rampage")

        # 3. Realistic step_lead (0.10/lane): do not blindly dodge into an adjacent lane with an imminent jump_barrier
        #    at by=0.40 (proj_y=0.50 >= 0.45) when L0 is clear via escape2, or wait instead of sliding straight into it.
        p_lead = BearRunPlanner()
        p_lead.ego_lane = 2
        d_esc = p_lead.decide(
            [
                _ent("excavator", 0.72, 0.48, 0.16),
                _ent("jump_barrier", 0.50, 0.40, 0.14),
            ],
            now=30.0,
        )
        self.assertEqual(d_esc.action, "DOUBLE_LEFT")

    def test_v6_bear_pose_and_safe_coin_chasing(self):
        # 1. YOLO bear_air extends jump lock after a real UP jump, but a stray bear_air WITHOUT a recent jump
        #    must NEVER block a life-saving UP on gopher_pit (exact 20261220_212640 regression).
        p_air = BearRunPlanner()
        p_air.ego_lane = 1
        d_stray = p_air.decide(
            [_ent("bear_air", 0.50, 0.62, 0.24, conf=0.88), _ent("gopher_pit", 0.50, 0.48, 0.36)],
            now=10.0,
            visual_airborne=False,
        )
        self.assertEqual(d_stray.action, "UP")
        p_air.notify_executed("UP", now=10.0)
        d_wait = p_air.decide(
            [_ent("bear_air", 0.50, 0.62, 0.24, conf=0.88), _ent("gopher_pit", 0.50, 0.48, 0.36)],
            now=10.85,
            visual_airborne=False,
        )
        self.assertEqual(d_wait.action, "NOOP")
        self.assertEqual(p_air.last_bear_pose, "bear_air")

        # 2. Safe Tier-4 coin-trail chasing: steers to 100%-clear adjacent lane with >= 2 coins
        p_coin = BearRunPlanner()
        p_coin.ego_lane = 1
        d_coin = p_coin.decide(
            [
                _ent("bear_run", 0.50, 0.72, 0.22, conf=0.92),
                _ent("coin", 0.72, 0.38, 0.06, conf=0.85),
                _ent("coin", 0.74, 0.46, 0.06, conf=0.85),
            ],
            now=20.0,
        )
        self.assertEqual(d_coin.action, "RIGHT")
        self.assertEqual(d_coin.reason, "chase_coin")

        # 3. Safety strictly beats coins: NEVER chase coins in a lane that has an obstacle
        p_safe = BearRunPlanner()
        p_safe.ego_lane = 1
        d_safe = p_safe.decide(
            [
                _ent("bear_run", 0.50, 0.72, 0.22, conf=0.92),
                _ent("coin", 0.72, 0.38, 0.06, conf=0.85),
                _ent("coin", 0.74, 0.46, 0.06, conf=0.85),
                _ent("block", 0.70, 0.34, 0.10, conf=0.90),
            ],
            now=30.0,
        )
        self.assertEqual(d_safe.action, "NOOP")

        # 4. Exact 20261220_211449 regression: wide 3-lane roll_barrier billboard (w=0.62, cx=0.63) must trigger DOWN on L1/L0
        p_wide_roll = BearRunPlanner()
        p_wide_roll.ego_lane = 1
        d_wroll = p_wide_roll.decide([_ent("roll_barrier", 0.63, 0.46, 0.62)], now=40.0)
        self.assertEqual(d_wroll.action, "DOWN")
        self.assertEqual(d_wroll.reason, "roll_roll_barrier")

        # 5. Exact 20261220_211550 & 211641 regression: excavator on L1+L2 at by=0.30 with clearable jump_barrier on L0
        #    at by=0.28 must trigger early_dodge_excavator immediately (not stall on L1 until by=0.46 when jump is too late).
        p_exc_jmp = BearRunPlanner()
        p_exc_jmp.ego_lane = 1
        d_early = p_exc_jmp.decide(
            [
                _ent("excavator", 0.62, 0.30, 0.28),
                _ent("jump_barrier", 0.36, 0.28, 0.12),
            ],
            now=50.0,
        )
        self.assertEqual(d_early.action, "LEFT")
        self.assertEqual(d_early.reason, "early_dodge_excavator")

    def test_mumu_ipc_discovery_prefers_top_level_root(self):
        import tempfile
        from runner_agent.capture.mumu_ipc import find_mumu_ipc_dll

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "MuMu"
            dll = root / "nx_main" / "sdk" / "external_renderer_ipc.dll"
            dll.parent.mkdir(parents=True)
            dll.write_bytes(b"stub")
            found = find_mumu_ipc_dll(install_root=root)
            self.assertIsNotNone(found)
            assert found is not None
            self.assertEqual(found[0], dll)
            self.assertEqual(found[1], root)

    def test_beach_blue_rail_false_mushroom_and_early_tiger(self):
        # 1. Beach boardwalk blue side rail at x=0.08..0.30 (L0) / x=0.70..0.92 (L2) must override dirt/sand wood_mask
        h, w = 320, 180
        wood_bgr = (105, 165, 210)  # HSV ~(20, 128, 210) inside wood_mask
        rail_bgr = (220, 160, 40)   # HSV ~(100, 209, 220) inside beach cyan-blue rail mask
        img_l0 = np.full((h, w, 3), wood_bgr, dtype=np.uint8)
        img_l0[int(h * 0.72) :, int(w * 0.14) : int(w * 0.28)] = rail_bgr
        self.assertEqual(observe_bear_lane(img_l0), 0)

        img_l2 = np.full((h, w, 3), wood_bgr, dtype=np.uint8)
        img_l2[int(h * 0.72) :, int(w * 0.72) : int(w * 0.86)] = rail_bgr
        self.assertEqual(observe_bear_lane(img_l2), 2)

        # Real 20261220_215135 & 214658 beach L0 crash frames if present
        for rel in (
            "datasets/bear-run/crashes/20261220_215135/raw/frame_09362.jpg",
            "datasets/bear-run/crashes/20261220_214658/raw/frame_03870.jpg",
        ):
            p = ROOT / rel
            if p.is_file():
                self.assertEqual(observe_bear_lane(cv2.imread(str(p))), 0, msg=rel)

        # 2. Exact 20261220_214810 regression: low-conf 0.35 foreground coin misdetected as mushroom must NOT lock airborne
        p_coin_mush = BearRunPlanner()
        p_coin_mush.ego_lane = 1
        p_coin_mush.decide([_ent("mushroom", 0.44, 0.76, 0.45, conf=0.35)], now=10.0)
        d_jump = p_coin_mush.decide(
            [
                _ent("bear_run", 0.50, 0.69, 0.22, conf=0.95),
                _ent("gopher_pit", 0.50, 0.48, 0.50, conf=0.86),
            ],
            now=10.5,
        )
        self.assertEqual(d_jump.action, "UP")
        self.assertEqual(d_jump.reason, "jump_gopher_pit")

        # 3. Real mushroom airborne lock still holds while airborne, and unlocks early after 3x high-conf bear_run beyond 0.55s
        p_mush = BearRunPlanner()
        p_mush.ego_lane = 1
        p_mush.decide([_ent("mushroom", 0.50, 0.78, 0.55, conf=0.88)], now=20.0)
        self.assertEqual(p_mush.decide([_ent("block", 0.50, 0.50, 0.14)], now=20.3).reason, "mushroom_airborne")
        for dt in (0.60, 0.65, 0.70):
            d_td = p_mush.decide(
                [
                    _ent("bear_run", 0.50, 0.69, 0.22, conf=0.92),
                    _ent("gopher_pit", 0.50, 0.48, 0.50, conf=0.86),
                ],
                now=20.0 + dt,
            )
        self.assertEqual(d_td.action, "UP")
        self.assertEqual(d_td.reason, "jump_gopher_pit")

        # 4. Charging tiger triggers earlier proactive sidestep at by=0.30 (before default lookahead_y=0.34)
        p_tiger = BearRunPlanner()
        p_tiger.ego_lane = 1
        d_tig = p_tiger.decide([_ent("tiger", 0.50, 0.30, 0.08, conf=0.84)], now=30.0)
        self.assertIn(d_tig.action, ("LEFT", "RIGHT"))
        self.assertEqual(d_tig.reason, "early_dodge_tiger")

        # 5. Exact 20261220_215926 regression: after dodging L1->L2 away from an L0+L1 excavator,
        #    early_escape2_block must NOT DOUBLE_LEFT back through L1 while the excavator is still passing beside Bear.
        p_exc2 = BearRunPlanner()
        p_exc2.ego_lane = 1
        p_exc2.notify_executed("RIGHT", now=40.0)  # L1 -> L2 (_prev_lane=1)
        d_hold = p_exc2.decide(
            [
                _ent("block", 0.72, 0.36, 0.10, conf=0.88),
                _ent("block", 0.50, 0.40, 0.10, conf=0.90),
            ],
            now=40.50,
        )
        self.assertEqual(d_hold.action, "NOOP")

        # 6. Exact 20261220_220309 (9,606m suspension bridge) regression: moving L2 -> L1 while airborne or on a
        #    horizontal-plank bridge (where Hough mapper.update() is skipped/fails) must immediately snap mapper
        #    lane boundaries to L1 so L0 tiger (cx=0.37) + L2 tiger (cx=0.54) keep L1 cleanly NOOP.
        p_bridge = BearRunPlanner()
        p_bridge.mapper._last_good_at = 49.0  # Calibrated live camera entering horizontal-plank suspension bridge
        p_bridge.notify_executed("RIGHT", now=50.0)  # L1 -> L2
        self.assertLess(p_bridge.mapper.near_right, 0.45)
        p_bridge.notify_executed("LEFT", now=50.5)   # L2 -> L1 (without mapper.update!)
        self.assertGreater(p_bridge.mapper.near_right, 0.65)
        d_mid = p_bridge.decide(
            [
                _ent("bear_air", 0.47, 0.68, 0.24, conf=0.96),
                _ent("tiger", 0.37, 0.35, 0.14, conf=0.79),
                _ent("tiger", 0.54, 0.32, 0.09, conf=0.54),
            ],
            now=51.0,
        )
        self.assertEqual(d_mid.action, "NOOP")

        # 7. Exact 20261220_220731 regression: while ego_lane==0, a clear L1+L2 excavator (pen_l2 >> pen_l0)
        #    must stay classified as (1, 2) so Bear stays safely in L0 instead of DOUBLE_RIGHT ping-ponging into L2.
        p_exc_lr = BearRunPlanner()
        p_exc_lr.ego_lane = 0
        d_stay = p_exc_lr.decide([_ent("excavator", 0.60, 0.30, 0.32, conf=0.92)], now=60.0)
        self.assertEqual(d_stay.action, "NOOP")

        # 8. Exact 20261220_221731 (6,640m giant beach boulder) regression: wide boulder labeled as `block` (w=0.40)
        #    spanning L1+L2 must block BOTH L1 and L2 so Bear in L1 escapes LEFT to L0 instead of staying in L1.
        p_boulder = BearRunPlanner()
        p_boulder.ego_lane = 1
        d_boulder = p_boulder.decide([_ent("block", 0.72, 0.48, 0.40, conf=0.80)], now=70.0)
        self.assertEqual(d_boulder.action, "LEFT")
        self.assertGreater(d_boulder.lane_threats[1], 0.0)
        self.assertGreater(d_boulder.lane_threats[2], 0.0)

        # 9. Exact 20261221_102603 boost-pad sprint regression: Bear hunched on boost pad detected as bear_roll(0.93)
        #    WITHOUT a recent DOWN command must NOT lock in_vertical or block early_dodge_excavator on an ambush excavator!
        p_boost = BearRunPlanner()
        p_boost.ego_lane = 1
        d_boost = p_boost.decide(
            [
                _ent("bear_roll", 0.50, 0.66, 0.18, conf=0.93),
                _ent("excavator", 0.30, 0.31, 0.22, conf=0.61),
                _ent("coin", 0.60, 0.36, 0.05, conf=0.80),
            ],
            now=80.0,
        )
        self.assertEqual(d_boost.action, "RIGHT")
        self.assertEqual(d_boost.reason, "early_dodge_excavator")

        # 10. Coin-aware dodge tie-breaker: when Bear is in L1 facing a block and BOTH L0 & L2 are equally safe,
        #     sidestep RIGHT into L2 to sweep coins instead of defaulting blindly LEFT to L0.
        p_coin_dodge = BearRunPlanner()
        p_coin_dodge.ego_lane = 1
        d_cd = p_coin_dodge.decide(
            [
                _ent("block", 0.50, 0.38, 0.12, conf=0.92),
                _ent("coin", 0.68, 0.40, 0.06, conf=0.88),
                _ent("coin", 0.72, 0.48, 0.06, conf=0.88),
            ],
            now=90.0,
        )
        self.assertEqual(d_cd.action, "RIGHT")
        self.assertEqual(d_cd.reason, "early_dodge_block")

        # 11. Safety STILL strictly beats coins during dodge: if L2 has coins + a block while L0 is clear, pick L0!
        p_safe_dodge = BearRunPlanner()
        p_safe_dodge.ego_lane = 1
        d_sd = p_safe_dodge.decide(
            [
                _ent("block", 0.50, 0.38, 0.12, conf=0.92),
                _ent("block", 0.70, 0.42, 0.12, conf=0.90),
                _ent("coin", 0.68, 0.46, 0.06, conf=0.88),
            ],
            now=100.0,
        )
        self.assertEqual(d_sd.action, "LEFT")

        # 12. 3-lane gopher_pit / rolling_log + far jump_barrier coin corridor: Bear on L0 shifts RIGHT to L1
        #     to sweep the L1 coin arc BEFORE jumping, while staying NOOP once the pit is close (by=0.40).
        p_pit_coin = BearRunPlanner()
        p_pit_coin.ego_lane = 0
        d_pc = p_pit_coin.decide(
            [
                _ent("gopher_pit", 0.50, 0.30, 0.32, conf=0.85),
                _ent("jump_barrier", 0.50, 0.28, 0.10, conf=0.88),
                _ent("coin", 0.50, 0.35, 0.06, conf=0.88),
                _ent("coin", 0.50, 0.42, 0.06, conf=0.88),
            ],
            now=110.0,
        )
        self.assertEqual(d_pc.action, "RIGHT")
        self.assertEqual(d_pc.reason, "chase_coin")
        p_pit_close = BearRunPlanner()
        p_pit_close.ego_lane = 0
        d_pc_close = p_pit_close.decide(
            [
                _ent("gopher_pit", 0.50, 0.40, 0.42, conf=0.85),
                _ent("coin", 0.50, 0.42, 0.06, conf=0.88),
                _ent("coin", 0.50, 0.48, 0.06, conf=0.88),
            ],
            now=120.0,
        )
        self.assertEqual(d_pc_close.action, "NOOP")

        # 13. Exact 20261221_104756 regression: L0 Bear seeing far L0+L1 excavator (by=0.28) with a closer L1 block
        #     (by=0.38) MUST NOT DOUBLE_RIGHT straight sideways into the L1 block (wait for L1 block to pass first!).
        p_mid_blk = BearRunPlanner()
        p_mid_blk.ego_lane = 0
        d_mb = p_mid_blk.decide(
            [
                _ent("excavator", 0.42, 0.28, 0.16, conf=0.65),
                _ent("block", 0.52, 0.38, 0.12, conf=0.95),
            ],
            now=130.0,
        )
        self.assertEqual(d_mb.action, "NOOP")

        # 14. Exact 20261221_104822 regression: within 1.5s of escaping an excavator to L2, do NOT chase a far L1
        #     mushroom (by=0.31) back into L1 while the excavator is still passing beside Bear.
        p_mush_exc = BearRunPlanner()
        p_mush_exc.ego_lane = 0
        d_e = p_mush_exc.decide([_ent("excavator", 0.42, 0.30, 0.18, conf=0.80)], now=140.0)
        self.assertEqual(d_e.action, "DOUBLE_RIGHT")
        p_mush_exc.notify_executed(d_e.action, now=140.0)
        d_no_mush = p_mush_exc.decide([_ent("mushroom", 0.50, 0.31, 0.08, conf=0.70)], now=141.0)
        self.assertEqual(d_no_mush.action, "NOOP")

        # 15. Exact 20261221_105514 tiger_egg regression: immediately after chase_tiger_egg L0->L1, Bear must hold L1
        #     in invincible tiger_mount_rampage NOOP instead of veering RIGHT on a trailing L1 block (and mount tiger at by=0.88 still refreshes).
        p_egg = BearRunPlanner()
        p_egg.ego_lane = 0
        d_egg = p_egg.decide([_ent("tiger_egg", 0.50, 0.38, 0.10, conf=0.90)], now=150.0)
        self.assertEqual(d_egg.action, "RIGHT")
        self.assertEqual(d_egg.reason, "chase_tiger_egg")
        p_egg.notify_executed(d_egg.action, now=150.0)
        d_hold_l1 = p_egg.decide([_ent("block", 0.50, 0.38, 0.12, conf=0.92)], now=150.5)
        self.assertEqual(d_hold_l1.action, "NOOP")
        self.assertEqual(d_hold_l1.reason, "tiger_mount_rampage")
        d_hold_mount = p_egg.decide(
            [_ent("tiger", 0.50, 0.88, 0.28, conf=0.85), _ent("block", 0.50, 0.45, 0.14, conf=0.92)],
            now=152.5,
        )
        self.assertEqual(d_hold_mount.action, "NOOP")
        self.assertEqual(d_hold_mount.reason, "tiger_mount_rampage")

        # 16. Exact 20261221_110130 river-mushroom coin-trap regression: L1 mushroom (cx=0.48, within 0.02 of bl_m=0.46)
        #     with 3 coins in L0 MUST hold L1 (NOOP) and NEVER lure Bear LEFT off L1 into the river!
        p_river = BearRunPlanner()
        p_river.ego_lane = 1
        d_stay_mush = p_river.decide(
            [
                _ent("mushroom", 0.48, 0.35, 0.16, conf=0.90),
                _ent("coin", 0.30, 0.36, 0.05, conf=0.85),
                _ent("coin", 0.32, 0.44, 0.05, conf=0.85),
                _ent("coin", 0.34, 0.52, 0.05, conf=0.85),
            ],
            now=160.0,
        )
        self.assertEqual(d_stay_mush.action, "NOOP")
        self.assertEqual(d_stay_mush.reason, "hold_mushroom")

        # 17. Exact 20261221_123407 / 124026 (5,897m & 5,922m) giant foreground flying-coin regression:
        #     A round flying coin misclassified as `mushroom 0.89` (box 310x325 -> h/w=1.05) MUST NOT freeze Bear
        #     in `mushroom_airborne` while an excavator looms ahead!
        p_fcoin = BearRunPlanner()
        p_fcoin.ego_lane = 0
        p_fcoin.decide([_ent("mushroom", 0.56, 0.69, 0.56, conf=0.89, box=(155, 340, 465, 665))], now=170.0)
        self.assertFalse(p_fcoin.is_mushroom_airborne(now=170.1))
        d_exc_after = p_fcoin.decide(
            [
                _ent("bear_run", 0.50, 0.70, 0.25, conf=0.95),
                _ent("excavator", 0.42, 0.40, 0.32, conf=0.89),
            ],
            now=170.2,
        )
        self.assertNotEqual(d_exc_after.reason, "mushroom_airborne")

        # 18. Exact 20261221_124250 regression: optional 2-lane mushroom from L0 -> L2 MUST take a single clean step
        #     to L1 (`chase_mushroom_step`) instead of firing a blind 0.85s DOUBLE_RIGHT that can desync ego_lane!
        p_mstep = BearRunPlanner()
        p_mstep.ego_lane = 0
        d_mstep = p_mstep.decide([_ent("mushroom", 0.72, 0.38, 0.14, conf=0.85)], now=180.0)
        self.assertEqual(d_mstep.action, "RIGHT")
        self.assertEqual(d_mstep.reason, "chase_mushroom_step")

        # 19. Exact 20261221_131904 (453m) close single-lane block bleed regression: Bear safely in L2 passing a close
        #     L1 block (cx=0.45, by=0.64, w=0.31) MUST NOT let perspective width bleed into L2 and trigger suicide LEFT!
        p_bleed = BearRunPlanner()
        p_bleed.ego_lane = 2
        p_bleed.mapper.apply_lane(2)
        d_bleed = p_bleed.decide(
            [_ent("block", 0.40, 0.64, 0.31, conf=0.95), _ent("coin", 0.66, 0.44, 0.07, conf=0.89)],
            now=190.0,
        )
        self.assertNotEqual(d_bleed.action, "LEFT")

        # 20. Exact 20261221_1321 (7,213m) beach L0+L1 excavator regression: Bear in L0 facing an excavator whose left
        #     track deeply intrudes into L0 (ex1=0.46 vs bl_e=0.56 -> pen_l0=0.10 > 0.35*center_w) MUST classify it as
        #     (0, 1) and escape DOUBLE_RIGHT to L2 instead of staying NOOP in L0!
        p_beach_exc = BearRunPlanner()
        p_beach_exc.ego_lane = 0
        p_beach_exc.mapper.apply_lane(0)
        d_bexc = p_beach_exc.decide([_ent("excavator", 0.70, 0.56, 0.48, conf=0.86)], now=200.0)
        self.assertEqual(d_bexc.action, "DOUBLE_RIGHT")
        self.assertGreater(d_bexc.lane_threats[0], 0.0)

        # 21. Exact 20261221_133700 (990m) L2-perspective L1-block regression: when Bear is in L2, the L1 block at
        #     cx=0.32, by=0.46 MUST classify into L1 (NOT L0!) so a distant L2 tiger at by=0.32 NEVER triggers
        #     early_dodge_tiger LEFT straight into the L1 block!
        p_l2_blk = BearRunPlanner()
        p_l2_blk.ego_lane = 2
        p_l2_blk.mapper.apply_lane(2)
        self.assertEqual(p_l2_blk.mapper.classify_lane(0.32, 0.46), 1)
        d_no_suicide = p_l2_blk.decide(
            [
                _ent("block", 0.32, 0.46, 0.16, conf=0.97),
                _ent("tiger", 0.49, 0.32, 0.08, conf=0.45),
            ],
            now=210.0,
        )
        self.assertNotEqual(d_no_suicide.action, "LEFT")

        # 22. Narrow single-lane static `block` with coins in front: hold ego lane to eat the coins before dodging
        #     at y=0.39, and cleanly sidestep once the block reaches y=0.43.
        p_blk_coin = BearRunPlanner()
        p_blk_coin.ego_lane = 1
        d_eat = p_blk_coin.decide(
            [
                _ent("block", 0.50, 0.39, 0.11, conf=0.92),
                _ent("coin", 0.50, 0.47, 0.06, conf=0.88),
                _ent("coin", 0.50, 0.54, 0.06, conf=0.88),
            ],
            now=220.0,
        )
        self.assertEqual(d_eat.action, "NOOP")
        self.assertEqual(d_eat.reason, "hold_coins_before_block")
        d_dodge = p_blk_coin.decide(
            [
                _ent("block", 0.50, 0.43, 0.12, conf=0.94),
                _ent("coin", 0.50, 0.54, 0.06, conf=0.88),
            ],
            now=220.4,
        )
        self.assertIn(d_dodge.action, ("LEFT", "RIGHT"))

        # 23. Exact 20261221_213046 (4,932m) beach boulder->tiger combo regression:
        #     Bear just stepped L1->L0 (`_prev_lane=1`) 0.7s ago to clear a giant boulder; now a fast oncoming L0 tiger
        #     reaches by=0.41 while the next L1 boulder is still distant at by=0.35. Bear MUST immediately step RIGHT
        #     back into L1 instead of waiting until y=0.46 and colliding with the tiger!
        p_bt = BearRunPlanner()
        p_bt.ego_lane = 1
        p_bt.notify_executed("LEFT", now=229.3)  # ego_lane=0, _prev_lane=1
        p_bt.mapper.apply_lane(0)
        d_bt = p_bt.decide(
            [
                _ent("tiger", 0.45, 0.41, 0.13, conf=0.87),
                _ent("block", 0.59, 0.35, 0.14, conf=0.83),
                _ent("block", 0.74, 0.42, 0.12, conf=0.94),
            ],
            now=230.0,
        )
        self.assertEqual(d_bt.action, "RIGHT")
        self.assertEqual(d_bt.reason, "dodge_tiger")

        # 24. Exact 20261221_214423 (5,735m frame_08988) high-speed beach tiger->boulder regression:
        #     Oncoming L0 tiger at by=0.375 vs static L1 boulder at by=0.350 MUST dodge RIGHT immediately at 0.375
        #     (waiting until 0.40 leaves <300ms before face impact at 5,000m+ speed).
        p_bt2 = BearRunPlanner()
        p_bt2.ego_lane = 1
        p_bt2.notify_executed("LEFT", now=239.2)
        p_bt2.mapper.apply_lane(0)
        d_bt2 = p_bt2.decide(
            [
                _ent("tiger", 0.46, 0.375, 0.11, conf=0.72),
                _ent("block", 0.58, 0.350, 0.14, conf=0.90),
                _ent("block", 0.72, 0.395, 0.12, conf=0.88),
            ],
            now=240.0,
        )
        self.assertEqual(d_bt2.action, "RIGHT")
        self.assertEqual(d_bt2.reason, "dodge_tiger")

        # 25. Exact 20261221_221512 (4,927m frame_07642) giant beach boulder + front coins regression:
        #     A 2-lane beach boulder labeled `block` at by=0.415 with norm_w=0.22 (>1.55*center_w) MUST be treated as
        #     multi-lane (1, 2) and IMMEDIATELY dodge LEFT into L0 — NEVER hold in L1 for the coin in front!
        p_boulder = BearRunPlanner()
        p_boulder.ego_lane = 1
        d_boulder = p_boulder.decide(
            [
                _ent("block", 0.54, 0.415, 0.22, conf=0.92),
                _ent("coin", 0.50, 0.45, 0.05, conf=0.87),
                _ent("coin", 0.41, 0.43, 0.06, conf=0.84),
            ],
            now=250.0,
        )
        self.assertEqual(d_boulder.action, "LEFT")
        self.assertGreater(d_boulder.lane_threats[1], 0.0)
        self.assertGreater(d_boulder.lane_threats[2], 0.0)


if __name__ == "__main__":
    unittest.main()
