"""Text-to-image sheet generation through the Doubao web chat.

Unlike image-to-image (which inherits the flat original art style),
text-to-image produces a fully redrawn illustration.  A three-pose expression
sheet keeps the same character across poses within one generation.
"""
from __future__ import annotations

import argparse
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROME = Path("C:/Users/Sonderan/AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe")
PROFILE = Path("F:/dsh-tmp/doubao-profile")
ROOT = Path("F:/dsh-tmp/doubao")
OUT = ROOT / "t2i"
OUT.mkdir(parents=True, exist_ok=True)
LOG = ROOT / "t2i-state.log"


def log(*args):
    line = time.strftime("%H:%M:%S") + " " + " ".join(str(a) for a in args)
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")


def generate(page, name, prompt, wait_seconds=180, ref=None):
    element = page.query_selector('text=新对话')
    if element:
        element.click()
        time.sleep(1.8)
    if ref:
        inputs = page.query_selector_all("input[type=file]")
        if inputs:
            inputs[0].set_input_files(str(ref))
            time.sleep(3.5)
    editors = []
    for _attempt in range(20):
        editors = page.query_selector_all('[contenteditable="true"]')
        if editors:
            break
        time.sleep(2)
    if not editors:
        page.screenshot(path=str(ROOT / (name + "-noeditor.png")))
        raise RuntimeError("no chat editor")
    editor = editors[0]
    editor.click()
    time.sleep(0.5)
    page.keyboard.insert_text(prompt)
    time.sleep(1.0)
    page.keyboard.press("Enter")
    log(name, "sent")
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        time.sleep(3)
        try:
            data = page.evaluate(
                "() => Array.from(document.querySelectorAll('img')).map(el => "
                "({src: el.src, w: el.naturalWidth, h: el.naturalHeight}))")
        except Exception:
            continue
        generated = [d for d in data if d["w"] >= 400 and "rc_gen_image" in (d["src"] or "")]
        if generated:
            url = generated[0]["src"]
            request = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0", "Referer": "https://www.doubao.com/"})
            blob = urllib.request.urlopen(request, timeout=120).read()
            target = OUT / (name + ".png")
            target.write_bytes(blob)
            log(name, "saved", len(blob), generated[0]["w"], generated[0]["h"])
            return target
    page.screenshot(path=str(ROOT / (name + "-timeout.png")))
    raise TimeoutError("no image")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True)
    parser.add_argument("--prompt", default=None)
    parser.add_argument("--prompt-file", default=None)
    parser.add_argument("--ref", default=None)
    parser.add_argument("--wait", type=int, default=180)
    parser.add_argument("--show", action="store_true",
                        help="show the browser window (forbidden during unattended runs; headless is the default)")
    args = parser.parse_args()
    prompt = args.prompt
    if prompt is None and args.prompt_file:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8").strip()
    if not prompt:
        raise SystemExit("prompt required")
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE), executable_path=str(CHROME), headless=not args.show,
            viewport={"width": 1320, "height": 950},
            args=["--disable-blink-features=AutomationControlled", "--no-first-run"])
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://www.doubao.com/chat/", wait_until="domcontentloaded", timeout=120000)
        time.sleep(5)
        if page.query_selector('[data-testid="to_login_button"]') is not None:
            raise SystemExit("not logged in")
        generate(page, args.name, prompt, args.wait, Path(args.ref) if args.ref else None)
        context.close()


if __name__ == "__main__":
    main()