import contextlib
import io
import os
import subprocess
import sys
import unittest
import numpy as np
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
import play_ar_mask
import runner_agent


class ARSessionTests(unittest.TestCase):
    def components(self):
        capture = Mock(region={"left": 0, "top": 0, "width": 640, "height": 360})
        capture.grab.return_value = np.zeros((360, 640, 3), np.uint8)
        capture_class = Mock(return_value=capture)
        capture_class.load_saved_roi.return_value = capture.region
        detector = Mock(model=SimpleNamespace(names={0: "train"}))
        detector.detect.return_value = ([], None)
        controller = Mock()
        mask = Mock(autopilot_enabled=False, resnip_requested=False)
        mask.poll_hotkeys.return_value = True
        return capture, controller, mask, {
            "MssScreenCapture": capture_class,
            "RunnerDetector": Mock(return_value=detector),
            "KeyboardActionController": Mock(return_value=controller),
            "SubwayARMask": Mock(return_value=mask),
        }

    def test_assist_mode_never_sends_keys_and_closes_resources(self):
        capture, controller, mask, replacements = self.components()
        with patch.multiple(runner_agent, **replacements), contextlib.redirect_stdout(io.StringIO()):
            play_ar_mask.run_ar_session(auto_start_autopilot=False, max_frames=2, start_delay=0)
        controller.execute.assert_not_called()
        self.assertEqual(mask.render.call_count, 2)
        capture.close.assert_called_once()
        mask.close.assert_called_once()
        replacements["MssScreenCapture"].visual_snip_selection.assert_not_called()

    def test_capture_closes_when_model_loading_fails(self):
        capture, _, mask, replacements = self.components()
        replacements["RunnerDetector"].side_effect = RuntimeError("bad weights")
        with patch.multiple(runner_agent, **replacements), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "bad weights"):
                play_ar_mask.run_ar_session(start_delay=0)
        capture.close.assert_called_once()
        mask.close.assert_not_called()

    def test_assist_flag_cannot_be_overridden_by_f8(self):
        _, controller, mask, replacements = self.components()
        def toggle_control():
            mask.autopilot_enabled = True
            return True
        mask.poll_hotkeys.side_effect = toggle_control
        with patch.multiple(runner_agent, **replacements), contextlib.redirect_stdout(io.StringIO()):
            play_ar_mask.run_ar_session(auto_start_autopilot=False, max_frames=2, start_delay=0)
        controller.execute.assert_not_called()
        self.assertFalse(mask.autopilot_enabled)


class LauncherProcessTests(unittest.TestCase):
    def test_help_works_without_third_party_packages(self):
        completed = subprocess.run([sys.executable, "-S", "-B", str(ROOT / "play_ar_mask.py"), "--help"],
                                   capture_output=True, stdin=subprocess.DEVNULL, timeout=15)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn(b"--no-autopilot", completed.stdout)

    @unittest.skipUnless(sys.platform == "win32", "Windows batch launcher")
    def test_batch_runs_from_other_directory_with_closed_stdin(self):
        completed = subprocess.run(["cmd.exe", "/d", "/c", str(ROOT / "run_ar_mask.bat"),
                                    "--check-runtime"], cwd=ROOT.parent,
                                   capture_output=True, stdin=subprocess.DEVNULL, timeout=30,
                                   env={**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "ascii"})
        output = completed.stdout.decode("utf-8")
        self.assertEqual(completed.returncode, 0, completed.stderr.decode("utf-8"))
        self.assertIn("[OK] Desktop dependencies", output)

    def test_mumu_viewport_prefers_child_render_and_falls_back_to_topbar_crop(self):
        from runner_agent.capture.screen import MssScreenCapture

        child = MssScreenCapture._select_mumu_viewport(
            (1340, 0, 1920, 1030),
            [(1340, 0, 1920, 44), (1342, 44, 1918, 1028)],
        )
        self.assertEqual(child, {"left": 1342, "top": 44, "width": 576, "height": 984})

        fallback = MssScreenCapture._select_mumu_viewport((1340, 0, 1920, 1030), [])
        self.assertEqual(fallback["left"], 1342)
        self.assertGreaterEqual(fallback["top"], 36)
        self.assertEqual(fallback["width"], 576)
        self.assertLess(fallback["height"], 1030)

        buried_lobby = MssScreenCapture._rank_mumu_candidate(
            "MuMu模拟器", (641, 323, 1927, 1153),
            uncovered_hits=0, has_child_viewport=False, z_rank=5,
        )
        active_game = MssScreenCapture._rank_mumu_candidate(
            "MuMu安卓设备", (1750, 0, 2560, 1390),
            uncovered_hits=5, has_child_viewport=True, z_rank=1,
        )
        self.assertGreater(active_game, buried_lobby)
        self.assertTrue(
            MssScreenCapture._should_skip_mumu_candidate(
                "MuMu模拟器", (639, 285, 1929, 1155), has_child_viewport=False
            )
        )
        self.assertTrue(
            MssScreenCapture._should_skip_mumu_candidate(
                "MuMu模拟器", (192, 200, 1588, 1138), has_child_viewport=True
            )
        )
        self.assertTrue(
            MssScreenCapture._should_skip_mumu_candidate(
                "Bear Run Clean MuMu Dataset Collector", (190, 204, 1590, 1140), has_child_viewport=False
            )
        )
        self.assertTrue(
            MssScreenCapture._should_skip_mumu_candidate(
                "Subway-Bear-CV - Aetheric...", (-11, -11, 2571, 1379), has_child_viewport=False
            )
        )
        self.assertFalse(
            MssScreenCapture._should_skip_mumu_candidate(
                "地鐵跑酷", (1728, 5, 2472, 1374), has_child_viewport=True
            )
        )
        self.assertFalse(
            MssScreenCapture._should_skip_mumu_candidate(
                "熊出没之熊大快跑", (1728, 5, 2472, 1374), has_child_viewport=True
            )
        )

    def test_is_mumu_play_screen_detects_end_screen_and_skips_active_rails(self):
        frame = np.full((1000, 560, 3), 90, dtype=np.uint8)
        frame[900:955, 347:521] = (40, 175, 45)  # BGR green PLAY button
        frame[900:955, 28:135] = (170, 95, 35)   # BGR blue HOME button

        not_ready_mapper = SimpleNamespace(is_ready=lambda: False)
        ready_mapper = SimpleNamespace(is_ready=lambda: True)
        self.assertTrue(play_ar_mask.is_mumu_play_screen(frame, not_ready_mapper))
        self.assertFalse(play_ar_mask.is_mumu_play_screen(frame, ready_mapper))
        self.assertFalse(play_ar_mask.is_mumu_play_screen(np.full((1000, 560, 3), 120, np.uint8), not_ready_mapper))
        self.assertFalse(play_ar_mask.is_mumu_save_me_screen(frame, not_ready_mapper))

    def test_is_mumu_save_me_screen_detects_modal_and_skips_active_rails(self):
        frame = np.full((1000, 560, 3), 20, dtype=np.uint8)
        frame[330:460, 56:504] = (235, 235, 235)   # White/gray modal card top
        frame[490:555, 110:420] = (195, 115, 25)   # BGR blue key button
        frame[595:660, 95:390] = (45, 185, 50)     # BGR green ad button

        not_ready_mapper = SimpleNamespace(is_ready=lambda: False)
        ready_mapper = SimpleNamespace(is_ready=lambda: True)
        self.assertTrue(play_ar_mask.is_mumu_save_me_screen(frame, not_ready_mapper))
        self.assertFalse(play_ar_mask.is_mumu_save_me_screen(frame, ready_mapper))
        self.assertFalse(play_ar_mask.is_mumu_play_screen(frame, not_ready_mapper))
        self.assertFalse(play_ar_mask.is_mumu_ad_unavailable_screen(frame, not_ready_mapper))

        waiting_frame = frame.copy()
        waiting_frame[595:660, 95:390] = (145, 145, 145)  # Gray 等待中 button
        self.assertTrue(play_ar_mask.is_mumu_save_me_screen(waiting_frame, not_ready_mapper))

    def test_is_mumu_ad_unavailable_screen_detects_blue_modal_and_red_close(self):
        frame = np.full((1000, 560, 3), 25, dtype=np.uint8)
        frame[325:580, 56:504] = (205, 130, 35)   # BGR blue modal
        frame[295:345, 488:538] = (40, 40, 215)   # BGR red X close button
        not_ready_mapper = SimpleNamespace(is_ready=lambda: False)
        ready_mapper = SimpleNamespace(is_ready=lambda: True)
        self.assertTrue(play_ar_mask.is_mumu_ad_unavailable_screen(frame, not_ready_mapper))
        self.assertFalse(play_ar_mask.is_mumu_ad_unavailable_screen(frame, ready_mapper))
        self.assertFalse(play_ar_mask.is_mumu_save_me_screen(frame, not_ready_mapper))

    def test_prune_mumu_runs_keeps_latest_runs_only(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for tag in ("20261129_100000", "20261129_110000", "20261129_120000", "20261129_130000"):
                d = root / tag
                d.mkdir()
                (d / "frame_00001.jpg").write_bytes(b"jpg")
            play_ar_mask._prune_mumu_runs(root, max_runs=3)
            remaining = sorted(p.name for p in root.iterdir())
            self.assertEqual(remaining, ["20261129_110000", "20261129_120000", "20261129_130000"])

    def test_save_crash_snapshot_isolates_and_prunes_old_crashes(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            crashes_root = Path(tmp) / "crashes"
            img = np.zeros((32, 32, 3), dtype=np.uint8)
            for idx in range(1, 5):
                out = play_ar_mask._save_crash_snapshot(
                    crashes_root, idx, idx * 100, [(idx * 100 - 1, img), (idx * 100, img)], max_crashes=2
                )
                self.assertTrue((out / f"frame_{idx * 100:05d}.jpg").is_file())
            remaining = sorted(p.name for p in crashes_root.iterdir())
            self.assertEqual(remaining, ["crash_003_f00300", "crash_004_f00400"])

    def test_f10_burst_frames_outrank_color_mining(self):
        import importlib.util
        import tempfile
        import cv2

        spec = importlib.util.spec_from_file_location("mine_mumu_hard_examples", ROOT / "tools" / "mine_mumu_hard_examples.py")
        miner = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        sys.modules[spec.name] = miner
        spec.loader.exec_module(miner)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            burst_raw = tmp_root / "bursts" / "20261129_171000_f00050" / "raw"
            burst_raw.mkdir(parents=True)
            img = np.full((120, 80, 3), 140, dtype=np.uint8)
            ok, buf = cv2.imencode(".jpg", img)
            self.assertTrue(ok)
            (burst_raw / "frame_00050.jpg").write_bytes(buf.tobytes())

            cands = miner.collect_candidates(tmp_root / "missing_runs", bursts_dir=tmp_root / "bursts")
            self.assertEqual(len(cands), 1)
            self.assertEqual(cands[0].priority, 4)
            self.assertIn("manual_f10_burst", cands[0].reasons)

    def test_quick_label_yolo_roundtrip_and_hit_testing(self):
        import importlib.util
        import tempfile

        spec = importlib.util.spec_from_file_location("quick_label_yolo", ROOT / "tools" / "quick_label_yolo.py")
        ql = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        sys.modules[spec.name] = ql
        spec.loader.exec_module(ql)

        box_big = ql.YoloBox.from_xyxy(1, 100, 100, 500, 700, 1000, 1000)
        box_small = ql.YoloBox.from_xyxy(13, 200, 200, 300, 350, 1000, 1000)
        self.assertEqual(ql.find_containing_box([box_big, box_small], 250, 250, 1000, 1000), 1)
        self.assertEqual(ql.find_containing_box([box_big, box_small], 120, 120, 1000, 1000), 0)
        self.assertIsNone(ql.find_containing_box([box_big, box_small], 20, 20, 1000, 1000))

        with tempfile.TemporaryDirectory() as tmp:
            lbl = Path(tmp) / "sample.txt"
            ql.save_yolo_boxes(lbl, [box_small])
            loaded = ql.load_yolo_boxes(lbl)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0].cls_id, 13)
            self.assertAlmostEqual(loaded[0].cx, 0.25, places=4)
            self.assertAlmostEqual(loaded[0].cy, 0.275, places=4)

        bear_quick, bear_default = ql.build_quick_classes(["lethal_block", "jump_obstacle", "roll_obstacle", "ramp"])
        self.assertEqual(bear_default, 0)
        self.assertEqual(bear_quick, [("1", 0, "lethal_block"), ("2", 1, "jump_obstacle"), ("3", 2, "roll_obstacle"), ("4", 3, "ramp")])

    def test_capture_mumu_dataset_skips_static_frames(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location("capture_mumu_dataset", ROOT / "tools" / "capture_mumu_dataset.py")
        cap = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        sys.modules[spec.name] = cap
        spec.loader.exec_module(cap)

        frame_a = np.full((200, 100, 3), 80, dtype=np.uint8)
        frame_b = frame_a.copy()
        frame_b[40:120, 20:80] = 200
        ta = cap._thumb_signature(frame_a)
        tb = cap._thumb_signature(frame_b)
        self.assertTrue(cap._is_motion_frame(None, ta))
        self.assertFalse(cap._is_motion_frame(ta, ta.copy()))
        self.assertTrue(cap._is_motion_frame(ta, tb))

        fake_ctrl = SimpleNamespace(serial="127.0.0.1:16384", screen_w=1080, screen_h=1920, close=lambda: None)
        with patch.object(cap.AdbTouchController, "auto_connect", return_value=fake_ctrl):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cap._probe_mumu_adb()
            self.assertIn("127.0.0.1:16384", buf.getvalue())

    @unittest.skipUnless(sys.platform == "win32", "Windows batch launcher")
    def test_batch_missing_weights_exits_without_pause(self):
        completed = subprocess.run(["cmd.exe", "/d", "/c", str(ROOT / "run_ar_mask.bat"),
                                    "--check-runtime", "--weights", str(ROOT / "missing-test-weights.pt")],
                                   capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        self.assertEqual(completed.returncode, 1)
        self.assertIn("Model weights not found", completed.stderr.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
