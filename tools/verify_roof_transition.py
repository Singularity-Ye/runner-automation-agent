"""Artificial takeoff fixture; not an autonomous survival benchmark.

Place the hero on an existing roof once, then use ordinary UP and unmodified
physics to check a transition. Never disables collision or changes the track.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from runner_agent.capture.playwright_browser import PlaywrightBrowserSession
from runner_agent.decision.roof import RoofPlanner


def main():
    session = PlaywrightBrowserSession()
    output = Path('artifacts/roof-probe') / time.strftime('transition-%Y%m%d-%H%M%S')
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    try:
        session.start()
        session.trigger_game_start()
        session.page.wait_for_timeout(200)
        fixture = session.game_frame.evaluate("""() => {
            const g=window.game, h=g.hero, b=h.body;
            const roofs=g.physics.entities.filter(e=>e!==h && e._worldActive &&
                e.body && !e.body.ghost && !e.body.trigger && !e.body.deco &&
                Math.abs(e.body.top-29)<.1 && e.body.back-e.body.front>40);
            let pair;
            for(const a of roofs) for(const n of roofs) {
                if(Math.abs(a.body.x-n.body.x)>1) continue;
                const gap=a.body.front-n.body.back;
                const intermediate=roofs.some(m=>m!==a && m!==n &&
                    Math.abs(m.body.x-a.body.x)<1 &&
                    m.body.front<a.body.front && m.body.back>n.body.back);
                if(!intermediate && gap>35 && gap<65 && a.body.front < -250 &&
                    (!pair || a.body.front>pair[0].body.front)) pair=[a,n];
            }
            if(!pair) throw new Error('No existing same-lane roof gap fixture');
            const [a,n]=pair;
            b.x=a.body.x; b.y=34.61; b.z=a.body.front+40;
            b.matchPosition(b.box); b.velocity.y=0; b.ground=29;
            return {artificial_setup:true,current:String(a.UID),next:String(n.UID),
                edge:a.body.front,next_front:n.body.front,next_back:n.body.back,
                hero_z:b.z,hero_y:b.y};
        }""")
        planner = RoofPlanner()
        started = time.monotonic()
        saw_jump = False
        landed = False
        landing_id = None
        while time.monotonic()-started < 4:
            capture_at = time.monotonic()
            frame = session.grab()
            status = session.last_game_status or {}
            q = status.get('roof_support')
            decision = planner.assess(q, frame_age=time.monotonic()-capture_at)
            sent = session.send_action(decision.action) if decision else False
            planner.acknowledge(decision, sent)
            saw_jump |= sent
            if sent:
                landing_id = decision.landing_id
            if q and saw_jump and q['jumping'] is False and abs(q['foot_y']-29.1) < .6:
                landed = any(str(b['id']) == landing_id and b['front'] < q['z'] < b['back']
                             for b in q['solids'])
            rows.append({'elapsed':time.monotonic()-started,'status':status,
                         'decision':vars(decision) if decision else None,'sent':sent})
            if sent or landed:
                import cv2
                if frame is not None:
                    cv2.imwrite(str(output / ('landed.jpg' if landed else 'takeoff.jpg')), frame)
            if landed or status.get('phase') != 'running':
                break
            session.page.wait_for_timeout(15)
        report = {'fixture':fixture,'sent_jump':saw_jump,'landing_id':landing_id,
                  'landed_next_roof':landed,'frames':rows}
        (output/'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({k:v for k,v in report.items() if k!='frames'}), flush=True)
        if not landed:
            raise RuntimeError('Roof transition not verified; see report.json')
    except Exception as exc:
        (output/'failure.json').write_text(json.dumps({'verified':False,'error':str(exc)},
                                                     ensure_ascii=False,indent=2),encoding='utf-8')
        raise
    finally:
        session.close()


if __name__ == '__main__':
    main()
