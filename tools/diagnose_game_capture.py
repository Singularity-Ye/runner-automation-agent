import sys,time,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from runner_agent.capture.playwright_browser import PlaywrightBrowserSession
from runner_agent.ui.window_layout import desktop_work_area,split_work_area

s=PlaywrightBrowserSession(headless=False)
result=[]
probe="""() => {
 const c=document.querySelector('canvas'),r=c.getBoundingClientRect();
 return {inner:[innerWidth,innerHeight],dpr:devicePixelRatio,canvas:[c.width,c.height],rect:[r.x,r.y,r.width,r.height],events:window.__captureProbe.events};
}"""
try:
 s.start()
 s.page.evaluate("""() => {window.__outerProbe=[];addEventListener('resize',()=>__outerProbe.push({w:innerWidth,h:innerHeight,dpr:devicePixelRatio,at:performance.now()}));}""")
 s.game_frame.evaluate("""() => {
   window.__captureProbe={events:[]};
   const save=kind=>window.__captureProbe.events.push({kind,w:innerWidth,h:innerHeight,dpr:devicePixelRatio,at:performance.now()});
   addEventListener('resize',()=>save('resize'));
   new ResizeObserver(()=>save('canvas')).observe(document.querySelector('canvas'));
 }""")
 for mode in ['idle','bitmap','composite','placed_composite','collision_idle','collision_composite']:
  if mode=='collision_idle':
   s.trigger_game_start();s.page.wait_for_timeout(4000)
  if mode=='placed_composite':
   area,scale=desktop_work_area();s.place_window(split_work_area(area)[1].browser_bounds(scale))
   s.page.wait_for_timeout(500)
  s.game_frame.evaluate('() => window.__captureProbe.events=[]')
  s.page.evaluate('() => window.__outerProbe=[]')
  before=s.game_frame.evaluate(probe)
  for _ in range(24):
   if mode in ['idle','collision_idle']:s.page.wait_for_timeout(70)
   elif mode=='bitmap':s.game_frame.evaluate("() => document.querySelector('canvas').toDataURL('image/jpeg',.72)")
   else:s._composite_capture()
  s.page.wait_for_timeout(150)
  after=s.game_frame.evaluate(probe)
  entry={'mode':mode,'before':before,'after':after,'outer':s.page.evaluate('() => ({events:__outerProbe,viewport:[innerWidth,innerHeight],dpr:devicePixelRatio})')}
  result.append(entry)
  print(json.dumps(entry),flush=True)
finally:
 out=Path('artifacts/performance/game-capture-layout-probe.json');out.parent.mkdir(parents=True,exist_ok=True)
 out.write_text(json.dumps(result,indent=2),encoding='utf-8')
 s.close()
