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

    def test_portrait_emulator_frame_calibrates_center_track_and_rejects_blank(self):
        frame = np.full((1024, 576, 3), 130, dtype=np.uint8)
        vx, vy = 0.48, 0.22
        center, pitch = 0.47, 0.85
        for rel in (-0.2, 0.2):
            nx_near = center + pitch * rel
            for dx in (-2, 0, 2):
                cv2.line(frame, (int(vx * 576) + dx, int(vy * 1024)),
                         (int(nx_near * 576) + dx, 1023), (235, 235, 235), 2)
        for y_px in range(520, 1000, 48):
            t = (y_px / 1024.0 - vy) / (1.0 - vy)
            xl = int((vx + t * ((center - pitch * 0.25) - vx)) * 576)
            xr = int((vx + t * ((center + pitch * 0.25) - vx)) * 576)
            cv2.line(frame, (xl, y_px), (xr, y_px), (80, 60, 40), 3)

        mapper = PerspectiveMapper()
        self.assertTrue(mapper.update(frame, now=1))
        self.assertTrue(mapper.is_ready(1))
        self.assertEqual(mapper.classify_lane(0.48, 0.61), 1)
        self.assertEqual(mapper.classify_lane(0.15, 0.55), 0)
        self.assertEqual(mapper.classify_lane(0.85, 0.55), 2)
        self.assertFalse(PerspectiveMapper().update(np.zeros((1024, 576, 3), np.uint8), now=1))

    def test_clipped_side_trains_in_portrait_stay_in_outer_lanes(self):
        from runner_agent.decision.obstacle_geometry import ObstacleGeometry
        from runner_agent.perception.schema import ObstacleEntity

        mapper = PerspectiveMapper(horizon_y=0.25, near_y=1.0, far_left=0.50, near_left=0.35, far_right=0.50, near_right=0.65)
        geo = ObstacleGeometry(mapper)
        # Replays exact clipped side train detections observed in 20261129_143559 f=644 & f=849
        left_train = ObstacleEntity(
            name='train', cls_id=0, confidence=0.82, box=(0, 600, 529, 1303),
            norm_bottom_y=0.999, norm_center_x=0.360, norm_w=0.721,
            is_lethal=True, is_jump=False, is_roll=False,
        )
        right_boxtrain = ObstacleEntity(
            name='boxtrain', cls_id=1, confidence=0.44, box=(254, 480, 734, 994),
            norm_bottom_y=0.762, norm_center_x=0.673, norm_w=0.654,
            is_lethal=True, is_jump=False, is_roll=False,
        )
        self.assertEqual(geo.locate_obstacle(left_train), (0, (0,)))
        self.assertEqual(geo.locate_obstacle(right_boxtrain), (2, (2,)))

        merged_both = ObstacleEntity(
            name='train', cls_id=0, confidence=0.40, box=(97, 430, 652, 1303),
            norm_bottom_y=0.999, norm_center_x=0.510, norm_w=0.756,
            is_lethal=True, is_jump=False, is_roll=False,
        )
        self.assertEqual(geo.locate_obstacle(merged_both), (1, (0, 1, 2)))

        # Replays 20261129_154058 f=0109: train spanning center+right touching x2=1.00
        wide_right = ObstacleEntity(
            name='train', cls_id=0, confidence=0.71, box=(161, 352, 734, 1304),
            norm_bottom_y=1.000, norm_center_x=0.610, norm_w=0.780,
            is_lethal=True, is_jump=False, is_roll=False,
        )
        lane, occ = geo.locate_obstacle(wide_right)
        self.assertIn(2, occ)

    def test_portrait_oblique_side_train_does_not_close_open_center_lane(self):
        from runner_agent.decision.obstacle_geometry import ObstacleGeometry
        from runner_agent.perception.schema import ObstacleEntity

        # Replays 20261129_155401 crash_001_f00287 (f=0251 & f=0263) with right-lane camera.
        mapper = PerspectiveMapper(
            horizon_y=0.2151, near_y=1.0, far_left=0.4814,
            far_right=0.4814, near_left=0.1548, near_right=0.6652,
        )
        mapper.is_portrait = True
        geo = ObstacleGeometry(mapper)
        f251 = ObstacleEntity(
            name='boxtrain', cls_id=1, confidence=0.94,
            box=(0.398 * 734, 0.271 * 1304, 0.738 * 734, 0.525 * 1304),
            norm_bottom_y=0.525, norm_center_x=0.568, norm_w=0.340,
            is_lethal=True, is_jump=False, is_roll=False,
        )
        f263 = ObstacleEntity(
            name='boxtrain', cls_id=1, confidence=0.77,
            box=(0.335 * 734, 0.267 * 1304, 0.956 * 734, 0.754 * 1304),
            norm_bottom_y=0.754, norm_center_x=0.6455, norm_w=0.621,
            is_lethal=True, is_jump=False, is_roll=False,
        )
        self.assertEqual(geo.locate_obstacle(f251), (2, (2,)))
        self.assertEqual(geo.locate_obstacle(f263), (2, (2,)))
        # Symmetric left-lane oblique train stays on lane 0 when far divider of lane 1 is clear.
        left_oblique = ObstacleEntity(
            name='boxtrain', cls_id=1, confidence=0.85,
            box=(0.04 * 734, 0.27 * 1304, 0.44 * 734, 0.754 * 1304),
            norm_bottom_y=0.754, norm_center_x=0.240, norm_w=0.400,
            is_lethal=True, is_jump=False, is_roll=False,
        )
        self.assertEqual(geo.locate_obstacle(left_oblique), (0, (0,)))


if __name__ == '__main__':
    unittest.main()
