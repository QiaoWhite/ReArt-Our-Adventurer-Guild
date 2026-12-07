"""Probe the Doubao conversation DOM after an image generation request."""
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROME = Path("C:/Users/Sonderan/AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe")
PROFILE = Path("F:/dsh-tmp/doubao-profile")
ROOT = Path("F:/dsh-tmp/doubao")
PROBE = ROOT / "probe.json"


def log(*args):
    print(time.strftime("%H:%M:%S"), *args, flush=True)


prompt = ("画一张日式奇幻RPG风格的角色立绘：一位成年女性角色，全身站姿、正面视角；"
          "金棕色长直发、侧分刘海，细圆框眼镜，白色泡泡袖衬衫，棕色皮革束腰胸衣，深灰色长裙，双手自然交叠身前；"
          "日系动漫赛璐璐上色、干净线稿、五官精致、表情温和；纯白色背景，画面中只出现这一个人物，全身完整入画。")

with sync_playwright() as p:
    context = p.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE), executable_path=str(CHROME), headless=False,
        viewport={"width": 1320, "height": 950},
        args=["--disable-blink-features=AutomationControlled", "--no-first-run"])
    page = context.pages[0] if context.pages else context.new_page()
    page.goto("https://www.doubao.com/chat/", wait_until="domcontentloaded", timeout=120000)
    time.sleep(5)
    log("logged in:", page.query_selector('[data-testid="to_login_button"]') is None)
    editors = page.query_selector_all('[contenteditable="true"]')
    log("editors", len(editors))
    editor = editors[0]
    editor.click(); time.sleep(0.5)
    page.keyboard.insert_text(prompt); time.sleep(0.8)
    page.keyboard.press("Enter")
    log("sent")
    for i in range(20):
        time.sleep(5)
        imgs = page.query_selector_all("img")
        big = []
        for img in imgs:
            info = page.evaluate("""(el) => ({src: el.src, w: el.naturalWidth, h: el.naturalHeight, cls: el.className,
                alt: el.alt, parent: (el.parentElement ? el.parentElement.outerHTML.slice(0, 300) : '')})""", img)
            if info["w"] >= 200:
                big.append(info)
        log("round", i, "big imgs", len(big))
        if big:
            page.screenshot(path=str(ROOT / "probe-page.png"))
            PROBE.write_text(json.dumps(big, ensure_ascii=False, indent=1), encoding="utf-8")
            log("probe saved")
            break
    page.screenshot(path=str(ROOT / "probe-final.png"))
    time.sleep(3)
    context.close()
