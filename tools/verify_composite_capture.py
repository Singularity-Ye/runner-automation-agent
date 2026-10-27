from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from playwright.sync_api import sync_playwright
from runner_agent.capture.playwright_browser import PlaywrightBrowserSession

with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={'width':640,'height':360},device_scale_factor=1)
    page.set_content("""<style>body{margin:0}canvas{display:block}#overlay{position:fixed;left:40px;top:40px;width:80px;height:80px;background:rgb(0,255,0)}</style>
    <canvas width=1000 height=500></canvas><div id=overlay>MENU</div>
    <script>window.sizes=[];onresize=()=>sizes.push([innerWidth,innerHeight]);</script>""")
    canvas=page.locator('canvas')
    canvas.screenshot(type='jpeg')
    page.wait_for_timeout(100)
    old=page.evaluate('sizes')
    page.evaluate('sizes=[]')
    session=object.__new__(PlaywrightBrowserSession)
    session.page,session.canvas=page,canvas
    frames=[session._composite_capture() for _ in range(5)]
    page.wait_for_timeout(100)
    new=page.evaluate('sizes')
    assert not new, new
    assert all(frame.shape[:2]==(360,640) for frame in frames)
    pixel=frames[-1][80,80].tolist()
    assert pixel[1]>200 and pixel[0]<50 and pixel[2]<50,pixel
    result={'element_screenshot_resize_events':old,'fixed_viewport_resize_events':new,
            'shape':list(frames[-1].shape),'overlay_green_pixel_bgr':pixel}
    output=Path('artifacts/performance/composite-capture-verification.json')
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))
    browser.close()
