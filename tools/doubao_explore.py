"""Explore the Doubao web UI with Playwright to prepare batch image generation."""
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROME = Path("C:/Users/Sonderan/AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe")
PROFILE = Path("F:/dsh-tmp/doubao-profile")
OUT = Path("F:/dsh-tmp/doubao")
OUT.mkdir(parents=True, exist_ok=True)
PROFILE.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    context = p.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE),
        executable_path=str(CHROME),
        headless=False,
        viewport={"width": 1440, "height": 960},
        args=["--disable-blink-features=AutomationControlled", "--no-first-run"],
    )
    page = context.pages[0] if context.pages else context.new_page()
    page.goto("https://www.doubao.com/chat/", wait_until="domcontentloaded", timeout=90000)
    time.sleep(6)
    print("title:", page.title(), flush=True)
    page.screenshot(path=str(OUT / "explore-1.png"))
    print("url:", page.url, flush=True)
    # dump candidate editors and buttons
    for selector in ["textarea", "[contenteditable=true]", "button"]:
        handles = page.query_selector_all(selector)
        print(selector, "count", len(handles), flush=True)
        for h in handles[:8]:
            try:
                print("   ", repr((h.inner_text() or "")[:40]), h.get_attribute("data-testid"), h.get_attribute("aria-label"), flush=True)
            except Exception:
                pass
    time.sleep(20)
    page.screenshot(path=str(OUT / "explore-2.png"))
    context.close()
print("done")
