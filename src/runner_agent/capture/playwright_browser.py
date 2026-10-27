import time
import base64
import json
import math
from pathlib import Path
from typing import Optional, Tuple
import cv2
import numpy as np
from playwright.sync_api import sync_playwright, BrowserContext, Page, Frame, Locator
from .roof_support import ROOF_SUPPORT_JS

DEFAULT_USER_DATA_DIR = Path(__file__).resolve().parent.parent.parent.parent / "browser_user_data"

class PlaywrightBrowserSession:
    """
    Dedicated sandboxed browser environment using Playwright with persistent context.
    - Persists the game's own tutorial-completed setting in browser_user_data.
    - Verifies normal mode after reloading; hiding the overlay is insufficient.
    - Injects WebGL preserveDrawingBuffer hook so toDataURL extracts real game frames.
    - Sends keystrokes directly to the browser DOM via CDP (never hijacks physical keyboard/mouse).
    """
    def __init__(
        self,
        url: str = "https://poki.com/en/g/subway-surfers",
        headless: bool = False,
        window_width: int = 960,
        window_height: int = 860,
        cooldown_seconds: float = 0.20,
        user_data_dir: Optional[Path | str] = None,
        initial_window_bounds: Optional[dict] = None
    ):
        self.url = url
        self.headless = headless
        self.window_width = window_width
        self.window_height = window_height
        self.cooldown_seconds = cooldown_seconds
        self.initial_window_bounds = initial_window_bounds
        self.user_data_dir = Path(user_data_dir) if user_data_dir else DEFAULT_USER_DATA_DIR
        self.user_data_dir.mkdir(exist_ok=True)
        self.last_action_time = float('-inf')
        self.last_action_error = None
        self.last_road_projection = None
        self.last_game_status = None
        self.last_capture_error = None
        self.binding_generation = 0

        self.playwright = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.game_frame: Optional[Frame] = None
        self.canvas: Optional[Locator] = None

    def start(self):
        print(f"[*] 正在启动持久化沙盒 Chromium 浏览器实例 (用户目录: {self.user_data_dir.name})...")
        self.playwright = sync_playwright().start()
        
        self.context = self.playwright.chromium.launch_persistent_context(
            user_data_dir=str(self.user_data_dir),
            headless=self.headless,
            args=[
                f"--window-size={self.window_width},{self.window_height}",
                "--disable-blink-features=AutomationControlled",
                "--no-default-browser-check",
                "--mute-audio"
            ],
            viewport={"width": self.window_width - 20, "height": self.window_height - 60}
        )

        # CRITICAL HOOK: Enable preserveDrawingBuffer so WebGL canvas is not wiped to black!
        self.context.add_init_script("""
            window.__runnerViewportEvents = [];
            addEventListener('resize',()=> {
                window.__runnerViewportEvents.push([innerWidth,innerHeight,devicePixelRatio]);
                if (window.__runnerViewportEvents.length>30) window.__runnerViewportEvents.shift();
            });
            const origGetContext = HTMLCanvasElement.prototype.getContext;
            HTMLCanvasElement.prototype.getContext = function(type, attributes) {
                if (type === 'webgl' || type === 'webgl2' || type === 'experimental-webgl') {
                    attributes = Object.assign({}, attributes, { preserveDrawingBuffer: true });
                }
                return origGetContext.call(this, type, attributes);
            };
        """)

        self.page = self.context.pages[0] if self.context.pages else self.context.new_page()
        if self.initial_window_bounds is not None:
            self.place_window(self.initial_window_bounds)
        print(f"[*] 正在载入游戏页面: {self.url} ...")
        self.page.goto(self.url, wait_until="domcontentloaded", timeout=45000)

        self._locate_game_canvas()
        self._prepare_normal_mode()
        self._bind_runtime()
        print("[+] 独立游戏画布锁定成功；等待明确开跑，不点击提前启动。")
        self.canvas.focus(timeout=4000)

        # Give 2.5 seconds for WebGL shaders to warm up
        time.sleep(2.5)
        print("[+] 专属沙盒运行就绪，物理鼠标键盘已完全解脱！\n")

    READY_JS = "() => Boolean(window.game && window.game.controller && window.game.onGameover && window.game.tutorial && document.querySelector('canvas'))"

    def _select_game_frame(self):
        if self.page.is_closed():
            pages = [p for p in self.context.pages if not p.is_closed()
                     and p.url.split('?')[0].rstrip('/') == self.url.split('?')[0].rstrip('/')]
            if not pages:
                self.game_frame = self.canvas = None
                return False
            self.page = pages[0]
        for frame in self.page.frames:
            try:
                if not frame.is_detached() and frame.evaluate(self.READY_JS):
                    self.game_frame = frame
                    self.canvas = frame.locator('canvas').first
                    return True
            except Exception:
                continue
        self.game_frame = self.canvas = None
        return False

    def _locate_game_canvas(self):
        self.game_frame = self.canvas = None
        print("[*] 正在检索包含游戏引擎的画布...")
        for _ in range(30):
            if self._select_game_frame():
                return
            time.sleep(1)
        raise RuntimeError('未能定位可用游戏引擎和Canvas')

    def _bind_runtime(self):
        changed = self.game_frame.evaluate("""() => {
            const g = window.game;
            if (window.__runnerBoundGame === g) return false;
            window.__runnerBoundGame = g;
            const observation = {deaths: 0, gameOver: false};
            window.__runnerObservation = observation;
            g.onGameover.add(() => { observation.deaths++; observation.gameOver = true; });
            g.onRun.add(() => { observation.gameOver = false; });
            window.__runnerRoadProjection = () => {
                const camera = g.camera.mainCamera.threeCamera, h = g.hero.position;
                if (!camera || !camera.isCamera) throw new Error('Game camera is unavailable');
                const project = (x, distance, height=0) => {
                    const v = h.clone().set(x, height, h.z-distance).project(camera);
                    return {x:(v.x+1)/2, y:(1-v.y)/2};
                };
                return {boundaries:[-10,10].map(x => [project(x,40), project(x,200)]),
                        clearance_y:project(0,-8,20).y};
            };
            return true;
        }""")
        if changed:
            self.binding_generation += 1
        return changed

    def _ensure_binding(self):
        detached = (self.game_frame is None or
                    getattr(self.game_frame,'is_detached',lambda:False)() is True)
        if detached:
            if not self._select_game_frame():
                raise RuntimeError('页面正在刷新，等待新的游戏iframe')
            self._bind_runtime()

    def _prepare_normal_mode(self):
        """Use the verified game setting, then reload the engine that consumes it."""
        raw = self.game_frame.evaluate("() => localStorage.getItem('GameSettings')")
        settings = json.loads(raw) if raw else {}
        if type(settings.get("tutorial")) is not bool:
            raise RuntimeError("Unknown GameSettings tutorial schema; refusing an unverified run")
        if not settings["tutorial"]:
            if self.game_frame.evaluate("() => window.game.state") != 0:
                raise RuntimeError("Tutorial preparation requires the game menu")
            backup = self.user_data_dir / "runner-before-tutorial.json"
            if not backup.exists():
                backup.write_text(raw, encoding="utf-8")
            self.game_frame.evaluate("""() => {
                const settings = JSON.parse(localStorage.getItem('GameSettings'));
                settings.tutorial = true;
                localStorage.setItem('GameSettings', JSON.stringify(settings));
            }""")
            self.page.reload(wait_until="domcontentloaded", timeout=45000)
            self._locate_game_canvas()
        self._require_normal_mode(self.read_game_status())

    @staticmethod
    def _require_normal_mode(status):
        if status.get("tutorial_enabled") is not False or status.get("tutorial_completed") is not True:
            raise RuntimeError("Tutorial is active or unverified; normal-mode evaluation is invalid")

    def grab(self) -> np.ndarray:
        """
        Extracts raw rendered game buffer directly from canvas.
        Always read the bitmap without browser screenshot preparation/restoration.
        DOM menus are deliberately excluded; non-running states are labeled by HUD.
        """
        self.last_road_projection = None
        self.last_game_status = None
        self.last_capture_error = None
        try:
            self._ensure_binding()
        except Exception as exc:
            self.last_capture_error = str(exc)
            return None
        if self.game_frame:
            try:
                capture = self.game_frame.evaluate("""() => {
                    const c = document.querySelector('canvas');
                    if (window.__runnerBoundGame !== window.game) return {rebind:true};
                    return c ? {image:c.toDataURL('image/jpeg', 0.72),
                                road:window.__runnerRoadProjection(),
                                status:(__READ_STATUS__)()} : null;
                }""".replace("__READ_STATUS__",self.STATUS_JS))
                if capture and capture.get('rebind'):
                    self._bind_runtime()
                    self.last_capture_error = '游戏上下文已更新，已重新绑定'
                    return None
                data_url = capture['image'] if capture else None
                if data_url and "," in data_url:
                    header, encoded = data_url.split(",", 1)
                    raw = base64.b64decode(encoded)
                    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                    if img is not None and img.mean() > 5.0:
                        self.last_road_projection = capture['road']
                        self.last_game_status = self._decode_status(capture['status'])
                        return img
            except Exception as exc:
                self.last_capture_error = f'Canvas capture: {exc}'

        if not self.last_capture_error:
            self.last_capture_error = 'Canvas画面为空或尚未就绪；控制暂停'
        return None

    def reload_page(self):
        self.page.reload(wait_until="domcontentloaded",timeout=45000)

    def restart_trial(self):
        """Explicit test command: reload this page, rebind, then start a new run."""
        self.reload_page()
        self._locate_game_canvas()
        self._bind_runtime()
        self._require_normal_mode(self.read_game_status())
        return self.trigger_game_start()

    def capture_diagnostics(self):
        return self.page.evaluate("""() => ({
            viewport:[innerWidth,innerHeight],dpr:devicePixelRatio,
            events:window.__runnerViewportEvents || []
        })""")

    def _composite_capture(self):
        # Never use element.screenshot here: oversized elements can temporarily
        # resize the viewport and trigger responsive layout oscillation.
        bounds = self.canvas.bounding_box(timeout=500)
        data = self.page.screenshot(type='jpeg',quality=65,timeout=750,
                                    full_page=False,scale='css')
        image = cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError('Viewport screenshot decode failed')
        if bounds:
            h,w = image.shape[:2]
            x1,y1 = max(0,int(bounds['x'])),max(0,int(bounds['y']))
            x2 = min(w,int(bounds['x']+bounds['width']))
            y2 = min(h,int(bounds['y']+bounds['height']))
            if x2>x1 and y2>y1:
                return image[y1:y2,x1:x2].copy()
        return image

    def send_action(self, action: str) -> bool:
        """
        Dispatches virtual control events directly to the game engine controller inside iframe.
        Instantaneous response, immune to focus loss or cross-origin barriers.
        """
        self.last_action_error = None
        if action == "NOOP":
            return False
        if action not in {"UP", "DOWN", "LEFT", "RIGHT"}:
            self.last_action_error = f"Unsupported action: {action}"
            return False

        now = time.monotonic()
        if now - self.last_action_time < self.cooldown_seconds:
            self.last_action_error = "Action cooldown"
            return False

        if self.game_frame:
            try:
                sent = self.game_frame.evaluate("""request => {
                    if (Date.now() > request.expires) return false;
                    const action = request.action;
                    if (!window.game || window.game.state !== 1 || window.game.paused) return false;
                    const controller = window.game.controller;
                    const method = {UP:'pressUp', DOWN:'pressDown', LEFT:'pressLeft', RIGHT:'pressRight'}[action];
                    if (!controller || typeof controller[method] !== 'function') return false;
                    controller[method]({preventDefault() {}, stopPropagation() {}});
                    return true;
                }""", {"action":action,"expires":time.time()*1000+250})
                if sent is True:
                    self.last_action_time = now
                    return True
                self.last_action_error = "Game controller is unavailable"
            except Exception as exc:
                self.last_action_error = str(exc)
        else:
            self.last_action_error = "Game frame is unavailable"

        return False

    STATUS_JS = """() => {
            const g = window.game, o = window.__runnerObservation;
            if (!g) return {phase:'loading', game_over:null, death_count:null};
            return {
                phase: o && o.gameOver ? 'game_over' :
                    g.state === 3 ? 'collision' :
                    g.paused ? 'paused' : g.state === 1 ? 'running' : g.state === 0 ? 'menu' : 'unknown',
                raw_state:g.state, game_over:o ? o.gameOver : null,
                death_count:o ? o.deaths : null,
                hero_x:g.hero && g.hero.position ? g.hero.position.x : null,
                hero_y:g.hero && g.hero.position ? g.hero.position.y : null,
                jumping:g.hero && g.hero.jump ? g.hero.jump.isJumping : null,
                rolling:g.hero && g.hero.roll ? g.hero.roll.isRolling : null,
                hero_z:g.hero && g.hero.position ? g.hero.position.z : null,
                tutorial_enabled:g.tutorial ? g.tutorial.enabled : null,
                tutorial_completed:JSON.parse(localStorage.getItem('GameSettings') || '{}').tutorial ?? null,
                raw_lane:g.hero && g.hero.lane ? g.hero.lane.lane : null,
                powerups:{jetpack:g.hero?.jetpack?.isOn?.() ?? null,
                          pogo:g.hero?.pogo?.isOn?.() ?? null},
                roof_support: (__ROOF_SUPPORT__)()
            };
        }""".replace('__ROOF_SUPPORT__', ROOF_SUPPORT_JS)

    def read_game_status(self) -> dict:
        """Read measured engine state; raw lane is diagnostic, not a lane mapping."""
        if not self.game_frame:
            return {"phase": "unknown", "game_over": None, "death_count": None}
        return self._decode_status(self.game_frame.evaluate(self.STATUS_JS))

    def _decode_status(self, status):
        status["observed_lane"] = self.lane_from_position(status.get("hero_x"))
        y = status.get("hero_y")
        status["observed_grounded"] = (isinstance(y, (int, float)) and abs(y-5.5) <= 1.0
                                         and status.get("jumping") is False
                                         and status.get("rolling") is False)
        return status

    @staticmethod
    def lane_from_position(x):
        """This game uses world X=-20/0/20. Mid-transition positions stay unknown."""
        if not isinstance(x, (int, float)) or not math.isfinite(x):
            return None
        index = round(x / 20)
        if index not in (-1, 0, 1) or abs(x - index * 20) > 2:
            return None
        return index + 1

    def trigger_game_start(self) -> bool:
        """Start from the menu and wait for running state. Never purchase a revive."""
        if not self.game_frame or not self.canvas:
            raise RuntimeError("Game canvas is not ready")
        status = self.read_game_status()
        self._require_normal_mode(status)
        if status["phase"] == "running":
            return True
        if status["phase"] != "menu":
            raise RuntimeError(f"Cannot start game from phase: {status['phase']}")
        bounds = self.canvas.bounding_box()
        if not bounds:
            raise RuntimeError("Game canvas is not visible")
        self.canvas.click(position={"x": bounds["width"] * 0.5,
                                    "y": bounds["height"] * 0.65}, timeout=4000)
        self.game_frame.wait_for_function(
            "() => window.game && window.game.state === 1 && !window.game.paused",
            timeout=10000)
        self._require_normal_mode(self.read_game_status())
        return True

    def place_window(self, bounds):
        """Chromium accepts desktop bounds in device-independent pixels."""
        cdp = self.context.new_cdp_session(self.page)
        try:
            window = cdp.send('Browser.getWindowForTarget')
            cdp.send('Browser.setWindowBounds', {'windowId':window['windowId'],
                                               'bounds':{'windowState':'normal'}})
            cdp.send('Browser.setWindowBounds', {'windowId':window['windowId'], 'bounds':bounds})
            self.page.set_viewport_size({'width':max(320,bounds['width']-20),
                                         'height':max(240,bounds['height']-90)})
            measured = cdp.send('Browser.getWindowForTarget')['bounds']
            inner = self.page.evaluate('() => ({width:innerWidth,height:innerHeight})')
            self.page.set_viewport_size({
                'width':max(320,bounds['width']-(measured['width']-inner['width'])),
                'height':max(240,bounds['height']-(measured['height']-inner['height']))})
            cdp.send('Browser.setWindowBounds', {'windowId':window['windowId'], 'bounds':bounds})
            return cdp.send('Browser.getWindowForTarget')['bounds']
        finally:
            cdp.detach()

    def close(self):
        if self.context:
            try:
                self.context.close()
            except Exception:
                pass
        if self.playwright:
            try:
                self.playwright.stop()
            except Exception:
                pass

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
