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

    @unittest.skipUnless(sys.platform == "win32", "Windows batch launcher")
    def test_batch_missing_weights_exits_without_pause(self):
        completed = subprocess.run(["cmd.exe", "/d", "/c", str(ROOT / "run_ar_mask.bat"),
                                    "--check-runtime", "--weights", str(ROOT / "missing-test-weights.pt")],
                                   capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        self.assertEqual(completed.returncode, 1)
        self.assertIn("Model weights not found", completed.stderr.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
