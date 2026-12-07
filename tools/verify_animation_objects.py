"""Compare actual animation objects in a clean game against the selected candidate."""
import argparse
import csv
import hashlib
from collections import Counter
from pathlib import Path
from combat_bindings import load_metadata
from guild_assets import main_bundle

DATA = "Our Adventuring Guild_Data"
TYPES = {"AnimationClip", "AnimatorController", "AnimatorOverrideController", "Animator", "Avatar", "Animation"}

def signatures(path):
    cab, env = load_metadata(path)
    return {o.path_id: (o.type.name, o.peek_name() or "",
                        hashlib.sha256(o.get_raw_data()).hexdigest())
            for o in env.objects if o.type.name in TYPES}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", type=Path, required=True)
    p.add_argument("--candidate", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    args = p.parse_args()
    baseline = signatures(main_bundle(args.baseline / DATA))
    candidate = signatures(main_bundle(args.candidate / DATA))
    altered = [key for key in baseline.keys() | candidate.keys()
               if baseline.get(key) != candidate.get(key)]
    if altered:
        raise ValueError(f"{len(altered)} animation objects differ. First IDs: {altered[:10]}")
    with args.report.open("w", newline="", encoding="utf-8-sig") as fp:
        writer = csv.writer(fp)
        writer.writerow(["path_id", "type", "name", "baseline_and_candidate_sha256"])
        for key, values in sorted(candidate.items()):
            writer.writerow((key, *values))
    print(Counter(values[0] for values in baseline.values()))

if __name__ == "__main__":
    main()
