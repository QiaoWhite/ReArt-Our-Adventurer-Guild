"""Doubao NPC batch v2: magenta chroma background for reliable matting.

Same image-to-image flow as doubao_npc_batch but the prompt asks for a solid
magenta background and no ground shadow, which makes background removal exact
(chroma key instead of white-background heuristics, which cannot separate
white clothing or pale skin from a white backdrop).
"""
from __future__ import annotations

import argparse
import json
import re
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROME = Path("C:/Users/Sonderan/AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe")
PROFILE = Path("F:/dsh-tmp/doubao-profile")
ROOT = Path("F:/dsh-tmp/doubao")
OUT = ROOT / "npc2"
LOG = ROOT / "npc2-state.log"
DONE = ROOT / "npc2-done.jsonl"
SPEC = Path("F:/dsh-tmp/guildwork/spec/characters.json")
CHARS = Path("F:/dsh-tmp/guildwork/assets/characters")

OUT.mkdir(parents=True, exist_ok=True)

STYLE = ("以附件图片中的角色为设定参考，绘制一张全新的高完成度日系动漫角色立绘。"
         "角色设定必须与附件一致：发型发色、脸型五官、眼镜或面具等标志物、服装款式与配色、"
         "参考图中的姿势与表情都要保持。"
         "画风要求：游戏官方宣传插画级别的高品质日系立绘——精细五官、眼睛有神带高光、"
         "发丝层次分明、布料质感与自然褶皱、柔和渐变光影、赛璐璐与厚涂结合、清晰有力的线稿、"
         "整体色调柔和高级。参考图只是角色设定，不要沿用它的简单平涂旧画风。"
         "竖版构图，图片尺寸 1024x3072。"
         "背景要求：纯品红色纯色背景（magenta #FF00FF），背景干净无渐变、无阴影、无地面投影，"
         "只出现这一个人物，全身完整入画，四周留白。")


def log(*args):
    line = time.strftime("%H:%M:%S") + " " + " ".join(str(a) for a in args)
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")


def build_jobs(characters):
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    jobs = []
    for character in characters:
        meta_path = CHARS / character / "character.json"
        if not meta_path.is_file():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        description = spec["characters"][character]["prompt"]
        for group, sprites in meta["groups"].items():
            base = re.sub(r"\d+$", "", group) or group
            if base not in spec["characters"][character]["emotions"]:
                continue
            reference = CHARS / character / "sprites" / (sprites[0] + ".png")
            if not reference.is_file():
                continue
            jobs.append({
                "character": character,
                "group": group,
                "reference": str(reference),
                "prompt": STYLE + " 角色特征补充（以附件为准）：" + description + "。",
            })
    return jobs


def generate_one(page, job, wait_seconds=240):
    element = page.query_selector('text=新对话')
    if element:
        element.click()
        time.sleep(1.8)
    inputs = page.query_selector_all("input[type=file]")
    inputs[0].set_input_files(job["reference"])
    time.sleep(3.5)
    editor = page.query_selector_all('[contenteditable="true"]')[0]
    editor.click()
    time.sleep(0.5)
    page.keyboard.insert_text(job["prompt"])
    time.sleep(1.0)
    page.keyboard.press("Enter")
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
            target = OUT / ("%s__%s.png" % (job["character"], job["group"]))
            target.write_bytes(blob)
            return target
    raise TimeoutError("image not produced")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--characters", required=True)
    args = parser.parse_args()
    characters = [c for c in args.characters.split(",") if c]
    jobs = build_jobs(characters)
    done = set()
    if DONE.is_file():
        for line in DONE.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                done.add((row["character"], row["group"]))
            except Exception:
                continue
    pending = [j for j in jobs if (j["character"], j["group"]) not in done]
    log("jobs", len(jobs), "done", len(done), "pending", len(pending))
    if not pending:
        return
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE), executable_path=str(CHROME), headless=False,
            viewport={"width": 1320, "height": 950},
            args=["--disable-blink-features=AutomationControlled", "--no-first-run"])
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://www.doubao.com/chat/", wait_until="domcontentloaded", timeout=120000)
        time.sleep(5)
        while page.query_selector('[data-testid="to_login_button"]') is not None:
            log("WAITING_LOGIN")
            time.sleep(5)
        log("LOGGED_IN")
        for job in pending:
            name = "%s__%s" % (job["character"], job["group"])
            target = OUT / (name + ".png")
            if target.is_file() and target.stat().st_size > 40000:
                continue
            started = time.time()
            try:
                path = generate_one(page, job)
                with DONE.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps({"character": job["character"], "group": job["group"],
                                             "file": str(path),
                                             "seconds": round(time.time() - started, 1)},
                                            ensure_ascii=False) + "\n")
                log("saved", path.name, path.stat().st_size, "in", round(time.time() - started, 1))
            except Exception as error:
                log("ERROR", name, type(error).__name__, str(error)[:200])
            time.sleep(2)
        context.close()
    log("BATCH_DONE")


if __name__ == "__main__":
    main()
