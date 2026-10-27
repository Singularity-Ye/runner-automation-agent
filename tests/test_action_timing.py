import json,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from runner_agent.decision.subway import SubwayDecisionEngine,_Approach
from runner_agent.perception.schema import ObstacleEntity

LETHAL={'train','boxtrain','wall'}
JUMP={'jump-barrier','jump-electric','jump-hedge','jump-trash'}
ROLL={'roll-barrier','jump-roll-barrier','undercover-barrier'}

def entity(q):
    x1,y1,x2,y2=q['box'];name=q['name']
    return ObstacleEntity(name,0,q['confidence'],tuple(q['box']),y2/360,
        (x1+x2)/1280,(x2-x1)/640,name in LETHAL,name in JUMP,name in ROLL,q.get('track_id'))

def replay(case,engine):
    actions=[]
    for row in case['frames']:
        status=row['status']
        if status['phase']!='running':continue
        sample=row['elapsed'];now=sample+row['latency_ms']/1000
        d=engine.evaluate([entity(q) for q in row['targets']],captured_at=sample,now=now,
            observed_lane=status['observed_lane'],observed_grounded=status['observed_grounded'],
            observed_height=status['hero_y'],observed_jumping=status['jumping'],road_projection=row['projection'])
        if d.action!='NOOP':
            track=next((a.observation.track_id for a in engine._approaches.values() if a.ident==d.obstacle_id),None)
            actions.append((row['frame'],d.action,track,now))
            engine.acknowledge(d,True,now=now)
    return actions

class ActionTimingTests(unittest.TestCase):
    def case(self):
        return json.loads((Path(__file__).parent/'fixtures/early-roll-awning-sequence.json').read_text(encoding='utf-8'))

    def test_recorded_awning_no_longer_consumes_roll_before_real_barrier(self):
        case=self.case()
        before=SubwayDecisionEngine(initial_lane=2)
        before._off_road_near_box=lambda obs:False
        old=replay(case,before)
        self.assertIn(8942,[a[0] for a in old])
        self.assertIn(8957,[a[0] for a in old])
        engine=SubwayDecisionEngine(initial_lane=2)
        actions=replay(case,engine)
        self.assertEqual([(a[1],a[2]) for a in actions],[('DOWN',221)])
        self.assertGreater(actions[0][0],8957)
        collision=case['frames'][-1]['elapsed']
        self.assertGreaterEqual(actions[0][3]+engine.config.roll_seconds,collision)

    def test_large_prediction_cannot_trigger_a_far_jump(self):
        engine=SubwayDecisionEngine()
        q=entity({'name':'jump-barrier','confidence':.9,'box':[300,100,340,144]})
        with patch.object(_Approach,'projected_y',return_value=1.2):
            self.assertEqual(engine.evaluate([q],now=1).action,'NOOP')

    def test_bounded_prediction_still_handles_an_approaching_jump(self):
        engine=SubwayDecisionEngine()
        q=entity({'name':'jump-barrier','confidence':.9,'box':[300,100,340,216]})
        with patch.object(_Approach,'projected_y',return_value=1.2):
            self.assertEqual(engine.evaluate([q],now=1).action,'UP')

    def test_on_road_and_distant_trains_are_never_removed_by_near_scenery_rule(self):
        case=self.case();engine=SubwayDecisionEngine()
        engine.mapper.apply_projection(case['frames'][0]['projection'],now=1)
        for box in ([0,100,260,360],[250,100,420,240]):
            q=entity({'name':'train','confidence':.9,'box':box})
            self.assertFalse(engine._off_road_near_box(q))

    def test_static_geometry_does_not_authorize_scenery_filter(self):
        q=entity({'name':'roll-barrier','confidence':.9,'box':[449,158,633,359]})
        engine=SubwayDecisionEngine(initial_lane=2)
        self.assertEqual(engine.evaluate([q],observed_lane=2,now=1).action,'DOWN')
