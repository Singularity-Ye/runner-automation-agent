import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from runner_agent.decision.roof import RoofPlanner
from runner_agent.decision.subway import SubwayDecisionEngine
from runner_agent.perception.schema import ObstacleEntity


def solid(ident, front, back, top=29, bottom=0):
    return dict(id=ident, front=front, back=back, top=top, bottom=bottom,
                left=11, right=29, velocity_z=0)


def observation(t, z, **overrides):
    return dict(source='browser-physics-v1', sample_ms=t*1000, x=20, z=z,
                foot_y=29.1, half_depth=2, half_width=2, height=11, jumping=False,
                rolling=False, can_jump=True,
                boosted=False, jump_height=20,
                solids=[solid('current', 0, 80), solid('next', -120, -50)], **overrides)


class RoofTests(unittest.TestCase):
    def ready(self, second=None):
        planner = RoofPlanner()
        planner.assess(observation(1, 28))
        return planner, planner.assess(second or observation(1.1, 18))

    def test_jump_only_with_supported_takeoff_and_safe_landing(self):
        _, decision = self.ready()
        self.assertEqual(decision.action, 'UP')
        self.assertAlmostEqual(decision.edge_seconds, .16)
        self.assertEqual(decision.gap, 50)
        self.assertEqual(decision.landing_id, 'next')

    def test_wait_when_far_from_edge(self):
        planner = RoofPlanner()
        planner.assess(observation(1, 60))
        self.assertEqual(planner.assess(observation(1.1, 50)).action, 'NOOP')

    def test_missing_or_unreachable_landing_never_jumps(self):
        for landing in ([], [solid('next', -220, -150)]):
            q = observation(1.1, 18)
            q['solids'] = [q['solids'][0]]+landing
            _, decision = self.ready(q)
            self.assertEqual(decision.action, 'NOOP')

    def test_overhead_obstacle_blocks_arc(self):
        q = observation(1.1, 18)
        q['solids'].append(solid('ceiling', -80, -20, top=70, bottom=42))
        _, decision = self.ready(q)
        self.assertEqual(decision.action, 'NOOP')
        self.assertIn('轨迹被实体阻挡', decision.reason)

    def test_tiny_seams_extend_runway_instead_of_triggering_jump(self):
        q = observation(1.1, 18)
        q['solids'][1] = solid('adjoining', -60, -2)
        _, decision = self.ready(q)
        self.assertEqual(decision.action, 'NOOP')
        self.assertGreater(decision.edge_seconds, .7)

    def test_failed_dispatch_can_retry_but_success_is_deduplicated(self):
        planner, decision = self.ready()
        planner.acknowledge(decision, False)
        q = observation(1.12, 16)
        self.assertEqual(planner.assess(q).action, 'UP')
        planner.acknowledge(decision, True)
        self.assertEqual(planner.assess(observation(1.14, 14)).action, 'NOOP')

    def test_airborne_or_falling_does_not_authorize_extra_jump(self):
        for update in ({'jumping':True}, {'can_jump':False}, {'foot_y':26}):
            q = observation(1.1, 18)
            q.update(update)
            _, decision = self.ready(q)
            self.assertEqual(decision.action, 'NOOP')

    def test_invalid_source_or_numeric_data_cannot_authorize_jump(self):
        for update in ({'source':'yolo-box'}, {'z':float('nan')}):
            q = observation(1.1, 18)
            q.update(update)
            self.assertIsNone(RoofPlanner().assess(q))

    def test_stale_or_lateral_samples_cannot_authorize_jump(self):
        for t, z, x in ((1.5, 18, 20), (1.1, 18, 18)):
            q = observation(t, z)
            q['x'] = x
            _, decision = self.ready(q)
            self.assertEqual(decision.action, 'NOOP')

    def test_powerups_do_not_use_the_normal_jump_landing_model(self):
        for change in ({'boosted':True}, {'jump_height':40}):
            q = observation(1.1, 18)
            q.update(change)
            _, decision = self.ready(q)
            self.assertEqual(decision.action, 'NOOP')

    def test_native_support_can_override_ground_train_box_but_height_cannot(self):
        train = ObstacleEntity('train', 0, .99, (0, 0, 10, 10),
                               .8, .85, .1, True, False, False)
        engine = SubwayDecisionEngine(initial_lane=2)
        for t, z in ((1, 28), (1.1, 18)):
            decision = engine.evaluate([train], now=t, observed_lane=2,
                                       observed_height=34.6, observed_jumping=False,
                                       roof_observation=observation(t, z))
        self.assertEqual(decision.action, 'UP')
        self.assertTrue(engine.acknowledge(decision, True, now=1.1))
        self.assertEqual(engine.roof.handled_support, 'current')
        engine.reset(2)
        self.assertIsNone(engine.roof.handled_support)
        decision = engine.evaluate([train], now=2, observed_lane=2,
                                   observed_height=34.6, observed_jumping=False)
        self.assertNotEqual(decision.action, 'UP')


if __name__ == '__main__':
    unittest.main()
