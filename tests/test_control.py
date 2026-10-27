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

    def test_canvas_capture_includes_matching_status_in_one_browser_call(self):
        import base64
        import cv2
        import numpy as np
        from runner_agent.capture.playwright_browser import PlaywrightBrowserSession
        session=object.__new__(PlaywrightBrowserSession)
        _,encoded=cv2.imencode('.jpg',np.full((20,30,3),80,np.uint8))
        capture={'image':'data:image/jpeg;base64,'+base64.b64encode(encoded).decode(),
                 'road':{'boundaries':[]},'status':{'phase':'running','hero_x':20,
                 'hero_y':5.5,'jumping':False,'rolling':False}}
        session.game_frame=SimpleNamespace(evaluate=Mock(return_value=capture))
        session.canvas=Mock()
        self.assertEqual(session.grab().shape,(20,30,3))
        self.assertEqual(session.last_game_status['observed_lane'],2)
        self.assertTrue(session.last_game_status['observed_grounded'])
        session.game_frame.evaluate.assert_called_once()
        session.canvas.screenshot.assert_not_called()

    def test_start_menu_click_waits_for_running_state(self):
        from runner_agent.capture.playwright_browser import PlaywrightBrowserSession
        session = object.__new__(PlaywrightBrowserSession)
        session.game_frame = Mock()
        session.canvas = Mock()
        session.canvas.bounding_box.return_value = {"width": 900, "height": 800}
        session.read_game_status = Mock(return_value={"phase": "menu", "tutorial_enabled": False,
                                                     "tutorial_completed": True})
        self.assertTrue(session.trigger_game_start())
        session.canvas.click.assert_called_once_with(position={"x": 450, "y": 520}, timeout=4000)
        session.game_frame.wait_for_function.assert_called_once()

    def test_already_running_game_is_not_clicked_again(self):
        from runner_agent.capture.playwright_browser import PlaywrightBrowserSession
        session = object.__new__(PlaywrightBrowserSession)
        session.game_frame = Mock()
        session.canvas = Mock()
        session.read_game_status = Mock(return_value={"phase": "running", "tutorial_enabled": False,
                                                     "tutorial_completed": True})
        self.assertTrue(session.trigger_game_start())
        session.canvas.click.assert_not_called()

    def test_game_over_screen_is_not_clicked_as_a_revive(self):
        from runner_agent.capture.playwright_browser import PlaywrightBrowserSession
        session = object.__new__(PlaywrightBrowserSession)
        session.game_frame = Mock()
        session.canvas = Mock()
        session.read_game_status = Mock(return_value={"phase": "game_over", "tutorial_enabled": False,
                                                     "tutorial_completed": True})
        with self.assertRaisesRegex(RuntimeError, "game_over"):
            session.trigger_game_start()
        session.canvas.click.assert_not_called()


if __name__ == "__main__":
    unittest.main()
