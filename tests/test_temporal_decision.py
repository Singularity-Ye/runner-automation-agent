import json
import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from runner_agent.decision.subway import SubwayDecisionEngine
from runner_agent.decision.perspective import PerspectiveMapper
from runner_agent.perception.schema import ObstacleEntity


def barrier(y, name='roll-barrier', x=.5):
    return ObstacleEntity(name, 0, .8, (300, 120, 340, 160), y, x, .06,
                          False, name == 'jump-barrier', name != 'jump-barrier')


class TemporalDecisionTests(unittest.TestCase):
    def test_dual_barrier_never_rolls_even_with_legacy_schema_flags(self):
        engine = SubwayDecisionEngine()
        decision = engine.evaluate([barrier(.7, name='jump-roll-barrier')],
                                   observed_lane=1, now=1)
        self.assertEqual(decision.action, 'UP')

    def test_regular_overhead_barrier_still_rolls(self):
        engine = SubwayDecisionEngine()
        decision = engine.evaluate([barrier(.7)], observed_lane=1, now=1)
        self.assertEqual(decision.action, 'DOWN')

    def test_dual_barrier_acts_before_the_observed_collision_gap(self):
        engine=SubwayDecisionEngine()
        first=barrier(185/360,name='jump-roll-barrier')
        second=barrier(203/360,name='jump-roll-barrier')
        a=engine.evaluate([first],observed_lane=1,now=1,captured_at=1)
        self.assertEqual(a.action,'NOOP')
        b=engine.evaluate([second],observed_lane=1,now=1.266,captured_at=1.149)
        self.assertEqual(b.action,'UP')

    def ttc_scene(self,rate,include_missing=False):
        engine=SubwayDecisionEngine()
        for now in (1,1.1,1.2):
            current=ObstacleEntity('train',0,.99,(280,100,350,280),.75,.5,.1,
                                   True,False,False,track_id=10)
            right=replace(current,norm_center_x=.9,track_id=30)
            far=replace(current,norm_center_x=.1,
                         norm_bottom_y=.22+1/(7.7-rate*(now-1)),track_id=20)
            items=[current,right,far]
            if include_missing and now==1:
                items.append(replace(current,norm_center_x=.1,track_id=40))
            decision=engine.evaluate(items,observed_lane=1,observed_grounded=True,now=now)
        return decision

    def test_distant_train_with_known_long_ttc_can_be_used_for_escape(self):
        d=self.ttc_scene(1)
        self.assertEqual((d.action,d.target_lane),('LEFT',0))
        self.assertGreater(d.lane_ttc[0],1)
        self.assertLess(d.lane_threats[0],.4)

    def test_fast_approaching_train_inside_escape_window_is_blocked(self):
        d=self.ttc_scene(10)
        self.assertEqual(d.action,'NOOP')
        self.assertLess(d.lane_ttc[0],.95)

    def test_missing_near_track_is_not_erased_by_visible_far_track(self):
        d=self.ttc_scene(1,include_missing=True)
        self.assertEqual(d.action,'NOOP')
        self.assertEqual(d.lane_ttc[0],0)

    def test_distinct_track_ids_keep_near_and_far_obstacles_in_same_lane(self):
        engine=SubwayDecisionEngine()
        engine.evaluate([replace(barrier(.7),track_id=10),replace(barrier(.4),track_id=20)],now=1)
        self.assertIn(('track',10),engine._approaches)
        self.assertIn(('track',20),engine._approaches)
        self.assertNotEqual(engine._approaches[('track',10)].ident,
                            engine._approaches[('track',20)].ident)

    def test_far_same_class_track_does_not_cancel_occluded_near_track(self):
        engine=SubwayDecisionEngine()
        for t in (1,1.1,1.2):
            near=replace(barrier(.22+1/(4.5-3*(t-1))),track_id=10)
            far=replace(barrier(.32),track_id=20)
            engine.evaluate([near,far],now=t)
        d=engine.evaluate([far],now=1.67)
        self.assertEqual(d.action,'DOWN')

    def approaching(self, engine):
        for t in (1, 1.1, 1.2):
            y = .22 + 1 / (4.5 - 3 * (t-1))
            self.assertEqual(engine.evaluate([barrier(y)], now=t).action, 'NOOP')

    def test_confirmed_barrier_survives_short_occlusion(self):
        engine = SubwayDecisionEngine()
        self.approaching(engine)
        d = engine.evaluate([], now=1.67)
        self.assertEqual(d.action, 'DOWN')
        self.assertIn('漏检预测', d.reason)
        engine.acknowledge(d, True, now=1.67)
        self.assertEqual(engine.evaluate([], now=1.8).action, 'NOOP')

    def test_single_false_positive_cannot_create_predicted_action(self):
        engine = SubwayDecisionEngine()
        engine.evaluate([barrier(.45)], now=1)
        self.assertEqual(engine.evaluate([], now=1.5).action, 'NOOP')

    def test_memory_expires_instead_of_inventing_obstacles(self):
        engine = SubwayDecisionEngine()
        self.approaching(engine)
        self.assertEqual(engine.evaluate([], now=1.86).action, 'NOOP')

    def test_remembered_barrier_cannot_override_a_visible_train(self):
        engine = SubwayDecisionEngine()
        self.approaching(engine)
        trains = [ObstacleEntity('train', 0, .9, (0, 0, 10, 10), .8, x,
                                 .05, True, False, False) for x in (.1, .5, .9)]
        self.assertEqual(engine.evaluate(trains, now=1.67).action, 'NOOP')

    def test_loss_of_rails_does_not_cancel_known_in_lane_roll(self):
        engine = SubwayDecisionEngine()
        self.approaching(engine)
        engine.mapper._visual_mode = True
        engine.mapper._last_good_at = 1.2
        self.assertFalse(engine.mapper.is_ready(1.67))
        self.assertEqual(engine.evaluate([], now=1.67).action, 'DOWN')

    def test_other_lane_prediction_does_not_change_player_lane(self):
        engine = SubwayDecisionEngine(initial_lane=0)
        self.approaching(engine)
        d = engine.evaluate([], now=1.67)
        self.assertEqual(d.action, 'NOOP')
        self.assertEqual(engine.current_lane, 0)

    def test_recorded_barrier_gap_produces_jump_before_interruption(self):
        case = json.loads((Path(__file__).parent / 'fixtures' /
                           'missed-barrier-sequence.json').read_text(encoding='utf-8'))
        # Isolate timing from lane fitting using the measured center-track geometry.
        mapper = PerspectiveMapper(far_left=.474, far_right=.474,
                                   near_left=.3675, near_right=.6125)
        engine = SubwayDecisionEngine(mapper=mapper)
        actions = []
        for frame in case['frames']:
            observations = [barrier(d['y'], 'jump-roll-barrier', d['x'])
                            for d in frame['detections']]
            sample = frame['elapsed']
            now = sample + frame['frame_age_ms'] / 1000
            d = engine.evaluate(observations, captured_at=sample, now=now)
            if d.action != 'NOOP':
                actions.append((now, d.action))
                engine.acknowledge(d, True, now=now)
        self.assertEqual([a for _, a in actions], ['UP'])
        self.assertLess(actions[0][0], case['interruption_seconds'])

    def test_recorded_side_train_exit_opens_real_escape_in_time(self):
        case = json.loads((Path(__file__).parent / 'fixtures' /
                           'side-train-exit-sequence.json').read_text(encoding='utf-8'))
        engine = SubwayDecisionEngine()
        changes = []
        for frame in case['frames']:
            for key in ('horizon_y', 'far_left', 'far_right', 'near_left', 'near_right'):
                setattr(engine.mapper, key, frame['geometry'][key])
            observations = [ObstacleEntity(d['name'], 0, d['confidence'], tuple(d['box']),
                d['y'], d['x'], (d['box'][2]-d['box'][0])/640,
                d['name'] in {'train', 'boxtrain', 'wall'}, False, False)
                for d in frame['detections']]
            sample = frame['elapsed']
            now = sample + frame['frame_age_ms']/1000
            d = engine.evaluate(observations, observed_lane=1, captured_at=sample, now=now)
            if d.action in ('LEFT', 'RIGHT'):
                changes.append((now, d.action, d.lane_threats[d.target_lane]))
        self.assertTrue(changes)
        self.assertEqual(changes[0][1], 'RIGHT')
        self.assertLess(changes[0][2], .40)
        self.assertLess(changes[0][0], case['interruption_seconds'])

    def test_single_missing_train_does_not_confirm_departure(self):
        engine = SubwayDecisionEngine()
        train = ObstacleEntity('train', 0, .8, (500, 200, 640, 360), 1, .89, .22,
                               True, False, False)
        engine.evaluate([train], now=1)
        encounter = engine._approaches[(2, 'train')]
        self.assertFalse(encounter.has_exited_side(1.15))

    def test_lane_change_discards_screen_motion_history(self):
        engine = SubwayDecisionEngine()
        self.approaching(engine)
        train = ObstacleEntity('train', 0, .9, (300, 100, 340, 240), .75, .5, .06,
                               True, False, False)
        d = engine.evaluate([train], now=1.3)
        self.assertEqual(d.action, 'LEFT')
        engine.acknowledge(d, True, now=1.3)
        self.assertTrue(all(not t.samples and not t.edges for t in engine._approaches.values()))

    def test_recorded_ramp_and_boxtrain_duplicate_does_not_cause_evasion(self):
        # 20261026-225142 frame 21: a false LEFT interrupted the ramp climb.
        ramp = ObstacleEntity('ramp', 0, .305, (236,111,394,359), 1, .493, .247,
                              False, False, False)
        duplicate = ObstacleEntity('boxtrain', 0, .262, (235,110,395,360), 1, .493, .25,
                                   True, False, False)
        d = SubwayDecisionEngine().evaluate([ramp, duplicate], observed_lane=1, now=1)
        self.assertEqual(d.action, 'NOOP')
        self.assertIn('斜坡', d.reason)

    def test_ramp_inside_a_larger_real_train_cannot_erase_the_train(self):
        ramp = ObstacleEntity('ramp', 0, .8, (300,180,340,260), .72, .5, .06,
                              False, False, False)
        train = ObstacleEntity('boxtrain', 0, .6, (250,80,390,280), .78, .5, .22,
                               True, False, False)
        engine = SubwayDecisionEngine()
        for now in (1, 1.1, 1.2):
            d = engine.evaluate([ramp, train], observed_lane=1, now=now)
        self.assertIn(d.action, ('LEFT', 'RIGHT'))

    def test_uncertain_train_needs_temporal_confirmation_for_evasion(self):
        engine = SubwayDecisionEngine()
        train = ObstacleEntity('train', 0, .5, (300,100,340,260), .75, .5, .06,
                               True, False, False)
        self.assertEqual(engine.evaluate([train], now=1).action, 'NOOP')
        self.assertEqual(engine.evaluate([train], now=1.1).action, 'NOOP')
        self.assertIn(engine.evaluate([train], now=1.2).action, ('LEFT','RIGHT'))

    def test_recorded_merged_side_train_boxes_do_not_force_suicidal_turn(self):
        case = json.loads((Path(__file__).parent / 'fixtures' /
                           'false-center-train-sequence.json').read_text(encoding='utf-8'))
        engine = SubwayDecisionEngine()
        actions = []
        for frame in case['frames']:
            for key in ('horizon_y','far_left','far_right','near_left','near_right'):
                setattr(engine.mapper, key, frame['geometry'][key])
            observations = [ObstacleEntity(d['name'], 0, d['confidence'], tuple(d['box']),
                d['y'], d['x'], (d['box'][2]-d['box'][0])/640,
                d['name'] in {'train','boxtrain','wall'}, d['name']=='jump-trash',
                d['name'] in {'jump-roll-barrier','roll-barrier'}) for d in frame['detections']]
            now = frame['elapsed']+frame['frame_age_ms']/1000
            d = engine.evaluate(observations, observed_lane=1, captured_at=frame['elapsed'], now=now)
            if d.action != 'NOOP':
                actions.append(d.action)
                engine.acknowledge(d, True, now=now)
        self.assertNotIn('LEFT', actions)
        self.assertNotIn('RIGHT', actions)
        self.assertIn('UP', actions)

    def test_full_height_tunnel_side_wall_does_not_close_escape_track(self):
        wall = ObstacleEntity('wall', 0, .58, (0,0,294,360), 1, .23, 294/640,
                              True, False, False)
        train = ObstacleEntity('train', 0, .9, (280,100,340,220), .61, .49, .09,
                               True, False, False)
        d = SubwayDecisionEngine().evaluate([wall,train], now=1)
        self.assertEqual((d.action,d.target_lane), ('LEFT',0))

    def test_frontal_wall_remains_a_lethal_destination(self):
        wall = ObstacleEntity('wall', 0, .9, (0,30,294,350), 350/360, .23, 294/640,
                              True, False, False)
        train = ObstacleEntity('train', 0, .9, (280,100,340,220), .61, .49, .09,
                               True, False, False)
        d = SubwayDecisionEngine().evaluate([wall,train], now=1)
        self.assertEqual((d.action,d.target_lane), ('RIGHT',2))

    def test_calibrated_ground_plane_can_release_visible_but_passed_side_train(self):
        case = json.loads((Path(__file__).parent/'fixtures'/'camera-ground-projection.json').read_text())
        front = ObstacleEntity('train', 0, .9, (290,100,350,250), .7,.5,.1,True,False,False)
        left = ObstacleEntity('train', 0, .9, (0,50,200,350), .98,.15,.3,True,False,False)
        passed = ObstacleEntity('train', 0, .9, (500,240,640,360), 1,.89,.22,True,False,False)
        projection = {'boundaries':case['boundaries'],'clearance_y':.5}
        d = SubwayDecisionEngine().evaluate([front,left,passed], observed_lane=1,
                observed_grounded=True, road_projection=projection, now=1)
        self.assertEqual((d.action,d.target_lane), ('RIGHT',2))
        d = SubwayDecisionEngine().evaluate([front,left,passed], observed_lane=1,
                observed_grounded=False, road_projection=projection, now=1)
        self.assertEqual(d.action,'NOOP')

    def test_clipped_left_train_cannot_become_phantom_center_train_after_camera_shift(self):
        mapper = PerspectiveMapper(far_left=.475,far_right=.475,
                                   near_left=.194,near_right=.439)
        left = ObstacleEntity('boxtrain',0,.9,(0,100,290,360),1,.227,.453,
                              True,False,False)
        front = ObstacleEntity('train',0,.9,(290,100,350,200),.55,.5,.09,
                               True,False,False)
        engine = SubwayDecisionEngine(mapper=mapper,initial_lane=2)
        d = engine.evaluate([left,front], observed_lane=2, now=1)
        self.assertEqual((d.action,d.target_lane),('LEFT',1))

    def test_recorded_camera_shift_cannot_start_roll_before_its_useful_window(self):
        case = json.loads((Path(__file__).parent/'fixtures'/'camera-shift-early-roll.json').read_text())
        engine = SubwayDecisionEngine(initial_lane=2)
        actions, unstable = [], []
        for frame in case['frames']:
            observations = [barrier(d['y'], 'roll-barrier', d['x']) for d in frame['detections']]
            now = frame['elapsed']+frame['frame_age_ms']/1000
            d = engine.evaluate(observations, observed_lane=2,
                road_projection=frame['road_projection'], captured_at=frame['elapsed'], now=now)
            if not engine.motion_stable:
                unstable.append(frame['elapsed'])
            if d.action != 'NOOP':
                actions.append((now,d.action))
                engine.acknowledge(d,True,now=now)
        self.assertIn(4.34, unstable)
        self.assertEqual([action for _,action in actions], ['DOWN'])
        self.assertGreater(actions[0][0], 4.65)
        self.assertLess(actions[0][0], case['interruption_seconds'])
        self.assertGreater(actions[0][0]+engine.config.roll_seconds, case['interruption_seconds'])

    def test_close_visible_barrier_still_rolls_while_camera_is_moving(self):
        case = json.loads((Path(__file__).parent/'fixtures'/'camera-ground-projection.json').read_text())
        engine = SubwayDecisionEngine()
        engine.evaluate([], road_projection=case['boundaries'], now=1)
        for line in case['boundaries']:
            for point in line:
                point['x'] += .03
        d = engine.evaluate([barrier(.8)],road_projection=case['boundaries'],now=1.1)
        self.assertFalse(engine.motion_stable)
        self.assertEqual(d.action,'DOWN')

    def test_ground_and_roof_barriers_have_different_posture_actions(self):
        obs = barrier(.8)
        ground = SubwayDecisionEngine().evaluate([obs], now=1,
            observed_height=5.5, observed_jumping=False)
        roof = SubwayDecisionEngine().evaluate([obs], now=1,
            observed_height=34.61, observed_jumping=False)
        self.assertEqual(ground.action,'DOWN')
        self.assertEqual(roof.action,'UP')

    def test_height_does_not_authorize_jumping_a_train(self):
        trains = [ObstacleEntity('train',0,.99,(0,0,10,10),.8,x,.05,True,False,False)
                  for x in (.1,.5,.9)]
        d = SubwayDecisionEngine().evaluate(trains,now=1,observed_height=34.61,
                                            observed_jumping=False)
        self.assertEqual(d.action,'NOOP')

    def test_recorded_roof_transition_proposes_jump_instead_of_falling_roll(self):
        case = json.loads((Path(__file__).parent/'fixtures'/'roof-roll-transition.json').read_text())
        engine = SubwayDecisionEngine(initial_lane=2)
        actions=[]
        for frame in case['frames']:
            observations = [ObstacleEntity(d['name'],0,d['confidence'],tuple(d['box']),
                d['y'],d['x'],(d['box'][2]-d['box'][0])/640,
                d['name'] in {'train','boxtrain','wall'},d['name']=='jump-trash',
                d['name']=='roll-barrier') for d in frame['detections']]
            now=frame['elapsed']+frame['frame_age_ms']/1000
            runtime=frame['runtime']
            engine.mapper._vanishing=(frame['geometry']['far_left'],
                                      frame['geometry']['horizon_y'],frame['elapsed'])
            d=engine.evaluate(observations,now=now,captured_at=frame['elapsed'],
                observed_lane=2,observed_height=runtime['hero_y'],
                observed_jumping=runtime['jumping'],observed_grounded=runtime['observed_grounded'],
                road_projection=frame['road_projection'])
            if d.action!='NOOP':
                actions.append(d.action)
                engine.acknowledge(d,True,now=now)
        self.assertIn('UP',actions)
        self.assertNotIn('DOWN',actions)


if __name__ == '__main__':
    unittest.main()
