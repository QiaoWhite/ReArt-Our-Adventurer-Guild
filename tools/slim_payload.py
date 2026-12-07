"""Slim a payload by pruning legacy patches that no supported upgrade path needs.

Only two historical states exist for players: the clean original and the
published six-stage release (commit 7cfc9e4, installer prefix 46098d39).
Every legacy delta that would upgrade from some unpublished intermediate build
is dropped, which cuts the payload dramatically.
"""
import argparse
import json
import shutil
import subprocess
from pathlib import Path

PUBLISHED_COMMIT = "7cfc9e4"


def git_show_json(repo, path):
    text = subprocess.check_output(["git", "show", "%s:%s" % (PUBLISHED_COMMIT, path)], cwd=str(repo))
    return json.loads(text.decode("utf-8"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default="F:/Program Files/Steam/steamapps/common/Our Adventurer Guild/GuildRepaint")
    parser.add_argument("--work", default="F:/dsh-tmp/slim-work")
    parser.add_argument("--apply", action="store_true", help="write the slim payload into the work dir")
    args = parser.parse_args()
    repo = Path(args.repo)
    payload = repo / "tools/payload"
    manifest = json.loads((payload / "manifest.json").read_text(encoding="utf-8"))
    published = git_show_json(repo, "tools/payload/manifest.json")
    pub_by_name = {row[0]: row for row in published}
    needed = {}
    for row in manifest:
        name, file, offset, size, old_sha, new_sha, key = row
        published_row = pub_by_name.get(name)
        if published_row is None:
            continue
        published_sha = published_row[5]
        if published_sha in (old_sha, new_sha):
            continue
        needed.setdefault(key, set()).add(published_sha)
    legacy = json.loads((payload / "legacy.json").read_text(encoding="utf-8"))
    history = json.loads((payload / "legacy_versions.json").read_text(encoding="utf-8"))
    keep_legacy = {}
    keep_history = {}
    for key, historical in legacy.items():
        if historical in needed.get(key, set()):
            keep_legacy[key] = historical
    for key, hashes in history.items():
        wanted = needed.get(key, set())
        kept = {h: name for h, name in hashes.items() if h in wanted}
        if kept:
            keep_history[key] = kept
    referenced = {"legacy-" + key for key in keep_legacy}
    referenced.update(name for hashes in keep_history.values() for name in hashes.values())
    drop = []
    for path in (payload / "patches").glob("legacy-*"):
        if path.name not in referenced:
            drop.append(path)
    saved = sum(path.stat().st_size for path in drop)
    print("needed keys", len(needed), "legacy keep", len(keep_legacy), "history keep", len(keep_history))
    print("legacy patch files referenced", len(referenced), "to drop", len(drop),
          "saving MB", round(saved / 1e6, 1))
    if args.apply:
        work = Path(args.work)
        if work.exists():
            shutil.rmtree(work)
        work.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(payload, work / "payload")
        (work / "payload/legacy.json").write_text(json.dumps(keep_legacy), encoding="utf-8")
        (work / "payload/legacy_versions.json").write_text(json.dumps(keep_history, ensure_ascii=False),
                                                           encoding="utf-8")
        for path in drop:
            (work / "payload/patches" / path.name).unlink(missing_ok=True)
        shutil.copy2(repo / "tools/stages.json", work / "stages.json")
        total = sum(p.stat().st_size for p in (work / "payload").rglob("*") if p.is_file())
        print("slim payload MB", round(total / 1e6, 1), "->", work / "payload")
    else:
        print("dry run only; pass --apply to write", args.work)


if __name__ == "__main__":
    main()
