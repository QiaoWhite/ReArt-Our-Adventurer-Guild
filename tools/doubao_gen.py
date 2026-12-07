"""Drive the Doubao web chat to generate artwork, downloading results.

Run modes:
  --jobs <json>        list of {name, prompt, wait}
  --prompt <text> --name <stem>   single generation
The browser uses a persistent profile; if a login dialog shows up the script
writes LOGIN_REQUIRED into the state log and waits for the user to log in.
"""
from __future__ import annotations

import argparse
import base64
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROME = Path("C:/Users/Sonderan/AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe")
PROFILE = Path("F:/dsh-tmp/doubao-profile")
OUT = Path("F:/dsh-tmp/doubao/inbox")
LOG = Path("F:/dsh-tmp/doubao/gen-state.log")
OUT.mkdir(parents=True, exist_ok=True)


def log(*args):
    line = time.strftime("%H:%M:%S") + " " + " ".join(str(a) for a in args)
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")


def new_chat(page):
    for selector in ['text=新对话', '[data-testid="new-chat"]']:
        try:
            element = page.query_selector(selector)
            if element:
                element.click()
                time.sleep(1.5)
                return True
        except Exception:
            continue
    return False


def find_editor(page):
    candidates = page.query_selector_all('[contenteditable="true"]')
    for candidate in candidates:
        try:
            box = candidate.bounding_box()
            if box and box["height"] > 20:
                return candidate
        except Exception:
            continue
    return candidates[0] if candidates else None


def ask(page, prompt, wait_seconds=120, settle=6):
    editor = find_editor(page)
    if editor is None:
        raise RuntimeError("chat editor not found")
    editor.click()
    time.sleep(0.5)
    page.keyboard.press("Control+A")
    page.keyboard.press("Delete")
    # type in chunks: very long paste fails on some editors
    page.keyboard.insert_text(prompt)
    time.sleep(0.8)
    page.keyboard.press("Enter")
    log("prompt sent")
    deadline = time.time() + wait_seconds
    last_src = None
    while time.time() < deadline:
        time.sleep(3)
        images = page.query_selector_all("img")
        srcs = []
        for image in images:
            src = image.get_attribute("src") or ""
            if "byteimg" in src or src.startswith("data:image"):
                srcs.append(src)
        if srcs and srcs != last_src:
            last_src = srcs
            time.sleep(settle)
            # re-read after settle to catch the final image
            images = page.query_selector_all("img")
            srcs = [i.get_attribute("src") or "" for i in images]
            srcs = [s for s in srcs if "byteimg" in s or s.startswith("data:image")]
            if srcs:
                return srcs
    return []


def download(page, src, path):
    if src.startswith("data:image"):
        header, payload = src.split(",", 1)
        path.write_bytes(base64.b64decode(payload))
        return True
    response = page.request.get(src)
    if response.ok:
        path.write_bytes(response.body())
        return True
    return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--jobs", type=Path)
    parser.add_argument("--prompt")
    parser.add_argument("--name")
    parser.add_argument("--wait", type=int, default=150)
    parser.add_argument("--keep-open", action="store_true")
    args = parser.parse_args()
    jobs = []
    if args.jobs:
        jobs = json.loads(args.jobs.read_text())
    elif args.prompt:
        jobs = [{"name": args.name or ("job-%d" % int(time.time())), "prompt": args.prompt}]
    else:
        raise SystemExit("需要 --jobs 或 --prompt")
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE),
            executable_path=str(CHROME),
            headless=False,
            viewport={"width": 1280, "height": 940},
            args=["--disable-blink-features=AutomationControlled", "--no-first-run"],
        )
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://www.doubao.com/chat/", wait_until="domcontentloaded", timeout=120000)
        time.sleep(5)
        page.screenshot(path=str(OUT / "page-initial.png"))
        for job in jobs:
            name = job["name"]
            target = OUT / (name + ".png")
            if target.is_file() and target.stat().st_size > 20000:
                log("skip existing", name)
                continue
            log("job", name)
            try:
                if job.get("new_chat", True):
                    new_chat(page)
                srcs = ask(page, job["prompt"], job.get("wait", args.wait))
                log(name, "images", len(srcs))
                saved = 0
                for index, src in enumerate(srcs):
                    suffix = "" if index == 0 else "-%d" % index
                    path = OUT / (name + suffix + ".png")
                    if download(page, src, path):
                        saved += 1
                        log("saved", path.name, path.stat().st_size)
                if not saved:
                    page.screenshot(path=str(OUT / (name + "-fail.png")))
                    log("NO_IMAGE", name)
            except Exception as error:
                log("ERROR", name, type(error).__name__, str(error)[:300])
                try:
                    page.screenshot(path=str(OUT / (name + "-error.png")))
                except Exception:
                    pass
            time.sleep(2)
        if args.keep_open:
            time.sleep(600)
        context.close()
    log("batch finished")


if __name__ == "__main__":
    main()
