"""
Subway Surfers Manual Play Launcher
===================================
Opens the sandboxed browser window directly on your desktop,
preserves all progress in browser_user_data,
and gives YOU 100% full keyboard and mouse control!
"""

import time
from pathlib import Path
from playwright.sync_api import sync_playwright

USER_DATA_DIR = Path(__file__).resolve().parent / "browser_user_data"

def main():
    print("=" * 65)
    print(" [*] 正在为您唤出《地铁跑酷》专属沙盒浏览器窗口...")
    print("=" * 65)
    print("[*] 正在加载用户存档目录:", USER_DATA_DIR)
    print("[*] AI 自动驾驶已全面休眠，完全由仙尊亲手操控！")
    print("[*] 控制方式：键盘方向键 / W A S D，空格起跑/滑板")
    print("[*] 提示：当您玩完后，直接关闭浏览器窗口即可。\n")

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(USER_DATA_DIR),
            headless=False,
            args=[
                "--window-size=1080,880",
                "--disable-blink-features=AutomationControlled",
                "--no-default-browser-check"
            ],
            viewport={"width": 1040, "height": 820}
        )

        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://poki.com/en/g/subway-surfers", wait_until="domcontentloaded")
        page.bring_to_front()

        # Wait for canvas to load and click it to focus
        print("[*] 正在载入游戏画布并获取输入焦点...")
        canvas = None
        for _ in range(30):
            time.sleep(1.0)
            for f in page.frames:
                try:
                    if f.locator("canvas").count() > 0:
                        canvas = f.locator("canvas").first
                        canvas.click(timeout=3000)
                        print("[+] 焦点已就绪！仙尊请大显身手！")
                        break
                except Exception:
                    pass
            if canvas:
                break

        # Keep script running while browser window is open
        try:
            while len(context.pages) > 0:
                time.sleep(1.0)
        except Exception:
            pass

        print("\n[+] 浏览器窗口已关闭，存档已自动保存。")

if __name__ == "__main__":
    main()
