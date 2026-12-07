"""Wait for a Doubao image generation and inspect how to fetch the full image."""
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROME = Path("C:/Users/Sonderan/AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe")
PROFILE = Path("F:/dsh-tmp/doubao-profile")
ROOT = Path("F:/dsh-tmp/doubao")
PROBE = ROOT / "probe2.json"


def log(*args):
    print(time.strftime("%H:%M:%S"), *args, flush=True)


prompt = ("画一张日式奇幻RPG风格的角色立绘：一位成年女性角色，全身站姿、正面视角；"
          "金棕色长直发、侧分刘海，细圆框眼镜，白色泡泡袖衬衫，棕色皮革束腰胸衣，深灰色长裙；"
          "日系动漫赛璐璐上色、干净线稿；纯白色背景，画面中只出现这一个人物，全身完整入画。")

with sync_playwright() as p:
    context = p.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE), executable_path=str(CHROME), headless=False,
        viewport={"width": 1320, "height": 950},
        args=["--disable-blink-features=AutomationControlled", "--no-first-run"])
    page = context.pages[0] if context.pages else context.new_page()
    page.goto("https://www.doubao.com/chat/", wait_until="domcontentloaded", timeout=120000)
    time.sleep(5)
    for selector in ['text=新对话']:
        element = page.query_selector(selector)
        if element:
            element.click(); time.sleep(2); break
    editors = page.query_selector_all('[contenteditable="true"]')
    editor = editors[0]
    editor.click(); time.sleep(0.5)
    page.keyboard.insert_text(prompt); time.sleep(0.8)
    page.keyboard.press("Enter")
    log("sent")
    found = []
    for i in range(60):
        time.sleep(3)
        try:
            data = page.evaluate("""() => Array.from(document.querySelectorAll('img')).map(el => ({
                src: el.src, w: el.naturalWidth, h: el.naturalHeight, cls: el.className,
                parent: el.parentElement ? el.parentElement.className : ''}))""")
        except Exception:
            continue
        big = [d for d in data if d["w"] >= 400 and "byteimg" in (d["src"] or "")]
        if big:
            found = big
            log("found", len(big), big[0]["src"][:140])
            page.screenshot(path=str(ROOT / "probe2-page.png"))
            PROBE.write_text(json.dumps(big, ensure_ascii=False, indent=1), encoding="utf-8")
            break
        if i % 5 == 0:
            log("waiting", i, "img count", len(data))
    if not found:
        page.screenshot(path=str(ROOT / "probe2-timeout.png"))
        log("TIMEOUT")
    time.sleep(2)
    context.close()
