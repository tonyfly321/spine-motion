"""Check the six authored motions against source data and their sparse plans."""
import argparse
import copy
import json
import sys
from pathlib import Path

CASE = Path(__file__).resolve().parent
SCRIPTS = CASE.parents[1] / "spine-motion-authoring" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from validate_motion import validate
from inspect_spine import read_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", type=Path)
    args = parser.parse_args()
    source = read_json(CASE / "source.json")
    output = read_json(CASE / "skeleton_set.json")
    summary = read_json(CASE / "motion_summary.json")
    expected = {m["name"] for m in summary}
    if set(output.get("animations", {})) != set(source.get("animations", {})) | expected:
        raise SystemExit("Example animation set differs from the six listed motions")
    if any(output["animations"].get(name) != value for name, value in source.get("animations", {}).items()):
        raise SystemExit("Original animation changed in the combined example")
    results = []
    for motion in summary:
        name = motion["name"]
        # Preserve actual output rig data while isolating the motion for the helper.
        candidate = copy.deepcopy(output)
        candidate["animations"] = copy.deepcopy(source.get("animations", {}))
        candidate["animations"][name] = copy.deepcopy(output["animations"][name])
        result = validate(source, candidate, name, read_json(CASE / "plans" / f"{name}.plan.json"))
        results.append(result)
        if args.report_dir:
            args.report_dir.mkdir(parents=True, exist_ok=True)
            (args.report_dir / f"{name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({k: result[k] for k in ["animation", "ok", "duration", "keys", "requires_review", "errors"]}, ensure_ascii=False))
    raise SystemExit(1 if any(not r["ok"] for r in results) else 2 if any(r["requires_review"] for r in results) else 0)


if __name__ == "__main__":
    main()
