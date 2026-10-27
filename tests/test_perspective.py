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

    def test_train_roof_protrusion_does_not_block_all_lanes(self):
        mapper = PerspectiveMapper(horizon_y=.2236, far_left=.4748,
                                   far_right=.4748, near_left=.3762, near_right=.6224)
        self.assertEqual(mapper.occupied_lanes(.485, .577, (354-265)/640), (1,))

    def test_grounded_player_anchor_resolves_repeated_rail_pattern(self):
        mapper = PerspectiveMapper()
        self.assertTrue(mapper.update(image_fixture('tunnel-grounded-start.jpg'),
                                      now=1, observed_lane=1))
        self.assertAlmostEqual((mapper.near_left+mapper.near_right)/2, .5, delta=.06)
        self.assertEqual(mapper.classify_lane(.529, .425), 2)

    def test_rails_are_scale_invariant(self):
        frame = image_fixture('right-train-before-turn.jpg')
        mapper = PerspectiveMapper()
        self.assertTrue(mapper.update(cv2.resize(frame, None, fx=2, fy=2), now=1))
        self.assertEqual(mapper.classify_lane(.543, .441), 2)

    def test_native_camera_projects_three_known_track_centers(self):
        case = json.loads((FIXTURES / 'camera-ground-projection.json').read_text(encoding='utf-8'))
        mapper = PerspectiveMapper()
        mapper.apply_projection(case['boundaries'], now=1)
        for lane, points in enumerate(case['centers']):
            for point in points:
                self.assertEqual(mapper.classify_lane(point['x'], point['y']), lane)
        self.assertEqual(mapper.diagnostics()['source'], 'camera')
        self.assertTrue(mapper.is_ready(1.3))
        self.assertFalse(mapper.is_ready(1.4))

    def test_camera_calibration_follows_height_and_horizontal_translation(self):
        case = json.loads((FIXTURES / 'camera-ground-projection.json').read_text(encoding='utf-8'))
        for points in case['boundaries'] + case['centers']:
            for point in points:
                point['x'] -= .1
                point['y'] += .15
        mapper = PerspectiveMapper()
        mapper.apply_projection(case['boundaries'], now=1)
        for lane, points in enumerate(case['centers']):
            for point in points:
                self.assertEqual(mapper.classify_lane(point['x'], point['y']), lane)

    def test_invalid_camera_points_cannot_replace_calibration(self):
        mapper = PerspectiveMapper()
        before = mapper.diagnostics()
        with self.assertRaises(ValueError):
            mapper.apply_projection([[{'x':float('nan'), 'y':.5}, {'x':.5, 'y':.3}]] * 2, now=1)
        self.assertEqual(mapper.diagnostics(), before)

    def test_rendered_vanishing_point_corrects_ideal_camera_lane_bias(self):
        case = json.loads((FIXTURES / 'camera-ground-projection.json').read_text(encoding='utf-8'))
        mapper = PerspectiveMapper()
        mapper.update(image_fixture('tunnel-grounded-start.jpg'), now=1, observed_lane=1)
        mapper.apply_projection(case['boundaries'], now=1)
        self.assertEqual(mapper.diagnostics()['source'], 'camera+rails')
        # The actual center train was initially mislabeled left by camera-only projection.
        self.assertEqual(mapper.classify_lane(.462, .390), 1)
        self.assertEqual(mapper.classify_lane(.543, .441), 2)


if __name__ == '__main__':
    unittest.main()
