import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from runner_agent.decision.models import DecisionConfig
from runner_agent.decision.subway import SubwayDecisionEngine
from runner_agent.perception.detector import RunnerDetector
from runner_agent.perception.schema import ObstacleEntity


def coin(lane: int, y: float = 0.65, conf: float = 0.70) -> ObstacleEntity:
    x = (0.18, 0.50, 0.82)[lane]
    return ObstacleEntity(
        "coin", 1, conf, (0, 0, 20, 20), y, x, 0.04,
        False, False, False, is_coin=True
    )


def train(lane: int, y: float = 0.55, conf: float = 0.85) -> ObstacleEntity:
    x = (0.18, 0.50, 0.82)[lane]
    return ObstacleEntity(
        "train", 0, conf, (0, 0, 80, 120), y, x, 0.14,
        True, False, False
    )


class CoinChaseTests(unittest.TestCase):
    def setUp(self):
        self.engine = SubwayDecisionEngine(
            config=DecisionConfig(coin_chase_enabled=True, coin_cooldown_seconds=0.7)
        )

    def test_chases_adjacent_coin_trail_when_both_lanes_are_clear(self):
        entities = [coin(2, 0.55), coin(2, 0.65)]
        d = self.engine.evaluate(entities, now=1.0, observed_lane=1, observed_grounded=True)
        self.assertEqual(d.action, "RIGHT")
        self.assertEqual(d.target_lane, 2)
        self.assertIn("安全贪金", d.reason)
        self.assertTrue(self.engine.acknowledge(d, True, now=1.0))

        # During coin cooldown, should not immediately ping-pong back to lane 1 for coins
        d2 = self.engine.evaluate([coin(1, 0.55), coin(1, 0.65)], now=1.4, observed_lane=2, observed_grounded=True)
        self.assertEqual(d2.action, "NOOP")

    def test_never_steers_for_coins_into_lane_with_train(self):
        entities = [coin(2, 0.55), coin(2, 0.65), coin(2, 0.75), train(2, 0.40)]
        d = self.engine.evaluate(entities, now=1.0, observed_lane=1, observed_grounded=True)
        self.assertEqual(d.action, "NOOP")
        self.assertEqual(d.target_lane, 1)

    def test_ignores_top_hud_coin_icon(self):
        entities = [coin(2, 0.16), coin(2, 0.18)]
        d = self.engine.evaluate(entities, now=1.0, observed_lane=1, observed_grounded=True)
        self.assertEqual(d.action, "NOOP")

    def test_safety_evasion_always_overrides_coins(self):
        # Train in current center lane (1), coins in lane 0, clean escape lane 2
        entities = [train(1, 0.55), train(0, 0.48), coin(0, 0.65), coin(0, 0.72)]
        d = self.engine.evaluate(entities, now=1.0, observed_lane=1, observed_grounded=True)
        self.assertEqual(d.action, "RIGHT")
        self.assertEqual(d.target_lane, 2)

    def test_coin_chase_paused_when_another_lane_has_heavy_train_threat(self):
        cfg = DecisionConfig(coin_chase_enabled=True, coin_max_any_threat=0.35)
        engine = SubwayDecisionEngine(config=cfg, initial_lane=2)
        d = engine.evaluate([train(0, 0.70), coin(1, 0.50), coin(1, 0.60), coin(1, 0.70)], now=1.0)
        self.assertEqual(d.action, "NOOP")


class AuxDetectorTests(unittest.TestCase):
    def test_real_dual_models_detect_coins_and_obstacles_on_poki_frame(self):
        primary = ROOT / "datasets/subway-surfers/runs/gpu-finetune-50e-w0-20261027/weights/best.pt"
        aux = ROOT / "datasets/subway-surfers-coin-hero/runs/coin-hero-45e/weights/best.pt"
        sample = ROOT / "artifacts/self-eval/20261026-214906/self_eval_critical_1.jpg"
        if not (primary.is_file() and aux.is_file() and sample.is_file()):
            self.skipTest("Optional local weights or sample frame missing")
        import cv2
        frame = cv2.imread(str(sample))
        det = RunnerDetector(primary, aux_weights_path=aux, imgsz=640, tracking=False)
        det.warmup()
        entities, _ = det.detect(frame)
        self.assertTrue(any(e.is_lethal for e in entities))
        self.assertTrue(any(e.is_coin for e in entities))


if __name__ == "__main__":
    unittest.main()
