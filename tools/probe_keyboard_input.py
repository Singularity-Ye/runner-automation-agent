import sys,time,json
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/'src'))
from runner_agent.capture.playwright_browser import PlaywrightBrowserSession
out=Path('artifacts/input-probe');out.mkdir(parents=True,exist_ok=True)
s=PlaywrightBrowserSession(headless=False)
rows=[]
try:
 s.start();s.trigger_game_start()
 for action in ['UP','DOWN','RIGHT','LEFT']:
  before=s.read_game_status()
  if before['phase']!='running':break
  s.canvas.press({'UP':'ArrowUp','DOWN':'ArrowDown','LEFT':'ArrowLeft','RIGHT':'ArrowRight'}[action]);sent=True
  samples=[]
  for _ in range(6):
   s.page.wait_for_timeout(50);samples.append(s.read_game_status())
  rows.append(dict(action=action,sent=sent,before=before,samples=samples))
 print(json.dumps(rows,ensure_ascii=False))
finally:
 (out/'keyboard.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
 s.close()
