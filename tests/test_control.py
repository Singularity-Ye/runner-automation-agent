import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from runner_agent.control.keyboard import KeyboardActionController


class ControlTests(unittest.TestCase):
    def test_keyboard_cooldown_and_success_return(self):
        press = Mock()
        clock = Mock(side_effect=[1, 1.1, 1.3])
        controller = KeyboardActionController(press=press, clock=clock)
        self.assertTrue(controller.execute("UP"))
        self.assertFalse(controller.execute("LEFT"))
        self.assertTrue(controller.execute("LEFT"))
        self.assertEqual([c.args for c in press.call_args_list], [("up",), ("left",)])

    def test_keyboard_exception_does_not_report_or_commit_success(self):
        controller = KeyboardActionController(press=Mock(side_effect=RuntimeError("input failed")),
                                              clock=lambda: 1)
        with self.assertRaises(RuntimeError):
            controller.execute("UP")
        self.assertEqual(controller.last_action_time, float("-inf"))

    def test_browser_uses_actual_js_return_and_does_not_cooldown_on_failure(self):
        from runner_agent.capture.playwright_browser import PlaywrightBrowserSession
        session = object.__new__(PlaywrightBrowserSession)
        session.last_action_time = float("-inf")
        session.cooldown_seconds = 0.2
        session.game_frame = SimpleNamespace(evaluate=Mock(side_effect=[False, True]))
        with patch("runner_agent.capture.playwright_browser.time.monotonic", return_value=1):
            self.assertFalse(session.send_action("UP"))
            self.assertEqual(session.last_action_time, float("-inf"))
            self.assertTrue(session.send_action("UP"))
            self.assertFalse(session.send_action("UP"))
        self.assertEqual(session.game_frame.evaluate.call_count, 2)

    def test_browser_exception_is_reported_as_failure(self):
        from runner_agent.capture.playwright_browser import PlaywrightBrowserSession
        session = object.__new__(PlaywrightBrowserSession)
        session.last_action_time = float("-inf")
        session.cooldown_seconds = 0.2
        session.game_frame = SimpleNamespace(evaluate=Mock(side_effect=RuntimeError("frame gone")))
        self.assertFalse(session.send_action("LEFT"))
        self.assertIn("frame gone", session.last_action_error)
        self.assertEqual(session.last_action_time, float("-inf"))


if __name__ == "__main__":
    unittest.main()
