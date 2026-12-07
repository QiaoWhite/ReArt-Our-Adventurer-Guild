"""Test Doubao image-to-image: upload an original sprite and ask for a redraw."""
import json
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROME = Path("C:/Users/Sonderan/AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe")
PROFILE = Path("F:/dsh-tmp/doubao-profile")
ROOT = Path("F:/dsh-tmp/doubao")
INBOX = ROOT / "inbox"
REF = Path("F:/dsh-tmp/guildwork/assets/characters/Fiola/sprites/Fiola_Normal01.png")


def log(*args):
    print(time.strftime("%H:%M:%S"), *args, flush=True)


prompt = ("参考附件角色图，重绘为高品质日系动漫赛璐璐风格全身立绘。要求：保持人物设定完全一致——长直金棕色头发、"
          "细圆框眼镜、白色泡泡袖衬衫、棕色皮革束腰胸衣、深灰色长裙、双手自然垂放；保持姿势与构图；"
          "提升五官精致度、线稿质量与上色层次，画面干净精致；纯白色背景，只出现这一个人物，全身完整入画。")

with sync_playwright() as p:
    context = p.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE), executable_path=str(CHROME), headless=False,
        viewport={"width": 1320, "height": 950},
        args=["--disable-blink-features=AutomationControlled", "--no-first-run"])
    page = context.pages[0] if context.pages else context.new_page()
    page.goto("https://www.doubao.com/chat/", wait_until="domcontentloaded", timeout=120000)
    time.sleep(5)
    element = page.query_selector('text=新对话')
    if element:
        element.click(); time.sleep(2)
    # upload reference
    inputs = page.query_selector_all('input[type=file]')
    log("file inputs", len(inputs))
    if not inputs:
        page.screenshot(path=str(ROOT / "i2i-noinput.png")); raise SystemExit(1)
    inputs[0].set_input_files(str(REF))
    log("uploaded")
    time.sleep(4)
    page.screenshot(path=str(ROOT / "i2i-uploaded.png"))
    editors = page.query_selector_all('[contenteditable="true"]')
    editor = editors[0]
    editor.click(); time.sleep(0.5)
    page.keyboard.insert_text(prompt); time.sleep(1)
    page.keyboard.press("Enter")
    log("sent")
    found = []
    for i in range(80):
        time.sleep(3)
        try:
            data = page.evaluate("""() => Array.from(document.querySelectorAll('img')).map(el => ({
                src: el.src, w: el.naturalWidth, h: el.naturalHeight, cls: el.className}))""")
        except Exception:
            continue
        big = [d for d in data if d["w"] >= 400 and "byteimg" in (d["src"] or "") and "rc_gen_image" in (d["src"] or "")]
        if big:
            found = big
            log("found", len(big), big[0]["w"], big[0]["h"])
            break
        if i % 6 == 0:
            log("waiting", i)
    if found:
        url = found[0]["src"]
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.doubao.com/"})
        data = urllib.request.urlopen(req, timeout=90).read()
        out = INBOX / "i2i-fiola-normal.png"
        out.write_bytes(data)
        log("saved", out, len(data))
        (ROOT / "i2i-result.json").write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        page.screenshot(path=str(ROOT / "i2i-timeout.png"))
        log("TIMEOUT")
    page.screenshot(path=str(ROOT / "i2i-final.png"))
    time.sleep(2)
    context.close()
