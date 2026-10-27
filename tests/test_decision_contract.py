"""Behavioral fingerprints recorded from pre-refactor revision 719cbed.

Compare complete outputs and post-dispatch state across deterministic sequences,
including rejected inputs, missed detections, stale frames and session resets.
"""
import hashlib
import json
import random
import sys
import unittest
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from runner_agent.decision.subway import SubwayDecisionEngine
from runner_agent.decision.models import DecisionConfig
from runner_agent.perception.schema import ObstacleEntity


def fingerprint(engine_type, acceptance, frame_latency=.03):
    rng = random.Random(719)
    engine = engine_type()
    records = []
    for index in range(1200):
        if index % 80 == 0:
            engine.reset(index // 80 % 3)
        now = index * .06
        entities = []
        for lane in range(3):
            if rng.random() < .25:
                continue
            name = rng.choice(('train', 'jump-barrier', 'roll-barrier', 'coin'))
            y = rng.uniform(.3, 1)
            x = (.15, .5, .85)[lane]
            entities.append(ObstacleEntity(
                name, 0, rng.uniform(.3, .99), (0, 0, 10, 10), y, x, .1,
                name == 'train', name == 'jump-barrier', name == 'roll-barrier',
                lane if index % 3 else None))
        decision = engine.evaluate(
            entities, now=now, captured_at=now - (.4 if index % 29 == 0 else frame_latency),
            observed_lane=index % 3 if index % 5 == 0 else None,
            observed_grounded=True, observed_height=5.5, observed_jumping=False)
        sent = acceptance == 'all' or acceptance == 'mixed' and index % 3 != 0
        acknowledged = engine.acknowledge(decision, sent, now=now)
        records.append((asdict(decision), acknowledged, engine.current_lane,
                        engine.airborne_until, engine.lane_locked_until))
    return hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()


class DecisionContractTests(unittest.TestCase):
    def test_unaffected_refactor_contract_is_preserved(self):
        golden = json.loads((Path(__file__).parent / 'fixtures/decision-contract.json').read_text())
        for acceptance, expected in golden['non_memory_no_lateral_lock_fingerprints'].items():
            with self.subTest(acceptance=acceptance):
                # Compare unaffected paths to the original implementation without
                # memory/lateral locks. Their changed semantics have dedicated
                # corridor and movement tests. Keep all old hashes as evidence.
                historical = lambda: SubwayDecisionEngine(config=DecisionConfig(
                    single_lane_lethal_confirmation_seconds=.15,
                    obstacle_memory_seconds=0, lane_change_seconds=0))
                self.assertEqual(fingerprint(historical, acceptance, frame_latency=0), expected)

    def test_reset_discards_memory_and_risk_for_new_run(self):
        engine = SubwayDecisionEngine()
        memory, risk = engine.memory, engine.risk
        engine.evaluate([ObstacleEntity('train', 0, .99, (0, 0, 10, 10),
                                        .8, .5, .1, True, False, False)], now=1)
        self.assertTrue(memory.encounters)
        engine.reset(2)
        self.assertIsNot(engine.memory, memory)
        self.assertIsNot(engine.risk, risk)
        self.assertEqual(engine.memory.encounters, {})
        self.assertEqual(engine.smooth_threats, [0., 0., 0.])
        self.assertEqual(engine.current_lane, 2)


if __name__ == '__main__':
    unittest.main()
