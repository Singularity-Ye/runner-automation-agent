import json
import unittest
from pathlib import Path

from test_action_timing import entity
from runner_agent.decision.subway import SubwayDecisionEngine


class RoadsideCrateTests(unittest.TestCase):
    def test_recorded_small_roadside_crate_does_not_trigger_jump(self):
        row = json.loads((Path(__file__).parent / 'fixtures/roadside-crate-false-jump.json').read_text(encoding='utf-8'))
        engine = SubwayDecisionEngine(initial_lane=2)
        decision = engine.evaluate([entity(q) for q in row['targets']], now=1,
                                   observed_lane=2, observed_grounded=True,
                                   road_projection=row['projection'])
        self.assertEqual(decision.action, 'NOOP')
        self.assertEqual(decision.lane_threats[2], 0)

    def test_small_on_road_barrier_survives_the_same_filter(self):
        row = json.loads((Path(__file__).parent / 'fixtures/roadside-crate-false-jump.json').read_text(encoding='utf-8'))
        engine = SubwayDecisionEngine(initial_lane=2)
        obs = entity({'name':'jump-barrier','confidence':.9,'box':[320,280,370,350]})
        engine.mapper.apply_projection(row['projection'], now=1)
        self.assertFalse(engine._off_road_near_box(obs))
