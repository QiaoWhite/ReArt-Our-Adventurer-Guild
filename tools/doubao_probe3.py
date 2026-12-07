"""Quick Doubao health probe: send one generation request, screenshot at intervals."""
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

CHROME = Path("C:/Users/Sonderan/AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe")
PROFILE = Path("F:/dsh-tmp/doubao-profile")
ROOT = Path("F:/dsh-tmp/doubao")
REF = Path("F:/dsh-tmp/guildwork/assets/characters/Fiola/sprites/Fiola_Worried01.png")

def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)

with sync_playwright() as p:
    context = p.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE), executable_path=str(CHROME), headless=False,
        viewport={"width": 1320, "height": 950},
        args=["--disable-blink-features=AutomationControlled", "--no-first-run"])
    page = context.pages[0] if context.pages else context.new_page()
    page.goto("https://www.doubao.com/chat/", wait_until="domcontentloaded", timeout=120000)
    time.sleep(5)
    page.screenshot(path=str(ROOT / "probe3-initial.png"))
    log("initial screenshotted", page.url)
    element = page.query_selector('text=新对话')
    if element:
        element.click(); time.sleep(2)
    inputs = page.query_selector_all('input[type=file]')
    log("file inputs", len(inputs))
    if inputs:
        inputs[0].set_input_files(str(REF)); time.sleep(3)
    editor = page.query_selector_all('[contenteditable="true"]')
    log("editors", len(editor))
    editor[0].click(); time.sleep(0.5)
    page.keyboard.insert_text("以附件角色为参考，画一张日系动漫立绘，纯品红色背景，全身，图片尺寸 1024x3072。")
    time.sleep(0.8)
    page.keyboard.press("Enter")
    for i in range(12):
        time.sleep(8)
        page.screenshot(path=str(ROOT / ("probe3-%02d.png" % i)))
        log("shot", i)
        data = page.evaluate("() => Array.from(document.querySelectorAll('img')).map(el => ({src: el.src, w: el.naturalWidth}))")
        gen = [d for d in data if d['w'] >= 400 and 'rc_gen_image' in (d['src'] or '')]
        if gen:
            log("GOT IMAGE", gen[0]['w']); break
    context.close()
log("probe done")
