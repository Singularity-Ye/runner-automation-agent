import sys,time,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from runner_agent.capture.browser_worker import BrowserSessionWorker
from runner_agent.ui.window_layout import desktop_work_area,split_work_area

def fresh(browser,seconds=20):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        frame=browser.grab()
        if frame is not None:return frame
        time.sleep(.02)
    raise RuntimeError(browser.last_capture_error)

if __name__=='__main__':
    area,scale=desktop_work_area()
    browser=BrowserSessionWorker(headless=False,window_width=920,window_height=860,
                                 initial_window_bounds=split_work_area(area)[1].browser_bounds(scale))
    report={}
    try:
        browser.start()
        time.sleep(.5)
        initial=browser._call('capture_diagnostics')
        for _ in range(24):fresh(browser)
        after=browser._call('capture_diagnostics')
        assert not after['events'],after
        report['before']=initial;report['after_composites']=after
        report['binding_before_refresh']=browser.binding_generation
        print(json.dumps(report),flush=True)
        browser._call('reload_page',timeout=50)
        fresh(browser)
        report['binding_after_refresh']=browser.binding_generation
        report['phase_after_refresh']=browser.last_game_status['phase']
        assert report['binding_after_refresh']>report['binding_before_refresh']
        assert browser.last_game_status['tutorial_completed'] is True
        for _ in range(10):fresh(browser)
        report['final']=browser._call('capture_diagnostics')
        print(json.dumps(report),flush=True)
    finally:
        out=Path('artifacts/performance/browser-refresh-verification.json')
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(report,indent=2),encoding='utf-8')
        browser.close()
