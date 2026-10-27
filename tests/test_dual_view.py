import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'src'))
from runner_agent.ui.hud import RunnerHUD
from runner_agent.ui.window_layout import WindowBounds,split_work_area
from runner_agent.decision.subway import DecisionResult
import play_subway_surfers_sandbox as app
from runtime_workspace import isolated_runtime_workspace


class DualViewTests(unittest.TestCase):
    def test_overlay_does_not_change_raw_game_pixels(self):
        raw=np.full((360,640,3),80,np.uint8)
        before=raw.copy()
        decision=DecisionResult('LEFT','前方列车：切向相邻道',0,[0,.9,.7],source_lane=1)
        rendered=RunnerHUD().render(raw,decision,autopilot=False)
        self.assertTrue(np.array_equal(raw,before))
        self.assertGreater(rendered.shape[0],raw.shape[0])
        self.assertEqual(rendered.shape[1],raw.shape[1])

    def test_action_counts_only_include_dispatched_inputs(self):
        hud=RunnerHUD()
        raw=np.zeros((360,640,3),np.uint8)
        decision=DecisionResult('LEFT','test',0,[0,0,0],source_lane=1)
        hud.render(raw,decision,telemetry={'inferred':True,'inference_frames':1,'target_count':0})
        self.assertEqual(hud._sent_counts['LEFT'],0)
        decision.dispatched=True
        hud.render(raw,decision)
        self.assertEqual(hud._sent_counts['LEFT'],1)

    def test_cached_labels_never_freeze_camera_pixels(self):
        hud=RunnerHUD()
        d=DecisionResult('NOOP','test',1,[0,0,0])
        with patch('runner_agent.ui.hud.time.monotonic',return_value=10):
            hud.render(np.full((360,640,3),30,np.uint8),d)
            result=hud.render(np.full((360,640,3),180,np.uint8),d)
        self.assertTrue(np.all(result[100:120,100:120]==180))

    def test_layout_is_inside_work_area_with_a_gap(self):
        area=WindowBounds(100,30,2560,1368)
        left,right=split_work_area(area)
        self.assertLess(left.left+left.width,right.left)
        self.assertLessEqual(right.left+right.width,area.left+area.width)
        self.assertLessEqual(left.top+left.height,area.top+area.height)
        self.assertEqual(right.browser_bounds(1.5)['width'],round(right.width/1.5))

    def test_closing_observer_does_not_close_other_opencv_windows(self):
        hud=RunnerHUD()
        hud._window_initialized=True
        with patch('cv2.destroyWindow') as own,patch('cv2.destroyAllWindows') as all_windows:
            hud.close()
        own.assert_called_once_with(hud.window_name)
        all_windows.assert_not_called()

    def run_app(self,phase='running',manual=None):
        image=np.zeros((360,640,3),np.uint8)
        detector=Mock()
        detector.detect.return_value=([],Mock(plot=Mock(return_value=image)))
        session=Mock(last_road_projection=None)
        session.send_action.return_value=True
        session.grab.return_value=image
        session.read_game_status.return_value={'phase':phase,'observed_lane':1,
            'observed_grounded':True,'hero_y':5.5,'jumping':False}
        session.last_game_status=session.read_game_status.return_value
        engine=Mock(current_lane=1,smooth_threats=[0,.9,0],lane_releases={},movement=Mock(phase='ground'))
        engine.evaluate.return_value=DecisionResult('LEFT','避车',0,[0,.9,0],source_lane=1)
        hud=Mock(toggle_requested=False,manual_action=manual,restart_requested=False)
        hud.render.return_value=image
        hud.show.return_value=True
        with patch.multiple(app,RunnerDetector=Mock(return_value=detector),
                PlaywrightBrowserSession=Mock(return_value=session),
                SubwayDecisionEngine=Mock(return_value=engine),RunnerHUD=Mock(return_value=hud),
                desktop_work_area=Mock(return_value=(WindowBounds(0,0,1920,1080),1))), \
                contextlib.redirect_stdout(io.StringIO()), isolated_runtime_workspace():
            app.main(['--observe','--max-frames','2'])
        return session,engine,hud

    def test_observe_mode_never_dispatches_proposed_action(self):
        session,engine,hud=self.run_app()
        session.send_action.assert_not_called()
        self.assertEqual(engine.acknowledge.call_args.args[1],False)
        hud.close.assert_called_once()
        session.close.assert_called_once()

    def test_manual_key_dispatches_even_when_autopilot_is_off(self):
        session,engine,hud=self.run_app(manual='UP')
        session.send_action.assert_called_once_with('UP')
        self.assertEqual(engine.acknowledge.call_args.args[0].reason,'手动按键优先')

    def test_wasd_and_arrow_keys_map_to_manual_actions(self):
        hud=RunnerHUD()
        frame=np.zeros((360,640,3),np.uint8)
        with patch('cv2.namedWindow'),patch('cv2.resizeWindow'),patch('cv2.moveWindow'),patch('cv2.imshow'), \
             patch('cv2.getWindowProperty',return_value=1):
            for key,action in [(ord('w'),'UP'),(ord('a'),'LEFT'),(ord('s'),'DOWN'),(ord('d'),'RIGHT'),(2490368,'UP')]:
                with patch('cv2.waitKeyEx',return_value=key):
                    self.assertTrue(hud.show(frame))
                    self.assertEqual(hud.manual_action,action)

    def test_collision_keeps_observer_open_without_sending_inputs(self):
        session,engine,hud=self.run_app('collision')
        engine.evaluate.assert_not_called()
        session.send_action.assert_not_called()
        self.assertEqual(hud.show.call_count,2)


if __name__=='__main__':
    unittest.main()
