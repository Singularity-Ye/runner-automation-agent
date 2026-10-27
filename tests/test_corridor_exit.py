import json
import unittest
from collections import deque
from pathlib import Path
from unittest.mock import patch

from test_action_timing import replay
from runner_agent.decision.subway import SubwayDecisionEngine
from runner_agent.decision.tracking import Approach
from runner_agent.decision.perspective import PerspectiveMapper
from runner_agent.perception.schema import ObstacleEntity


def train(lane, track=1):
    return ObstacleEntity('train', 0, .9, (500, 100, 640, 360), 1,
                          (.1, .5, .9)[lane], .2, True, False, False, track)


class CorridorExitTests(unittest.TestCase):
    def test_recorded_exit_releases_right_before_collision(self):
        case = json.loads((Path(__file__).parent/'fixtures/corridor-exit-7645.json').read_text(encoding='utf-8'))
        with patch.object(Approach, 'clears_lane_change', return_value=False):
            self.assertEqual(replay(case, SubwayDecisionEngine()), [])
        actions = replay(case, SubwayDecisionEngine())
        self.assertEqual([(a[0],a[1]) for a in actions], [(7640, 'RIGHT')])
        self.assertGreater(case['frames'][-1]['elapsed']-actions[0][3], .18)

    def test_remembered_train_cannot_refresh_its_own_deadline(self):
        engine = SubwayDecisionEngine()
        engine.evaluate([train(2)], now=1.02, captured_at=1)
        self.assertAlmostEqual(engine.risk.lethal_until[2], 1.3)
        engine.evaluate([], now=1.2)
        self.assertAlmostEqual(engine.risk.lethal_until[2], 1.3)
        engine.evaluate([], now=1.4)
        self.assertLess(engine.risk.lethal_until[2], 1.4)

    def encounter(self):
        obs = train(2)
        return Approach(1, 1, 1.1, observation=obs, lane=2,
                        edges=deque([(1.,.68,1.),(1.05,.72,1.),(1.1,.76,1.)],maxlen=6))

    def test_one_missing_frame_and_stationary_track_do_not_release_lane(self):
        encounter = self.encounter()
        mapper = PerspectiveMapper()
        self.assertFalse(encounter.clears_lane_change(1.15, mapper, 1, .3))
        self.assertTrue(encounter.clears_lane_change(1.21, mapper, 1, .3))
        encounter.edges = deque([(1.,.76,1.),(1.05,.76,1.),(1.1,.76,1.)],maxlen=6)
        self.assertFalse(encounter.clears_lane_change(1.21, mapper, 1, .3))

    def test_forward_train_cannot_be_removed_by_side_transition_test(self):
        encounter = self.encounter()
        self.assertFalse(encounter.clears_lane_change(1.21, PerspectiveMapper(), 2, .3))

    def test_fresh_replacement_train_keeps_destination_blocked(self):
        engine = SubwayDecisionEngine()
        # An old exit hint may not clear a new visible train in that lane.
        by_lane = {0:[],1:[],2:[train(2,2)]}
        risk = engine.risk.assess(by_lane, by_lane, {}, {2}, now=1,
                                  geometry_ready=True, eta_for=lambda *args:None,
                                  safe_window=1)
        self.assertFalse(risk.safe[2])
        self.assertEqual(risk.threats[2], 1)

    def test_new_far_train_cannot_extend_the_old_near_train_deadline(self):
        engine = SubwayDecisionEngine()
        old, far = train(2,1), train(2,2)
        by_lane = {0:[],1:[],2:[old,far]}
        encounters = {('track',1):Approach(1,1,1,observation=old),
                      ('track',2):Approach(2,1,1.2,observation=far)}
        engine.risk.assess(by_lane, by_lane, encounters, set(), now=1.2,
                           geometry_ready=True,
                           eta_for=lambda lane,o:None if o.track_id==1 else 5,
                           safe_window=1)
        self.assertAlmostEqual(engine.risk.lethal_until[2], 1.3)
        self.assertAlmostEqual(engine.risk.primary_lethal_until[2], 1.3)
