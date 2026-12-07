"""Test: one 3-pose expression sheet keeps a character consistent."""
import time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

CHROME = Path("C:/Users/Sonderan/AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe")
PROFILE = Path("F:/dsh-tmp/doubao-profile")
ROOT = Path("F:/dsh-tmp/doubao")
OUT = ROOT / "sheets"
OUT.mkdir(parents=True, exist_ok=True)
REF = Path("F:/dsh-tmp/guildwork/assets/characters/Fiola/sprites/Fiola_Normal01.png")

def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)

PROMPT = ("以附件角色为设定参考，画一张**角色表情设定图**：横向并排三个全身立绘，三个人物必须是**同一个角色**，"
          "外形、发型发色、五官、服装（白衬衫黑领结、棕色皮革束腰、深灰长裙）、画风完全一致，只有表情不同："
          "从左到右分别是 ①平静自然 ②温柔微笑 ③悲伤低头。"
          "画风：高品质日系游戏宣传插画，精细五官、发丝层次、布料质感、柔和光影、干净线稿、色调柔和高级。"
          "横版构图，图片尺寸 3072x1024，纯白色背景，三个人物等距排列、全身完整入画，人物之间留出空隙。")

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
    inputs = page.query_selector_all('input[type=file]')
    inputs[0].set_input_files(str(REF)); time.sleep(3.5)
    editor = page.query_selector_all('[contenteditable="true"]')[0]
    editor.click(); time.sleep(0.5)
    page.keyboard.insert_text(PROMPT); time.sleep(1)
    page.keyboard.press("Enter")
    log("sent")
    for i in range(80):
        time.sleep(3)
        try:
            data = page.evaluate("() => Array.from(document.querySelectorAll('img')).map(el => ({src: el.src, w: el.naturalWidth, h: el.naturalHeight}))")
        except Exception:
            continue
        gen = [d for d in data if d["w"] >= 400 and "rc_gen_image" in (d["src"] or "")]
        if gen:
            url = gen[0]["src"]
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.doubao.com/"})
            blob = urllib.request.urlopen(req, timeout=90).read()
            path = OUT / "Fiola__sheet-NSa.png"
            path.write_bytes(blob)
            log("saved", path, len(blob), gen[0]["w"], gen[0]["h"])
            break
        if i % 8 == 0:
            log("waiting", i)
    page.screenshot(path=str(ROOT / "sheet-page.png"))
    context.close()
log("done")
