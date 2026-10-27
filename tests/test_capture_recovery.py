import contextlib,io,sys,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'src')]
import play_subway_surfers_sandbox as app
from runner_agent.decision.subway import DecisionResult
from runner_agent.ui.window_layout import WindowBounds
from runtime_workspace import isolated_runtime_workspace

class CaptureRecoveryTests(unittest.TestCase):
    def test_failed_capture_pumps_hud_and_never_dispatches(self):
        raw=np.zeros((360,640,3),np.uint8)
        session=Mock(last_road_projection=None,last_capture_started_at=None,last_capture_error='timeout')
        session.last_game_status={'phase':'running','observed_lane':1}
        session.grab.side_effect=[raw,raw,None,raw]
        detector=Mock()
        detector.detect.return_value=([],Mock(plot=Mock(return_value=raw)))
        engine=Mock(current_lane=1,smooth_threats=[0,0,0],lane_releases={},movement=Mock(phase='ground'))
        engine.evaluate.return_value=DecisionResult('NOOP','test',1,[0,0,0])
        hud=Mock(toggle_requested=False,manual_action=None,restart_requested=False)
        hud.render.return_value=raw
        hud.show.return_value=True
        with patch.multiple(app,PlaywrightBrowserSession=Mock(return_value=session),
             RunnerDetector=Mock(return_value=detector),SubwayDecisionEngine=Mock(return_value=engine),
             RunnerHUD=Mock(return_value=hud),desktop_work_area=Mock(return_value=(WindowBounds(0,0,1920,1080),1))),contextlib.redirect_stdout(io.StringIO()),isolated_runtime_workspace():
            app.main(['--observe','--max-frames','2'])
        self.assertEqual(hud.show.call_count,3)
        self.assertTrue(any(c.kwargs.get('runtime',{}).get('phase')=='capture_unavailable' for c in hud.render.call_args_list))
        session.send_action.assert_not_called()
        self.assertEqual(engine.reset.call_count,2)
        session.close.assert_called_once()
