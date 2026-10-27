"""Regression for a real late escape, not a claim of counterfactual survival."""
import json
import unittest
from pathlib import Path

from test_action_timing import replay
from runner_agent.decision.models import DecisionConfig
from runner_agent.decision.subway import SubwayDecisionEngine
from runner_agent.perception.schema import ObstacleEntity


class TrainConfirmationTests(unittest.TestCase):
    def test_recorded_narrow_train_can_trigger_two_frames_earlier(self):
        case = json.loads((Path(__file__).parent / 'fixtures/late-train-confirmation.json').read_text(encoding='utf-8'))
        old = replay(case, SubwayDecisionEngine(config=DecisionConfig(
            single_lane_lethal_confirmation_seconds=.15)))
        new = replay(case, SubwayDecisionEngine())
        self.assertEqual((old[0][0], old[0][1]), (53, 'RIGHT'))
        self.assertEqual((new[0][0], new[0][1]), (51, 'RIGHT'))
        self.assertGreater(old[0][3]-new[0][3], .08)

    def test_wide_merged_box_keeps_long_confirmation(self):
        for width, early in ((.1, True), (.8, False)):
            engine = SubwayDecisionEngine()
            obs = ObstacleEntity('train', 0, .5, (0, 0, 640, 270), .75, .5,
                                 width, True, False, False, track_id=1)
            decisions = [engine.evaluate([obs], now=t) for t in (1, 1.035, 1.07)]
            self.assertEqual(decisions[0].action, 'NOOP')
            self.assertEqual(decisions[-1].action != 'NOOP', early)
