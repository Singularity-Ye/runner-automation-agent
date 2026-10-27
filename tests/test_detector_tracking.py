import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from runner_agent.perception.detector import RunnerDetector


class DetectorTrackingTests(unittest.TestCase):
    def detector(self,tracking,track_id):
        detector=object.__new__(RunnerDetector)
        detector.tracking,detector.imgsz,detector.conf_threshold=tracking,640,.22
        box=SimpleNamespace(cls=np.array([0]),conf=np.array([.8]),
            xyxy=np.array([[10,20,70,90]]),id=None if track_id is None else np.array([track_id]))
        result=SimpleNamespace(boxes=[box],names={0:'train'})
        detector.model=Mock()
        detector.model.predict.return_value=detector.model.track.return_value=[result]
        return detector

    def test_live_tracking_preserves_object_id_and_uses_bytetrack(self):
        detector=self.detector(True,42)
        objects,_=detector.detect(np.zeros((100,100,3),np.uint8))
        self.assertEqual(objects[0].track_id,42)
        kwargs=detector.model.track.call_args.kwargs
        self.assertEqual(kwargs['tracker'],'bytetrack.yaml')
        self.assertTrue(kwargs['persist'])
        detector.model.predict.assert_not_called()

    def test_still_image_prediction_does_not_carry_video_tracking_state(self):
        detector=self.detector(False,None)
        objects,_=detector.detect(np.zeros((100,100,3),np.uint8))
        self.assertIsNone(objects[0].track_id)
        detector.model.track.assert_not_called()


if __name__=='__main__':
    unittest.main()
