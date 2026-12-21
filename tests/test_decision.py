import itertools
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from runner_agent.decision.subway import SubwayDecisionEngine
from runner_agent.perception.schema import ObstacleEntity


def entity(name, lane=1, y=0.75):
    return ObstacleEntity(name, 0, 0.99, (0, 0, 10, 10), y,
                          (0.15, 0.5, 0.85)[lane], 0.1,
                          name == "train", name == "jump-barrier", name == "roll-barrier")


class DecisionTests(unittest.TestCase):
    def test_identical_frames_do_not_oscillate(self):
        engine = SubwayDecisionEngine()
        values = [engine.evaluate([entity("train", 0)], now=i / 50).lane_threats[0]
                  for i in range(10)]
        self.assertEqual(len(set(values)), 1)

    def test_obstacle_layout_does_not_teleport_player(self):
        engine = SubwayDecisionEngine()
        d = engine.evaluate([entity("train", 0), entity("train", 1)], now=1)
        self.assertEqual((d.action, d.target_lane, engine.current_lane), ("RIGHT", 2, 1))

    def test_failed_change_does_not_commit_lane_or_lock(self):
        engine = SubwayDecisionEngine()
        d = engine.evaluate([entity("train")], now=1)
        self.assertFalse(engine.acknowledge(d, False, now=1))
        self.assertEqual(engine.current_lane, 1)
        self.assertEqual(engine.lane_locked_until, 0)
        self.assertEqual(engine.evaluate([entity("train")], now=1.02).action, "LEFT")

    def test_confirmed_change_is_locked_and_observation_corrects_blocked_move(self):
        engine = SubwayDecisionEngine()
        d = engine.evaluate([entity("train")], now=1)
        self.assertTrue(engine.acknowledge(d, True, now=1))
        self.assertEqual(engine.current_lane, 0)
        self.assertEqual(engine.evaluate([entity("train", 0)], now=1.1).action, "NOOP")
        engine.evaluate([], observed_lane=1, now=1.4)
        self.assertEqual(engine.current_lane, 1)

    def test_old_decision_cannot_commit(self):
        engine = SubwayDecisionEngine()
        old = engine.evaluate([entity("train")], now=1)
        engine.evaluate([], now=1.1)
        self.assertFalse(engine.acknowledge(old, True, now=1.2))
        self.assertEqual(engine.current_lane, 1)

    def test_player_detection_can_calibrate_lane(self):
        engine = SubwayDecisionEngine(initial_lane=0)
        engine.evaluate([entity("character", 2)], now=1)
        self.assertEqual(engine.current_lane, 2)

    def test_safe_corridor_forbids_horizontal_moves_even_with_drift(self):
        for lane in range(3):
            with self.subTest(lane=lane):
                engine = SubwayDecisionEngine(initial_lane=lane)
                d = engine.evaluate([entity("train", 0), entity("train", 2)], now=1)
                self.assertEqual(d.action, "NOOP")
                self.assertEqual(engine.current_lane, lane)

    def test_trains_are_never_jumped_when_all_lanes_blocked(self):
        for lane in range(3):
            engine = SubwayDecisionEngine(initial_lane=lane)
            d = engine.evaluate([entity("train", i) for i in range(3)], now=1)
            self.assertEqual(d.action, "NOOP")
            self.assertTrue(d.blocked)

    def test_verified_side_lane_can_escape_into_empty_center_corridor(self):
        engine = SubwayDecisionEngine(initial_lane=2)
        d = engine.evaluate([entity('train', 0), entity('train', 2)],
                            observed_lane=2, now=1)
        self.assertEqual((d.action, d.target_lane), ('LEFT', 1))

    def test_all_lane_combinations_obey_destination_invariant(self):
        for initial, layout in itertools.product(range(3), itertools.product(range(3), repeat=3)):
            engine = SubwayDecisionEngine(initial_lane=initial)
            items = [entity("jump-barrier" if kind == 1 else "train", lane)
                     for lane, kind in enumerate(layout) if kind]
            d = engine.evaluate(items, now=1)
            with self.subTest(initial=initial, layout=layout):
                if d.action in ("LEFT", "RIGHT"):
                    self.assertEqual(layout[d.target_lane], 0)
                    self.assertLess(d.lane_threats[d.target_lane], 0.40)
                if layout[initial] == 2:
                    self.assertNotIn(d.action, ("UP", "DOWN"))

    def test_visible_distant_train_also_blocks_destination(self):
        engine = SubwayDecisionEngine()
        d = engine.evaluate([entity("train"), entity("train", 0, 0.2)], now=1)
        self.assertEqual(d.action, "RIGHT")

    def test_side_lane_cannot_change_into_medium_threat(self):
        engine = SubwayDecisionEngine(initial_lane=0)
        d = engine.evaluate([entity("train", 0), entity("roll-barrier", 1, 0.5)], now=1)
        self.assertGreaterEqual(d.lane_threats[1], 0.40)
        self.assertEqual(d.action, "NOOP")

    def test_exact_danger_threshold_is_blocked(self):
        engine = SubwayDecisionEngine()
        d = engine.evaluate([entity("train"), entity("roll-barrier", 0, 0.46),
                             entity("train", 2)], now=1)
        self.assertGreaterEqual(d.lane_threats[0], 0.40)
        self.assertEqual(d.action, "NOOP")

    def test_missed_train_frame_does_not_immediately_open_lane(self):
        engine = SubwayDecisionEngine()
        engine.evaluate([entity("train", 0)], now=1)
        d = engine.evaluate([entity("train")], now=1.1)
        self.assertEqual(d.action, "RIGHT")

    def test_near_obstacle_past_old_upper_limit_is_not_discarded(self):
        d = SubwayDecisionEngine().evaluate([entity("train", 1, 0.95)], now=1)
        self.assertEqual(d.action, "LEFT")

    def test_powerup_cannot_hide_roll_barrier(self):
        d = SubwayDecisionEngine().evaluate(
            [entity("roll-barrier", 1, 0.72), entity("boots-powerup", 1, 0.85)], now=1)
        self.assertEqual(d.action, "DOWN")

    def test_distant_barrier_waits_for_window(self):
        d = SubwayDecisionEngine().evaluate([entity("jump-barrier", 1, 0.381)], now=1)
        self.assertEqual(d.action, "NOOP")

    def test_rejected_jump_does_not_create_phantom_airborne_state(self):
        engine = SubwayDecisionEngine()
        d = engine.evaluate([entity("jump-barrier")], now=1)
        engine.acknowledge(d, False, now=1)
        self.assertEqual(engine.airborne_until, 0)
        self.assertEqual(engine.evaluate([entity("jump-barrier")], now=1.1).action, "UP")

    def test_same_obstacle_is_not_repeated_after_action_lock_expires(self):
        engine = SubwayDecisionEngine()
        items = [entity("train", 0), entity("train", 2), entity("jump-barrier")]
        d = engine.evaluate(items, now=1)
        self.assertEqual(d.action, "UP")
        engine.acknowledge(d, True, now=1)
        for i in range(1, 13):
            self.assertEqual(engine.evaluate(items, now=1 + i / 10).action, "NOOP")

    def test_next_barrier_rearms_after_nearest_obstacle_passes(self):
        engine = SubwayDecisionEngine()
        d = engine.evaluate([entity("jump-barrier", 1, 0.75)], now=1)
        engine.acknowledge(d, True, now=1)
        for i in range(1, 8):
            engine.evaluate([entity("jump-barrier", 1, 0.95)], now=1 + i / 10)
        d = engine.evaluate([entity("jump-barrier", 1, 0.70)], now=1.8)
        self.assertEqual(d.action, "UP")

    def test_motion_prediction_accounts_for_capture_and_inference_age(self):
        engine = SubwayDecisionEngine()
        engine.evaluate([entity("jump-barrier", 1, 0.50)], now=1, captured_at=1)
        d = engine.evaluate([entity("jump-barrier", 1, 0.58)], now=1.2, captured_at=1.1)
        self.assertEqual(d.action, "UP")
        self.assertEqual(SubwayDecisionEngine().evaluate(
            [entity("jump-barrier", 1, 0.58)], now=1.2).action, "NOOP")

    def test_stale_frame_cannot_trigger_action_or_rewrite_player_lane(self):
        engine = SubwayDecisionEngine(initial_lane=2)
        d = engine.evaluate([entity("jump-barrier")], observed_lane=1,
                            captured_at=1, now=1.5)
        self.assertEqual(d.action, "NOOP")
        self.assertEqual(engine.current_lane, 2)
        self.assertEqual(engine.airborne_until, 0)

    def test_portrait_player_detection_calibrates_settled_lane_and_respects_lock(self):
        from runner_agent.decision.perspective import PerspectiveMapper
        mapper = PerspectiveMapper(horizon_y=0.22, near_y=1.0, far_left=0.48,
                                   near_left=0.04, far_right=0.48, near_right=0.90)
        engine = SubwayDecisionEngine(mapper=mapper, initial_lane=0)
        engine.lane_locked_until = 1.5
        engine.evaluate([entity("character", 1, 0.86)], now=1.1)
        self.assertEqual(engine.current_lane, 0)
        # After transition lock expires, centered character detects bounce-back to lane 1.
        engine.evaluate([entity("character", 1, 0.86)], now=1.6)
        self.assertEqual(engine.current_lane, 1)
        # Right-side portrait character (x=0.65) resolves lane 2 without misreading wide bounds.
        c2 = entity("character", 1, 0.86)
        c2 = c2.__class__(c2.name, c2.cls_id, c2.confidence, c2.box, c2.norm_bottom_y,
                          0.65, c2.norm_w, False, False, False)
        engine.evaluate([c2], now=1.7)
        self.assertEqual(engine.current_lane, 2)

    def test_corridor_horizontal_lock_still_allows_foreground_barrier_jump(self):
        from runner_agent.decision.models import DecisionConfig
        engine = SubwayDecisionEngine(
            config=DecisionConfig(allow_corridor_barrier_vertical=True),
            initial_lane=0,
        )
        d = engine.evaluate([
            entity("train", 0, 0.42),
            entity("train", 2, 0.65),
            entity("jump-barrier", 0, 0.75),
        ], now=1)
        self.assertEqual(d.action, "UP")

    def test_clipped_portrait_side_train_does_not_poison_center_lane(self):
        from runner_agent.decision.perspective import PerspectiveMapper
        mapper = PerspectiveMapper(horizon_y=0.22, near_y=1.0, far_left=0.48,
                                   near_left=0.04, far_right=0.48, near_right=0.90)
        engine = SubwayDecisionEngine(mapper=mapper, initial_lane=1)
        # Matches recorded F0106: clipped right train x=(0.72..1.00), bottom=1.00, norm_w=0.28
        right_clipped = entity("train", 2, 1.00)
        right_clipped = right_clipped.__class__(
            "train", 0, 0.73, (528, 443, 734, 1304), 1.00, 0.86, 0.28, True, False, False
        )
        # Matches recorded F0096: clipped right train x=(0.54..1.00), bottom=0.93, norm_w=0.46
        right_tall = right_clipped.__class__(
            "train", 0, 0.90, (396, 339, 734, 1212), 0.93, 0.77, 0.46, True, False, False
        )
        self.assertEqual(engine.locate_obstacle(right_clipped), (2, (2,)))
        self.assertEqual(engine.locate_obstacle(right_tall), (2, (2,)))

    def test_overlapping_roll_barrier_in_side_corridor_still_triggers_down(self):
        from runner_agent.decision.models import DecisionConfig
        from runner_agent.decision.perspective import PerspectiveMapper
        mapper = PerspectiveMapper(horizon_y=0.22, near_y=1.0, far_left=0.42,
                                   near_left=0.24, far_right=0.42, near_right=0.76)
        cfg = DecisionConfig(allow_corridor_barrier_vertical=True, roll_trigger_y=0.58)
        engine = SubwayDecisionEngine(mapper=mapper, config=cfg, initial_lane=0)
        cls = entity("train").__class__
        # Overlapping roll-barrier extending across lane 0/1 boundary (like crash_001 f=0139)
        rb = cls("roll-barrier", 0, 0.98, (10, 350, 500, 965), 0.74, 0.35, 0.67, False, False, True)
        right_train = entity("train", 2, 0.90)
        d = engine.evaluate([rb, right_train], now=1)
        self.assertEqual(d.action, "DOWN")

    def test_double_lane_escape_crosses_mid_lane_to_open_far_lane(self):
        from runner_agent.decision.models import DecisionConfig
        cfg = DecisionConfig(allow_double_lane_escape=True)
        engine = SubwayDecisionEngine(config=cfg, initial_lane=2)
        d = engine.evaluate([
            entity("train", 2, 0.75),
            entity("train", 1, 0.55),
        ], now=1)
        self.assertEqual((d.action, d.target_lane), ("DOUBLE_LEFT", 0))
        self.assertTrue(engine.acknowledge(d, True, now=1))
        self.assertEqual(engine.current_lane, 0)

    def test_vertical_action_fires_during_lateral_transition_when_enabled(self):
        from runner_agent.decision.models import DecisionConfig
        cfg = DecisionConfig(allow_vertical_during_lateral=True, lane_change_seconds=0.22)
        engine = SubwayDecisionEngine(config=cfg, initial_lane=1)
        d1 = engine.evaluate([entity("train", 1, 0.75)], now=1.0)
        self.assertEqual(d1.action, "LEFT")
        engine.acknowledge(d1, True, now=1.0)
        d2 = engine.evaluate([entity("roll-barrier", 0, 0.75)], now=1.08)
        self.assertEqual(d2.action, "DOWN")

    def test_portrait_player_on_left_lane_with_narrow_pitch_never_flips_to_center(self):
        from runner_agent.decision.perspective import PerspectiveMapper
        mapper = PerspectiveMapper(horizon_y=0.22, near_y=1.0, far_left=0.45,
                                   near_left=0.22, far_right=0.45, near_right=0.74)
        mapper.is_portrait = True
        engine = SubwayDecisionEngine(mapper=mapper, initial_lane=0)
        cls = entity("train").__class__
        player = cls("character", 0, 0.68, (180, 830, 300, 1085), 0.83, 0.32, 0.16,
                     False, False, False, is_player=True)
        d = engine.evaluate([player, entity("train", 0, 0.80)], now=1.0)
        self.assertEqual(d.source_lane, 0)
        self.assertNotEqual(d.action, "LEFT")

    def test_player_min_confidence_updates_lane_from_045_portrait_detection(self):
        from runner_agent.decision.models import DecisionConfig
        from runner_agent.decision.perspective import PerspectiveMapper
        mapper = PerspectiveMapper(horizon_y=0.22, near_y=1.0, far_left=0.45,
                                   near_left=0.22, far_right=0.45, near_right=0.74)
        mapper.is_portrait = True
        cfg = DecisionConfig(player_min_confidence=0.44)
        engine = SubwayDecisionEngine(mapper=mapper, config=cfg, initial_lane=1)
        cls = entity("train").__class__
        player = cls("character", 0, 0.46, (395, 820, 560, 1080), 0.83, 0.65, 0.22,
                     False, False, False, is_player=True)
        d = engine.evaluate([player], now=1.0)
        self.assertEqual(d.source_lane, 2)


if __name__ == "__main__":
    unittest.main()
