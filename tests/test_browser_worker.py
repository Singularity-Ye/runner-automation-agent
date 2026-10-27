import sys
import time
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from runner_agent.capture.browser_worker import BrowserSessionWorker


class FakeBrowser:
    def __init__(self,delay=0):
        self.delay=delay
        self.last_game_status={'phase':'running','hero_x':0}
        self.last_road_projection=None
        self.last_action_error=None
    def start(self): pass
    def grab(self):
        time.sleep(self.delay)
        self.delay=0
        return np.full((20,30,3),80,np.uint8)
    def send_action(self,action):
        self.last_game_status['hero_x']=20
        return True
    def close(self): pass


class BrowserWorkerTests(unittest.TestCase):
    def test_frame_and_status_arrive_together(self):
        browser=BrowserSessionWorker(_factory=FakeBrowser)
        try:
            browser.start()
            self.assertEqual(browser.grab().shape,(20,30,3))
            self.assertEqual(browser.last_game_status['phase'],'running')
            self.assertTrue(browser.send_action('RIGHT'))
            self.assertEqual(browser.last_game_status['hero_x'],20)
        finally:
            browser.close()
        self.assertFalse(browser._process.is_alive())

    def test_timeout_returns_without_queueing_an_action_or_accepting_late_image(self):
        browser=BrowserSessionWorker(_factory=FakeBrowser,delay=.7,capture_timeout=.05)
        try:
            browser.start()
            t=time.monotonic()
            self.assertIsNone(browser.grab())
            self.assertLess(time.monotonic()-t,.3)
            self.assertFalse(browser.send_action('RIGHT'))
            self.assertIn('Stale',browser.last_action_error)
            time.sleep(.75)
            self.assertIsNone(browser.grab())
            self.assertIn('Late capture',browser.last_capture_error)
            self.assertEqual(browser.grab().shape,(20,30,3))
            self.assertEqual(browser.last_game_status['hero_x'],0)
        finally:
            browser.close()

    def test_close_can_release_a_stuck_browser_owner(self):
        browser=BrowserSessionWorker(_factory=FakeBrowser,delay=10,capture_timeout=.05)
        browser.start()
        self.assertIsNone(browser.grab())
        t=time.monotonic()
        browser.close()
        self.assertLess(time.monotonic()-t,4)
        self.assertFalse(browser._process.is_alive())
