import sys,unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from runner_agent.capture.playwright_browser import PlaywrightBrowserSession

class BrowserRebindingTests(unittest.TestCase):
    def test_ad_canvas_is_not_selected_without_game_engine(self):
        ad=Mock();ad.is_detached.return_value=False;ad.evaluate.return_value=False
        game=Mock();game.is_detached.return_value=False;game.evaluate.return_value=True
        session=object.__new__(PlaywrightBrowserSession)
        session.page=Mock(frames=[ad,game]);session.page.is_closed.return_value=False
        self.assertTrue(session._select_game_frame())
        self.assertIs(session.game_frame,game)
        self.assertIs(session.canvas,game.locator.return_value.first)

    def test_detached_frame_rebinds_runtime_hooks(self):
        session=object.__new__(PlaywrightBrowserSession)
        session.game_frame=Mock();session.game_frame.is_detached.return_value=True
        session._select_game_frame=Mock(return_value=True)
        session._bind_runtime=Mock()
        session._ensure_binding()
        session._select_game_frame.assert_called_once()
        session._bind_runtime.assert_called_once()

    def test_refresh_loading_state_is_reported_without_using_old_locator(self):
        session=object.__new__(PlaywrightBrowserSession)
        session.game_frame=None
        session._select_game_frame=Mock(return_value=False)
        session._bind_runtime=Mock()
        with self.assertRaisesRegex(RuntimeError,'iframe'):
            session._ensure_binding()
        session._bind_runtime.assert_not_called()

    def test_binding_generation_changes_only_for_a_new_game(self):
        session=object.__new__(PlaywrightBrowserSession)
        session.game_frame=Mock();session.game_frame.evaluate.side_effect=[True,False]
        session.binding_generation=0
        session._bind_runtime();session._bind_runtime()
        self.assertEqual(session.binding_generation,1)
