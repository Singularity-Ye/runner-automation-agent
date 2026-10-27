import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from runner_agent.decision.movement import MovementEstimator
from runner_agent.decision.subway import SubwayDecisionEngine
from runner_agent.perception.schema import ObstacleEntity


def obstacle(name, lane):
    return ObstacleEntity(name,0,.95,(0,0,100,280),.8,(.15,.5,.85)[lane],.1,
                          name=='train',name=='jump-barrier',name=='roll-barrier')


class MovementTests(unittest.TestCase):
    def test_roof_and_normal_jump_do_not_become_high_flight(self):
        movement = MovementEstimator()
        for height in (5.5,25.5,5.5,34.6,54.6,34.6):
            self.assertEqual(movement.observe(height=height).phase,'ground')

    def test_powerup_starts_flight_before_height_threshold(self):
        movement = MovementEstimator()
        self.assertTrue(movement.observe(height=8,powerups={'jetpack':True}).scene_changed)
        self.assertEqual(movement.phase,'flight')
        self.assertEqual(movement.observe(height=100).phase,'flight')
        self.assertEqual(movement.observe(height=70).phase,'descent')
        self.assertEqual(movement.observe(height=15,powerups={'jetpack':False}).phase,'descent')
        self.assertTrue(movement.observe(height=5.5,grounded=True).scene_changed)
        self.assertEqual(movement.phase,'ground')

    def test_landing_discards_air_risk_and_previous_action_lock(self):
        engine = SubwayDecisionEngine()
        engine.evaluate([obstacle('train',0),obstacle('train',2)],now=1,observed_lane=1)
        engine.lane_locked_until=50
        engine.airborne_until=50
        flying = engine.evaluate([obstacle('train',1)],now=2,observed_height=120)
        self.assertEqual(flying.action,'NOOP')
        self.assertEqual(engine.memory.encounters,{})
        self.assertEqual(engine.smooth_threats,[0,0,0])
        engine.evaluate([],now=2.1,observed_height=15)
        landing = engine.evaluate([obstacle('train',1)],now=2.2,
                                   observed_height=5.5,observed_grounded=True,observed_lane=1)
        self.assertEqual(landing.action,'LEFT')
        self.assertEqual(engine.lane_locked_until,0)
        self.assertTrue(engine.motion_stable)

    def test_recorded_descent_is_not_interpreted_as_roof(self):
        case=json.loads((Path(__file__).parent/'fixtures/flight-landing-54268.json').read_text(encoding='utf-8'))
        movement=MovementEstimator();states={}
        for row in case['frames']:
            s=row['status']
            states[row['frame']]=movement.observe(height=s.get('hero_y'),
                grounded=s.get('observed_grounded'),roof=s.get('roof_support'))
        self.assertEqual(states[54243].phase,'descent')
        self.assertEqual(states[54250].phase,'descent')
        self.assertEqual(states[54251].phase,'ground')
        self.assertTrue(states[54251].scene_changed)

    def test_vertical_action_allowed_after_confirmed_arrival_during_lateral_lock(self):
        engine=SubwayDecisionEngine()
        change=engine.evaluate([obstacle('train',1)],now=1,observed_lane=1)
        self.assertEqual(change.action,'LEFT')
        engine.acknowledge(change,True,now=1)
        jump=engine.evaluate([obstacle('jump-barrier',0)],now=1.25,observed_lane=0)
        self.assertEqual(jump.action,'UP')
        self.assertLess(1.25,engine.lane_locked_until)
        engine.acknowledge(jump,True,now=1.25)
        self.assertEqual(engine.evaluate([obstacle('roll-barrier',0)],now=1.26,observed_lane=0).action,'NOOP')

    def test_unknown_lane_and_second_horizontal_action_remain_locked(self):
        engine=SubwayDecisionEngine()
        change=engine.evaluate([obstacle('train',1)],now=1,observed_lane=1)
        engine.acknowledge(change,True,now=1)
        self.assertEqual(engine.evaluate([obstacle('jump-barrier',0)],now=1.1).action,'NOOP')
        self.assertEqual(engine.evaluate([obstacle('train',0)],now=1.25,observed_lane=0).action,'NOOP')

    def test_airborne_hud_does_not_draw_ground_rails_over_the_scene(self):
        import numpy as np
        from runner_agent.ui.hud import RunnerHUD
        from runner_agent.decision.perspective import PerspectiveMapper
        from runner_agent.decision.models import DecisionResult
        image=np.full((360,640,3),80,np.uint8)
        rendered=RunnerHUD().render(image,DecisionResult('NOOP','飞行',1,[0,0,0]),
            mapper=PerspectiveMapper(),runtime={'phase':'running','movement_phase':'flight',
                                              'roof_support':{'boosted':True}})
        self.assertTrue(np.array_equal(rendered[56:416],image))
