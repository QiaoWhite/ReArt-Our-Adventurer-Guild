"""Compare two stronger image-to-image style prompts for Doubao."""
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

PROMPTS = {
 "style3": ("以附件图片中的角色为设定参考，绘制一张全新的高完成度日系动漫角色立绘。"
            "角色设定要与附件一致：长直金棕色头发、细圆框眼镜、白色泡泡袖衬衫配黑领结、棕色皮革束腰、深灰色长裙。"
            "注意：附件只是角色设定参考，不要沿用附件那种简单平涂的旧画风！"
            "请改用精细的商业级动漫插画风格：立体光影、细腻的头发分缕与高光、眼睛有神、布料质感与褶皱、"
            "柔和的渐变阴影、海报级构图。竖版，图片尺寸 1024x3072，纯白色背景，全身完整入画，四周留白。"),
 "style4": ("把附件角色重绘成游戏官方宣传插画级别的高品质立绘。保持角色设定与附件一致（金棕色长直发、圆框眼镜、"
            "白色泡泡袖衬衫、棕色皮革束腰、深灰长裙、双手交叠、正面站姿）。"
            "画风：日系精致厚涂+赛璐璐混合、精细五官、发丝层次分明、服装细节丰富、柔和自然的光影、高级质感。"
            "竖版竖构图，图片尺寸 1024x3072，纯白色背景，全身完整入画。"),
}


def log(*args):
    print(time.strftime("%H:%M:%S"), *args, flush=True)


def generate(page, name, prompt):
    element = page.query_selector('text=新对话')
    if element:
        element.click(); time.sleep(2)
    inputs = page.query_selector_all('input[type=file]')
    inputs[0].set_input_files(str(REF))
    time.sleep(4)
    editor = page.query_selector_all('[contenteditable="true"]')[0]
    editor.click(); time.sleep(0.5)
    page.keyboard.insert_text(prompt); time.sleep(1)
    page.keyboard.press("Enter")
    log(name, "sent")
    for i in range(90):
        time.sleep(3)
        try:
            data = page.evaluate("""() => Array.from(document.querySelectorAll('img')).map(el => ({
                src: el.src, w: el.naturalWidth, h: el.naturalHeight}))""")
        except Exception:
            continue
        big = [d for d in data if d["w"] >= 400 and "rc_gen_image" in (d["src"] or "")]
        if big:
            url = big[0]["src"]
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.doubao.com/"})
            data_bytes = urllib.request.urlopen(req, timeout=90).read()
            out = INBOX / ("i2i-%s.png" % name)
            out.write_bytes(data_bytes)
            log(name, "saved", out, len(data_bytes), big[0]["w"], big[0]["h"])
            return True
        if i % 8 == 0:
            log(name, "waiting", i)
    page.screenshot(path=str(ROOT / ("i2i-%s-timeout.png" % name)))
    log(name, "TIMEOUT")
    return False


with sync_playwright() as p:
    context = p.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE), executable_path=str(CHROME), headless=False,
        viewport={"width": 1320, "height": 950},
        args=["--disable-blink-features=AutomationControlled", "--no-first-run"])
    page = context.pages[0] if context.pages else context.new_page()
    page.goto("https://www.doubao.com/chat/", wait_until="domcontentloaded", timeout=120000)
    time.sleep(5)
    for name, prompt in PROMPTS.items():
        try:
            generate(page, name, prompt)
        except Exception as error:
            log(name, "ERROR", type(error).__name__, str(error)[:200])
        time.sleep(3)
    context.close()
