import sys
import unittest
from pathlib import Path
from unittest.mock import Mock
import cv2
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from runner_agent.capture.playwright_browser import PlaywrightBrowserSession


class CompositeCaptureTests(unittest.TestCase):
    def test_composite_crop_does_not_scroll_or_resize_the_page(self):
        session=object.__new__(PlaywrightBrowserSession)
        session.canvas=Mock()
        session.canvas.bounding_box.return_value={'x':-10,'y':-5,'width':60,'height':40}
        session.page=Mock()
        _,jpg=cv2.imencode('.jpg',np.full((80,100,3),80,np.uint8))
        session.page.screenshot.return_value=jpg.tobytes()
        self.assertEqual(session._composite_capture().shape,(35,50,3))
        session.canvas.screenshot.assert_not_called()
        session.page.set_viewport_size.assert_not_called()
        self.assertFalse(session.page.screenshot.call_args.kwargs['full_page'])

    def test_disappearing_canvas_still_returns_the_visible_page(self):
        session=object.__new__(PlaywrightBrowserSession)
        session.canvas=Mock()
        session.canvas.bounding_box.return_value=None
        session.page=Mock()
        _,jpg=cv2.imencode('.jpg',np.full((80,100,3),80,np.uint8))
        session.page.screenshot.return_value=jpg.tobytes()
        self.assertEqual(session._composite_capture().shape,(80,100,3))
