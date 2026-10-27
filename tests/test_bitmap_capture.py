import sys,base64,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import cv2
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from runner_agent.capture.playwright_browser import PlaywrightBrowserSession

class BitmapCaptureTests(unittest.TestCase):
    def session(self,phase):
        s=object.__new__(PlaywrightBrowserSession)
        _,encoded=cv2.imencode('.jpg',np.full((20,30,3),80,np.uint8))
        capture={'image':'data:image/jpeg;base64,'+base64.b64encode(encoded).decode(),
                 'road':None,'status':{'phase':phase,'hero_x':0}}
        s.game_frame=SimpleNamespace(evaluate=Mock(return_value=capture))
        s.canvas=Mock();s.page=Mock()
        s._composite_capture=Mock(side_effect=AssertionError('automatic screenshot forbidden'))
        return s
    def test_menu_and_collision_do_not_switch_to_browser_screenshots(self):
        for phase in ['menu','collision','game_over','running']:
            s=self.session(phase)
            self.assertEqual(s.grab().shape,(20,30,3))
            self.assertEqual(s.last_game_status['phase'],phase)
            s._composite_capture.assert_not_called()
            s.page.screenshot.assert_not_called()
            s.canvas.screenshot.assert_not_called()
    def test_invalid_bitmap_pauses_instead_of_triggering_a_screenshot_fallback(self):
        s=self.session('running')
        s.game_frame.evaluate.return_value=None
        self.assertIsNone(s.grab())
        self.assertTrue(s.last_capture_error)
        s._composite_capture.assert_not_called()
