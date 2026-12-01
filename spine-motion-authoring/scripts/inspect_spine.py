"""Read existing Spine rigs and authored keys; never evaluate or sample animation."""
import argparse
import hashlib
import json
import math
import statistics
from collections import Counter
from pathlib import Path


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def iter_timelines(value, prefix=()):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from iter_timelines(child, prefix + (key,))
    elif isinstance(value, list) and value and all(isinstance(frame, dict) for frame in value):
        yield prefix, value


def iter_attachments(data):
    skins = data.get("skins", {})
    if isinstance(skins, dict):
        entries = skins.items()
    else:
        entries = ((skin.get("name", "default"), skin.get("attachments", {})) for skin in skins)
    for skin_name, slots in entries:
        for slot, attachments in slots.items():
            for name, attachment in attachments.items():
                yield skin_name, slot, name, attachment


def curve_kind(frame, version):
    curve = frame.get("curve")
    if curve == "stepped":
        return "stepped"
    if curve is None:
        return "linear"
    if isinstance(curve, list):
        family = "absolute" if version.startswith("4.") and "from-" not in version else "normalized-or-converted"
        return f"bezier-{family}-{len(curve)}"
    return "curve-other"


def dense_reason(frames, continuous=True):
    """Flag near-uniform high-frequency authored keys. This is a diagnostic, not proof of intent."""
    if not continuous or len(frames) < 12:
        return None
    times = [frame.get("time", 0) for frame in frames]
    if not all(isinstance(t, (int, float)) and math.isfinite(t) for t in times):
        return None
    gaps = [b - a for a, b in zip(times, times[1:]) if b > a]
    if len(gaps) < 11:
        return None
    median = statistics.median(gaps)
    tolerance = max(0.00015, median * 0.05)
    regular = [abs(gap - median) <= tolerance for gap in gaps]
    longest = current = 0
    for match in regular:
        current = current + 1 if match else 0
        longest = max(longest, current)
    if median <= 1 / 15 + 0.00015 and longest >= 10 and sum(regular) / len(regular) >= 0.85:
        return {"keys": len(frames), "median_gap_seconds": round(median, 6), "regular_gap_fraction": round(sum(regular) / len(regular), 3), "longest_regular_run": longest}
    return None


def continuous_path(path):
    return bool(path) and path[0] != "events" and path[-1] not in {"attachment", "drawOrder", "draworder"}


def animation_summary(name, animation, version, detail=False):
    tracks = []
    for path, frames in iter_timelines(animation):
        times = [frame.get("time", 0) for frame in frames]
        report = {"path": "/".join(path), "keys": len(frames), "start": min(times), "end": max(times), "curves": dict(Counter(curve_kind(frame, version) for frame in frames))}
        suspicion = dense_reason(frames, continuous_path(path))
        if suspicion:
            report["possible_bake"] = suspicion
        if detail:
            report["frames"] = frames
        tracks.append(report)
    result = {"name": name, "content_sha256": digest(animation), "duration": max([0] + [track["end"] for track in tracks]), "timelines": len(tracks), "keys": sum(track["keys"] for track in tracks), "max_keys_per_timeline": max([0] + [track["keys"] for track in tracks]), "curves": dict(sum((Counter(track["curves"]) for track in tracks), Counter())), "possible_bake_tracks": [track["path"] for track in tracks if "possible_bake" in track]}
    if detail:
        result["tracks"] = tracks
    return result


def inspect_file(path, selected=(), rig=False):
    data = read_json(path)
    if not isinstance(data, dict) or not isinstance(data.get("bones"), list) or not isinstance(data.get("animations", {}), dict):
        return {"file": str(path), "kind": "not-spine-animation-json"}
    version = str(data.get("skeleton", {}).get("spine", "unknown"))
    animations = [animation_summary(name, animation, version, bool(selected)) for name, animation in data.get("animations", {}).items() if not selected or name in selected]
    all_animations = [animation_summary(name, animation, version) for name, animation in data.get("animations", {}).items()]
    attachments = list(iter_attachments(data))
    directory = Path(path).parent
    atlas_files = sorted(set(directory.glob("*.atlas")) | set(directory.glob("*.atlas.txt")))
    kind = "scaffold" if len(data["bones"]) <= 1 and not any(a["keys"] for a in all_animations) else "rig"
    result = {"file": str(path), "kind": kind, "version": version, "converted": "from-" in version, "file_sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(), "animation_sha256": digest(data.get("animations", {})), "bones": len(data["bones"]), "slots": len(data.get("slots", [])), "ik": len(data.get("ik", [])), "transform_constraints": len(data.get("transform", [])), "path_constraints": len(data.get("path", [])), "skins_format": "dict" if isinstance(data.get("skins", {}), dict) else "list", "attachments_by_type": dict(Counter(a.get("type", "region") for _, _, _, a in attachments)), "atlas_candidates": [str(p) for p in atlas_files], "animation_count": len(data.get("animations", {})), "animations": animations}
    same = {}
    for animation in all_animations:
        same.setdefault(animation["content_sha256"], []).append(animation["name"])
    result["duplicate_animations"] = [names for names in same.values() if len(names) > 1]
    result["zero_key_animations"] = [a["name"] for a in all_animations if not a["keys"]]
    if selected:
        result["missing_animation_names"] = sorted(set(selected) - set(data.get("animations", {})))
    if rig:
        result["rig"] = {"skeleton": data.get("skeleton", {}), "bones": data["bones"], "slots": data.get("slots", []), "ik": data.get("ik", []), "transform": data.get("transform", []), "path": data.get("path", []), "events": data.get("events", {}), "attachments": [{"skin": skin, "slot": slot, "name": name, "type": a.get("type", "region"), "path": a.get("path", name), "uv_vertices": len(a.get("uvs", [])) // 2, "vertices_components": len(a.get("vertices", [])), "parent": a.get("parent")} for skin, slot, name, a in attachments]}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--animation", action="append", default=[])
    parser.add_argument("--rig", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    paths = sorted(args.input.rglob("*.json")) if args.input.is_dir() else [args.input]
    reports = []
    for path in paths:
        try:
            reports.append(inspect_file(path, args.animation, args.rig))
        except (ValueError, OSError, TypeError, AttributeError) as error:
            reports.append({"file": str(path), "kind": "unreadable", "error": str(error)})
    groups = {}
    for report in reports:
        if report.get("kind") == "rig":
            groups.setdefault(report["animation_sha256"], []).append(report["file"])
    summary = {"files": len(reports), "rig_files": sum(r.get("kind") == "rig" for r in reports), "scaffolds": sum(r.get("kind") == "scaffold" for r in reports), "animation_entries": sum(r.get("animation_count", 0) for r in reports if r.get("kind") == "rig"), "zero_key_animation_entries": sum(len(r.get("zero_key_animations", [])) for r in reports if r.get("kind") == "rig"), "duplicate_animation_sets": [files for files in groups.values() if len(files) > 1]}
    report = {"summary": summary, "files": reports}
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False))
    else:
        print(text)


if __name__ == "__main__":
    main()
