import time
import base64
from pathlib import Path
from typing import Optional, Tuple
import cv2
import numpy as np
from playwright.sync_api import sync_playwright, BrowserContext, Page, Frame, Locator

DEFAULT_USER_DATA_DIR = Path(__file__).resolve().parent.parent.parent.parent / "browser_user_data"

class PlaywrightBrowserSession:
    """
    Dedicated sandboxed browser environment using Playwright with persistent context.
    - Saves game data, progress, and completed tutorial status to browser_user_data.
    - Eliminates tutorial prompts and giant white arrows forever.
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
        user_data_dir: Optional[Path | str] = None
    ):
        self.url = url
        self.headless = headless
        self.window_width = window_width
        self.window_height = window_height
        self.cooldown_seconds = cooldown_seconds
        self.user_data_dir = Path(user_data_dir) if user_data_dir else DEFAULT_USER_DATA_DIR
        self.user_data_dir.mkdir(exist_ok=True)
        self.last_action_time = float('-inf')
        self.last_action_error = None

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
            const origGetContext = HTMLCanvasElement.prototype.getContext;
            HTMLCanvasElement.prototype.getContext = function(type, attributes) {
                if (type === 'webgl' || type === 'webgl2' || type === 'experimental-webgl') {
                    attributes = Object.assign({}, attributes, { preserveDrawingBuffer: true });
                }
                return origGetContext.call(this, type, attributes);
            };
        """)

        self.page = self.context.pages[0] if self.context.pages else self.context.new_page()
        print(f"[*] 正在载入游戏页面: {self.url} ...")
        self.page.goto(self.url, wait_until="domcontentloaded", timeout=45000)

        print("[*] 正在全域检索游戏专用画布与 DOM 节点...")
        for second in range(30):
            time.sleep(1.0)
            for f in self.page.frames:
                try:
                    if f.locator("canvas").count() > 0:
                        self.game_frame = f
                        self.canvas = f.locator("canvas").first
                        break
                except Exception:
                    pass
            if self.canvas:
                break

        if not self.canvas:
            raise RuntimeError("未能定位到 Subway Surfers 游戏 Canvas 画布，请检查网络或页面加载状态。")

        print("[+] 独立游戏画布锁定成功！正在聚焦游戏...")
        try:
            self.canvas.click(timeout=4000)
        except Exception:
            pass

        # Give 2.5 seconds for WebGL shaders to warm up
        time.sleep(2.5)
        print("[+] 专属沙盒运行就绪，物理鼠标键盘已完全解脱！\n")

    def grab(self) -> np.ndarray:
        """
        Extracts raw rendered game buffer directly from canvas.
        1. Fast path: WebGL toDataURL with preserveDrawingBuffer (~6.9ms).
        2. Fallback: High-speed JPEG screenshot (~50ms) if buffer is blank.
        """
        if self.game_frame:
            try:
                data_url = self.game_frame.evaluate("""() => {
                    const c = document.querySelector('canvas');
                    return c ? c.toDataURL('image/jpeg', 0.72) : null;
                }""")
                if data_url and "," in data_url:
                    header, encoded = data_url.split(",", 1)
                    raw = base64.b64decode(encoded)
                    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                    if img is not None and img.mean() > 5.0:
                        return img
            except Exception:
                pass

        # Fallback path: JPEG screenshot
        if self.canvas:
            try:
                jpg_bytes = self.canvas.screenshot(type="jpeg", quality=65)
                return cv2.imdecode(np.frombuffer(jpg_bytes, np.uint8), cv2.IMREAD_COLOR)
            except Exception:
                pass

        return None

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
                sent = self.game_frame.evaluate("""action => {
                    const controller = window.game && window.game.controller;
                    const method = {UP:'pressUp', DOWN:'pressDown', LEFT:'pressLeft', RIGHT:'pressRight'}[action];
                    if (!controller || typeof controller[method] !== 'function') return false;
                    controller[method]({preventDefault() {}, stopPropagation() {}});
                    return true;
                }""", action)
                if sent is True:
                    self.last_action_time = now
                    return True
                self.last_action_error = "Game controller is unavailable"
            except Exception as exc:
                self.last_action_error = str(exc)
        else:
            self.last_action_error = "Game frame is unavailable"

        return False

    def trigger_game_start(self):
        """
        Kills tutorial from game engine level and activates run immediately via controller.
        """
        try:
            if self.game_frame:
                self.game_frame.evaluate("""() => {
                    if (window.game && window.game.tutorial) {
                        window.game.tutorial.enabled = false;
                        try { window.game.tutorial.hide(); } catch(e) {}
                    }
                    if (window.game && window.game.controller) {
                        window.game.controller.pressAction({ preventDefault: () => {} });
                    }
                }""")
            elif self.canvas:
                self.canvas.click(timeout=2000)
                self.canvas.press("Space", timeout=1000)
        except Exception:
            pass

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
