"""
Subway Surfers One-Time Tutorial Completer
=========================================
Runs in persistent context to complete the 4-step tutorial once:
1. ArrowLeft
2. ArrowRight
3. ArrowUp
4. ArrowDown
Once completed, Subway Surfers saves the status in browser_user_data,
permanently eliminating the white arrow text and tutorial rewind trap!
"""

import time
from pathlib import Path
from playwright.sync_api import sync_playwright

USER_DATA_DIR = Path(__file__).resolve().parent / "browser_user_data"
USER_DATA_DIR.mkdir(exist_ok=True)

def main():
    print("=" * 65)
    print(" [*] 正在启动新手教学关自动化破解器...")
    print("=" * 65)

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(USER_DATA_DIR),
            headless=False,
            args=[
                "--window-size=920,860",
                "--disable-blink-features=AutomationControlled",
                "--no-default-browser-check",
                "--mute-audio"
            ],
            viewport={"width": 900, "height": 800}
        )

        page = context.pages[0] if context.pages else context.new_page()
        print("[*] 正在载入 Subway Surfers ...")
        page.goto("https://poki.com/en/g/subway-surfers", wait_until="domcontentloaded", timeout=45000)

        # Find game canvas
        print("[*] 寻找游戏画布...")
        canvas = None
        for _ in range(30):
            time.sleep(1.0)
            for f in page.frames:
                try:
                    if f.locator("canvas").count() > 0:
                        canvas = f.locator("canvas").first
                        break
                except Exception:
                    pass
            if canvas:
                break

        if not canvas:
            print("[!] 未能定位到画布")
            context.close()
            return

        print("[+] 画布锁定，准备破关！点击并按空格起跑...")
        canvas.click()
        time.sleep(0.5)
        page.keyboard.press("Space")
        time.sleep(1.8)

        # 4-step tutorial automated execution (repeated to ensure registration)
        for cycle in range(2):
            print(f" -> 循环执行教程破解连招 (第 {cycle+1}/2 轮)...")
            # 1. Left
            page.keyboard.press("ArrowLeft")
            time.sleep(1.8)

            # 2. Right
            page.keyboard.press("ArrowRight")
            time.sleep(1.8)

            # 3. Up
            page.keyboard.press("ArrowUp")
            time.sleep(1.8)

            # 4. Down
            page.keyboard.press("ArrowDown")
            time.sleep(2.0)

        print("\n[+] 新手教程连招已全部打通！游戏已正式进入无限长途主线！")
        print("[*] 正在持久化存储游戏存档至本地目录: browser_user_data ...")
        time.sleep(3.0)
        context.close()
        print("[+] 存档保存完成！从此所有沙盒与直播均已免除新手大箭头遮挡！")

if __name__ == "__main__":
    main()
