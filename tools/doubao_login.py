"""Open Doubao in a visible Playwright browser and wait until the user logs in."""
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROME = Path("C:/Users/Sonderan/AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe")
PROFILE = Path("F:/dsh-tmp/doubao-profile")
OUT = Path("F:/dsh-tmp/doubao")
LOG = OUT / "login-state.log"


def log(*args):
    line = time.strftime("%H:%M:%S") + " " + " ".join(str(a) for a in args)
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")


OUT.mkdir(parents=True, exist_ok=True)
PROFILE.mkdir(parents=True, exist_ok=True)
if LOG.exists():
    LOG.unlink()

with sync_playwright() as p:
    context = p.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE),
        executable_path=str(CHROME),
        headless=False,
        viewport={"width": 1280, "height": 900},
        args=["--disable-blink-features=AutomationControlled", "--no-first-run"],
    )
    page = context.pages[0] if context.pages else context.new_page()
    page.goto("https://www.doubao.com/chat/", wait_until="domcontentloaded", timeout=120000)
    log("page loaded", page.url)
    page.screenshot(path=str(OUT / "login-page.png"))
    # click obvious login entry if it is a page-level button
    try:
        login = page.query_selector('[data-testid="to_login_button"]')
        if login:
            login.click()
            log("clicked login button")
            time.sleep(2)
            page.screenshot(path=str(OUT / "login-modal.png"))
    except Exception as error:
        log("click login failed", error)
    deadline = time.time() + 30 * 60
    while time.time() < deadline:
        try:
            logged_in = not page.query_selector('[data-testid="to_login_button"]')
            text = page.content()
            if logged_in and ("退出登录" in text or "chat_input" in text or "发送" in text):
                log("LOGIN_OK", page.url)
                page.screenshot(path=str(OUT / "login-done.png"))
                break
        except Exception as error:
            log("poll error", error)
        time.sleep(4)
    else:
        log("LOGIN_TIMEOUT")
    time.sleep(2)
    context.close()
log("login helper finished")
