import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from self_eval import invalid_run_reason
from runner_agent.capture.playwright_browser import PlaywrightBrowserSession


class NormalModeAcceptanceTests(unittest.TestCase):
    def status(self, **changes):
        return {"phase": "running", "tutorial_enabled": False,
                "tutorial_completed": True, "game_over": False,
                "hero_z": -200, **changes}

    def test_incomplete_tutorial_cannot_start_even_with_hidden_overlay(self):
        with self.assertRaisesRegex(RuntimeError, "Tutorial"):
            PlaywrightBrowserSession._require_normal_mode(
                self.status(tutorial_completed=False))

    def test_reenabled_tutorial_invalidates_run_despite_saved_flag(self):
        status = self.status(tutorial_enabled=True)
        self.assertEqual(invalid_run_reason(status), "tutorial_or_unverified_mode")
        with self.assertRaises(RuntimeError):
            PlaywrightBrowserSession._require_normal_mode(status)

    def test_rewind_without_death_is_not_survival(self):
        self.assertEqual(invalid_run_reason(self.status(hero_z=-100), -400),
                         "distance_rewind")

    def test_normal_forward_motion_is_accepted(self):
        status = self.status()
        PlaywrightBrowserSession._require_normal_mode(status)
        self.assertIsNone(invalid_run_reason(status, -190))

    def test_menu_position_reset_after_real_death_is_not_tutorial_rewind(self):
        self.assertIsNone(invalid_run_reason(
            self.status(phase="game_over", game_over=True, hero_z=0), -500))

    def test_missing_mode_observation_is_not_accepted(self):
        self.assertEqual(invalid_run_reason({"phase": "running"}),
                         "tutorial_or_unverified_mode")

    def test_world_position_calibrates_all_three_lanes(self):
        for x, lane in [(-20, 0), (0, 1), (20, 2), (19.5, 2)]:
            self.assertEqual(PlaywrightBrowserSession.lane_from_position(x), lane)

    def test_transition_or_unknown_position_does_not_rewrite_lane(self):
        for x in (None, float("nan"), 10, -10, 40):
            self.assertIsNone(PlaywrightBrowserSession.lane_from_position(x))


if __name__ == "__main__":
    unittest.main()
