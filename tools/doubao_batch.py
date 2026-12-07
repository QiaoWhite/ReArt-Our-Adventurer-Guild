"""Wait for Doubao login, then generate artwork from a job list.

The browser window stays visible so the user can scan the login QR.  Once the
login button disappears the script walks jobs.json, asks Doubao for each image,
and downloads the generated picture(s) into F:/dsh-tmp/doubao/inbox.
"""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROME = Path("C:/Users/Sonderan/AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe")
PROFILE = Path("F:/dsh-tmp/doubao-profile")
ROOT = Path("F:/dsh-tmp/doubao")
INBOX = ROOT / "inbox"
JOBS = ROOT / "jobs.json"
LOG = ROOT / "batch-state.log"
DONE = ROOT / "batch-done.jsonl"
INBOX.mkdir(parents=True, exist_ok=True)


def log(*args):
    line = time.strftime("%H:%M:%S") + " " + " ".join(str(a) for a in args)
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")


def logged_in(page):
    try:
        return page.query_selector('[data-testid="to_login_button"]') is None
    except Exception:
        return False


def find_editor(page):
    candidates = page.query_selector_all('[contenteditable="true"]')
    best = None
    for candidate in candidates:
        try:
            box = candidate.bounding_box()
            if box and box["height"] > 20 and (best is None or box["height"] > best[0]):
                best = (box["height"], candidate)
        except Exception:
            continue
    return best[1] if best else (candidates[0] if candidates else None)


def collected_srcs(page):
    srcs = []
    for image in page.query_selector_all("img"):
        src = image.get_attribute("src") or ""
        if "byteimg" in src or src.startswith("data:image"):
            srcs.append(src)
    return srcs


def ask(page, prompt, wait_seconds, settle=8):
    editor = find_editor(page)
    if editor is None:
        raise RuntimeError("chat editor not found")
    editor.click()
    time.sleep(0.6)
    page.keyboard.press("Control+A")
    page.keyboard.press("Delete")
    page.keyboard.insert_text(prompt)
    time.sleep(0.8)
    page.keyboard.press("Enter")
    log("prompt sent")
    deadline = time.time() + wait_seconds
    previous = set()
    stable = None
    while time.time() < deadline:
        time.sleep(3)
        try:
            current = set(collected_srcs(page))
        except Exception:
            continue
        new = current - previous
        if new:
            log("new images", len(new))
            stable = current
            time.sleep(settle)
            try:
                stable = set(collected_srcs(page))
            except Exception:
                pass
            if stable:
                return list(stable)
        previous = current
    return list(stable or [])


def download(page, src, path):
    try:
        if src.startswith("data:image"):
            header, payload = src.split(",", 1)
            path.write_bytes(base64.b64decode(payload))
            return path.stat().st_size > 5000
        response = page.request.get(src)
        if response.ok:
            path.write_bytes(response.body())
            return path.stat().st_size > 5000
    except Exception as error:
        log("download error", type(error).__name__, str(error)[:160])
    return False


def main():
    jobs = json.loads(JOBS.read_text(encoding="utf-8")) if JOBS.is_file() else []
    finished = set()
    if DONE.is_file():
        for line in DONE.read_text(encoding="utf-8").splitlines():
            try:
                finished.add(json.loads(line)["name"])
            except Exception:
                continue
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE),
            executable_path=str(CHROME),
            headless=False,
            viewport={"width": 1320, "height": 950},
            args=["--disable-blink-features=AutomationControlled", "--no-first-run"],
        )
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://www.doubao.com/chat/", wait_until="domcontentloaded", timeout=120000)
        time.sleep(4)
        login_poll = 0
        while not logged_in(page):
            login_poll += 1
            if login_poll % 5 == 1:
                log("WAITING_LOGIN", login_poll)
                try:
                    page.screenshot(path=str(ROOT / "waiting-login.png"))
                except Exception:
                    pass
            time.sleep(4)
            try:
                if login_poll % 30 == 0:
                    page.reload(wait_until="domcontentloaded", timeout=60000)
                    time.sleep(3)
            except Exception:
                pass
        log("LOGGED_IN")
        page.screenshot(path=str(ROOT / "logged-in.png"))
        for job in jobs:
            name = job["name"]
            if name in finished:
                continue
            target = INBOX / (name + ".png")
            if target.is_file() and target.stat().st_size > 20000:
                log("skip", name)
                continue
            log("JOB", name)
            try:
                if job.get("new_chat", True):
                    for selector in ['text=新对话', '[data-testid="new-chat"]']:
                        element = page.query_selector(selector)
                        if element:
                            element.click()
                            time.sleep(1.5)
                            break
                srcs = ask(page, job["prompt"], job.get("wait", 180))
                log(name, "candidates", len(srcs))
                saved = []
                for index, src in enumerate(srcs):
                    suffix = "" if index == 0 else "-%d" % index
                    path = INBOX / (name + suffix + ".png")
                    if download(page, src, path):
                        saved.append(path.name)
                log(name, "saved", saved)
                with DONE.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps({"name": name, "files": saved, "time": time.strftime("%F %T")},
                                            ensure_ascii=False) + "\n")
                if not saved:
                    page.screenshot(path=str(ROOT / (name + "-fail.png")))
            except Exception as error:
                log("ERROR", name, type(error).__name__, str(error)[:300])
                try:
                    page.screenshot(path=str(ROOT / (name + "-error.png")))
                except Exception:
                    pass
            time.sleep(2)
        log("ALL_JOBS_DONE", len(jobs))
        time.sleep(5)
        context.close()


if __name__ == "__main__":
    main()
