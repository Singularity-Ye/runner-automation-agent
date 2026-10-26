import json
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from runner_agent.decision.perspective import PerspectiveMapper
from runner_agent.decision.subway import SubwayDecisionEngine
from runner_agent.perception.schema import ObstacleEntity

FIXTURES = Path(__file__).parent / 'fixtures'


def image_fixture(name):
    # OpenCV's Windows path loader does not reliably accept Unicode paths.
    return cv2.imdecode(np.frombuffer((FIXTURES / name).read_bytes(), np.uint8), cv2.IMREAD_COLOR)


class PerspectiveTests(unittest.TestCase):
    def test_actual_crash_scene_preserves_empty_center_corridor(self):
        frame = image_fixture('right-train-before-turn.jpg')
        case = json.loads((FIXTURES / 'perspective-case.json').read_text(encoding='utf-8'))
        entities = [ObstacleEntity(r['name'], 0, r['confidence'], tuple(r['box']), r['y'],
                                  r['x'], (r['box'][2]-r['box'][0])/frame.shape[1],
                                  True, False, False) for r in case['detections']]
        engine = SubwayDecisionEngine()
        d = engine.evaluate(entities, frame=frame, now=1, captured_at=1)
        self.assertTrue(engine.mapper.is_ready(1))
        self.assertEqual([engine.mapper.classify_lane(e.norm_center_x, e.norm_bottom_y)
                          for e in entities], [0, 2])
        self.assertEqual(d.action, 'NOOP')
        self.assertGreaterEqual(d.lane_threats[2], 0.40)
        self.assertEqual(engine.current_lane, 1)

    def test_camera_shift_does_not_relabel_right_train_as_center(self):
        mapper = PerspectiveMapper()
        mapper.update(image_fixture('right-train-before-turn.jpg'), now=1)
        self.assertTrue(mapper.update(image_fixture('right-train-after-turn.jpg'), now=1.6))
        self.assertEqual(mapper.classify_lane(.521, .647), 2)

    def test_blank_frame_is_not_an_empty_safe_road(self):
        mapper = PerspectiveMapper()
        self.assertFalse(mapper.update(np.zeros((360, 640, 3), np.uint8), now=1))
        self.assertFalse(mapper.is_ready(1))
        d = SubwayDecisionEngine(mapper).evaluate([], now=1)
        self.assertEqual(d.action, 'NOOP')
        self.assertTrue(d.blocked)

    def test_lost_geometry_has_bounded_retention(self):
        mapper = PerspectiveMapper()
        mapper.update(image_fixture('right-train-before-turn.jpg'), now=1)
        mapper.update(np.zeros((360, 640, 3), np.uint8), now=1.2)
        self.assertTrue(mapper.is_ready(1.2))
        self.assertFalse(mapper.is_ready(1.4))

    def test_crossing_box_contributes_to_both_lanes(self):
        mapper = PerspectiveMapper()
        right = mapper.get_lane_boundaries(.75)[1]
        self.assertEqual(mapper.occupied_lanes(right-.01, .75, .08), (1, 2))

    def test_rails_are_scale_invariant(self):
        frame = image_fixture('right-train-before-turn.jpg')
        mapper = PerspectiveMapper()
        self.assertTrue(mapper.update(cv2.resize(frame, None, fx=2, fy=2), now=1))
        self.assertEqual(mapper.classify_lane(.543, .441), 2)


if __name__ == '__main__':
    unittest.main()
