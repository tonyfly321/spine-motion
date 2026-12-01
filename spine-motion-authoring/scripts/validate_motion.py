"""Validate a new full Spine JSON against its source and semantic sparse-key plan. No playback sampling."""
import argparse
import json
import math
from pathlib import Path
from inspect_spine import continuous_path, dense_reason, iter_attachments, iter_timelines, read_json


def near(a, b, tolerance=0.00015):
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) <= tolerance


def curve_components(path):
    """Number of animated components read by the supported native 4.1 timeline."""
    section, kind = path[0], path[-1]
    if section == "bones":
        if kind in {"translate", "scale", "shear"}:
            return 2
        if kind in {"rotate", "translatex", "translatey", "scalex", "scaley", "shearx", "sheary"}:
            return 1
    elif section == "slots":
        return {"alpha": 1, "rgb": 3, "rgba": 4, "rgb2": 6, "rgba2": 7}.get(kind)
    elif section == "ik":
        return 2
    elif section == "transform":
        return 6
    elif section == "path":
        return {"position": 1, "spacing": 1, "mix": 3}.get(kind)
    elif kind == "deform" and section in {"deform", "attachments"}:
        return 1
    return None


def frame_state(frame, path, version):
    kind = path[-1]
    if path[0] == "ik":
        result = {"mix": 1, "softness": 0, "bendPositive": True, "compress": False, "stretch": False}
        result.update({k: v for k, v in frame.items() if k not in {"time", "curve"}})
        return result
    if kind == "deform":
        offset = frame.get("offset", 0)
        return {offset + i: value for i, value in enumerate(frame.get("vertices", [])) if abs(value) > 0.00001}
    if path[0] == "deform":
        offset = frame.get("offset", 0)
        return {offset + i: value for i, value in enumerate(frame.get("vertices", [])) if abs(value) > 0.00001}
    defaults = {}
    if kind == "rotate":
        defaults = {"value": 0} if version.startswith("4.") and "from-" not in version else {"angle": 0}
    elif kind in {"translate", "shear"}:
        defaults = {"x": 0, "y": 0}
    elif kind == "scale":
        defaults = {"x": 1, "y": 1}
    elif kind in {"translatex", "translatey", "shearx", "sheary"}:
        defaults = {"value": 0}
    elif kind in {"scalex", "scaley"}:
        defaults = {"value": 1}
    elif kind == "attachment":
        defaults = {"name": None}
    elif kind in {"drawOrder", "draworder"}:
        defaults = {"offsets": []}
    result = dict(defaults)
    result.update({k: v for k, v in frame.items() if k not in {"time", "curve", "c2", "c3", "c4"}})
    return result


def states_equal(a, b):
    if a.keys() != b.keys():
        return False
    return all(near(a[k], b[k]) if isinstance(a[k], (int, float)) and isinstance(b[k], (int, float)) else a[k] == b[k] for k in a)


def deform_length(attachments, key, seen=None):
    seen = set() if seen is None else seen
    if key in seen or key not in attachments:
        raise ValueError("missing or cyclic linked mesh")
    seen.add(key)
    attachment = attachments[key]
    if attachment.get("type") == "linkedmesh":
        return deform_length(attachments, (attachment.get("skin") or "default", key[1], attachment["parent"]), seen)
    vertices = attachment.get("vertices", [])
    uvs = attachment.get("uvs", [])
    if attachment.get("type") != "mesh" or not uvs:
        raise ValueError("deform requires a mesh")
    if len(vertices) == len(uvs):
        return len(vertices)
    position = influences = vertex_count = 0
    while position < len(vertices):
        count = vertices[position]
        if not isinstance(count, (int, float)) or not math.isfinite(count) or count < 1 or int(count) != count:
            raise ValueError("invalid weighted vertex encoding")
        count = int(count)
        position += 1 + 4 * count
        influences += count
        vertex_count += 1
    if position != len(vertices) or vertex_count * 2 != len(uvs):
        raise ValueError("invalid weighted vertex length")
    return influences * 2


def validate(source, output, name, plan, replace=False, allow_event_definitions=False):
    errors, warnings = [], []
    density_review, constraint_review = [], []
    animations = output.get("animations", {})
    if name not in animations:
        return {"ok": False, "errors": ["animation missing in output"], "warnings": []}
    if name in source.get("animations", {}) and not replace:
        errors.append("animation already exists in source; use --replace only for a requested edit")
    for key in set(source) | set(output):
        if key == "animations":
            continue
        if key == "events" and allow_event_definitions:
            if any(output.get("events", {}).get(k) != v for k, v in source.get("events", {}).items()):
                errors.append("original event definitions changed")
        elif source.get(key) != output.get(key):
            errors.append("shared rig data changed: " + key)
    for key, value in source.get("animations", {}).items():
        if key != name and animations.get(key) != value:
            errors.append("original animation changed or removed: " + key)
    if set(animations) - set(source.get("animations", {})) - {name}:
        errors.append("unrequested additional animations")
    version = str(output.get("skeleton", {}).get("spine", "unknown"))
    native4 = version.startswith("4.") and "from-" not in version
    if "from-" in version:
        warnings.append("conversion provenance label: runtime compatibility needs separate verification")
    if plan.get("animation") != name:
        errors.append("plan animation name mismatch")
    duration = plan.get("duration")
    if not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0:
        return {"ok": False, "errors": errors + ["plan duration must be finite and positive"], "warnings": warnings}
    semantic_events = {}
    for event in plan.get("events", []):
        event_id, time = event.get("id"), event.get("time")
        if not event_id or event_id in semantic_events or not event.get("purpose"):
            errors.append("semantic events require unique id and meaningful purpose")
            continue
        if not isinstance(time, (int, float)) or not math.isfinite(time) or not 0 <= time <= duration + 0.00015:
            errors.append("invalid semantic event time: " + str(event_id))
            continue
        semantic_events[event_id] = time
    planned = {}
    for track in plan.get("tracks", []):
        path = track.get("path")
        if not isinstance(path, list) or not path or not all(isinstance(k, str) for k in path):
            errors.append("track path must be a list of exact JSON keys")
            continue
        key = tuple(path)
        if key in planned:
            errors.append("duplicate plan track: " + repr(path))
        planned[key] = track
    tracks = dict(iter_timelines(animations[name]))
    allowed_sections = {"bones", "slots", "ik", "transform", "path", "deform", "attachments", "events", "drawOrder", "draworder"}
    if set(animations[name]) - allowed_sections:
        errors.append("unknown animation sections, including unsupported scalar fields")
    if not tracks:
        errors.append("new animation has no authored keys")
    if set(tracks) != set(planned):
        errors.append("output timeline set differs from sparse plan")
    bones = {b["name"] for b in output.get("bones", [])}
    slots = {s["name"] for s in output.get("slots", [])}
    attachments = {(skin, slot, attachment): data for skin, slot, attachment, data in iter_attachments(output)}
    constraints = {group: {item["name"] for item in output.get(group, [])} for group in ("ik", "transform", "path")}
    max_time, key_count = 0, 0
    loop_pose_checked = bool(plan.get("loop"))
    motion_space = plan.get("motion_space", "in_place")
    root_name = plan.get("root_bone", output.get("bones", [{}])[0].get("name"))
    if motion_space not in {"in_place", "root_motion"}:
        errors.append("motion_space must be in_place or root_motion")
    if motion_space == "root_motion":
        warnings.append("root displacement endpoints are not closed; verify per-cycle accumulation and velocity separately")
    for path, frames in tracks.items():
        label = repr(list(path))
        if path[0] not in {"bones", "slots", "ik", "transform", "path", "deform", "attachments", "events", "drawOrder", "draworder"}:
            errors.append("unknown animation section: " + label)
        key_count += len(frames)
        times = [frame.get("time", 0) for frame in frames]
        if not all(isinstance(t, (int, float)) and math.isfinite(t) and 0 <= t <= duration + 0.00015 for t in times):
            errors.append("invalid key time: " + label)
            continue
        max_time = max(max_time, max(times))
        if any(b < a or (b == a and path[0] != "events") for a, b in zip(times, times[1:])):
            errors.append("keys are not strictly ordered: " + label)
        spec = planned.get(path, {})
        listed = spec.get("keys", [])
        if len(listed) != len(frames):
            errors.append("key count differs from semantic plan: " + label)
        else:
            for expected, time in zip(listed, times):
                event_id = expected.get("event")
                if event_id not in semantic_events or not expected.get("reason") or not near(expected.get("time", -999), time) or not near(semantic_events.get(event_id, -999), time):
                    errors.append("key lacks matching semantic event/time/reason: " + label)
        budget = spec.get("key_budget", len(listed))
        if not isinstance(budget, int) or len(frames) > budget:
            errors.append("planned key budget exceeded: " + label)
        suspicion = dense_reason(frames, continuous_path(path))
        if suspicion:
            density_review.append({"path": list(path), **suspicion})
        if path[0] == "bones" and (len(path) < 3 or path[1] not in bones):
            errors.append("unknown bone: " + label)
        if path[0] == "slots" and (len(path) < 3 or path[1] not in slots):
            errors.append("unknown slot: " + label)
        if path[0] in constraints and (len(path) < 2 or path[1] not in constraints[path[0]]):
            errors.append("unknown constraint: " + label)
        if path[0] == "events" and any(frame.get("name") not in output.get("events", {}) for frame in frames):
            errors.append("undefined Spine event: " + label)
        if path[0] == "slots" and path[-1] == "attachment":
            for frame in frames:
                if frame.get("name") is not None and not any(slot == path[1] and name == frame["name"] for _, slot, name in attachments):
                    errors.append("missing slot attachment: " + label)
        if path[0] == "bones" and path[-1] == "rotate":
            wrong = "angle" if native4 else "value"
            if any(wrong in frame for frame in frames):
                errors.append("rotation key uses wrong schema field: " + label)
        if path[0] == "bones":
            kind = path[-1]
            field_sets = {"rotate": {"value" if native4 else "angle"}, "translate": {"x", "y"}, "scale": {"x", "y"}, "shear": {"x", "y"}, "translatex": {"value"}, "translatey": {"value"}, "scalex": {"value"}, "scaley": {"value"}, "shearx": {"value"}, "sheary": {"value"}}
            if kind not in field_sets:
                errors.append("unsupported bone timeline for supported format families: " + label)
            else:
                allowed = field_sets[kind] | {"time", "curve"}
                if any(set(frame) - allowed for frame in frames):
                    errors.append("unexpected bone key field: " + label)
        for frame in frames:
            curve = frame.get("curve")
            if curve is not None and curve != "stepped":
                components = curve_components(path) if native4 else 1
                expected = components * 4 if components is not None else None
                valid = isinstance(curve, list) and (len(curve) == expected if expected is not None else len(curve) >= 4 and len(curve) % 4 == 0)
                if not valid:
                    detail = f"; expected {expected} control values" if expected is not None else ""
                    errors.append("curve encoding does not match timeline components/version: " + label + detail)
        if native4 and path[0] == "deform":
            errors.append("native 4.x deform must use attachments/skin/slot/attachment/deform")
        deform_key = tuple(path[1:4]) if path[0] == "deform" or (path[0] == "attachments" and path[-1] == "deform") else None
        if deform_key:
            try:
                length = deform_length(attachments, deform_key)
                for frame in frames:
                    offset = frame.get("offset", 0)
                    if not isinstance(offset, int) or offset < 0 or offset + len(frame.get("vertices", [])) > length:
                        errors.append("deform range invalid: " + label)
            except (ValueError, KeyError, TypeError) as error:
                errors.append("deform binding invalid: " + label + " " + str(error))
        accumulated_root_track = motion_space == "root_motion" and path[:2] == ("bones", root_name) and path[-1] in {"translate", "translatex", "translatey"}
        if loop_pose_checked and path[0] != "events" and not accumulated_root_track:
            if not near(times[0], 0):
                errors.append("cyclic controlled track needs a defined time-zero state: " + label)
            if path[0] in {"transform", "path"}:
                constraint_review.append(list(path))
            elif not states_equal(frame_state(frames[0], path, version), frame_state(frames[-1], path, version)):
                errors.append("cyclic endpoint states differ: " + label)
    def finite_numbers(value):
        if isinstance(value, dict):
            return all(finite_numbers(v) for v in value.values())
        if isinstance(value, list):
            return all(finite_numbers(v) for v in value)
        return not isinstance(value, (int, float)) or math.isfinite(value)
    if not finite_numbers(animations[name]):
        errors.append("non-finite value in new animation")
    if not near(max_time, duration):
        errors.append("actual maximum key time differs from requested duration")
    warnings.append("statistics and semantic plan cannot prove absence of fixed-step code; review authoring method")
    warnings.append("no runtime sampling performed; contact, curve tangents, meshes and playback remain visual/pose checks")
    if density_review:
        warnings.append("dense timing is a review signal, not proof of baking; verify semantic cycles and authoring code without deleting real events to avoid a threshold")
    if constraint_review:
        warnings.append("transform/path constraint defaults are not fully normalized; check those cyclic states in the matching runtime/editor")
    return {"ok": not errors, "animation": name, "duration": max_time, "timelines": len(tracks), "keys": key_count, "loop_endpoint_states_checked": loop_pose_checked and not constraint_review, "requires_review": bool(density_review or constraint_review), "density_review": density_review, "constraint_loop_review": constraint_review, "errors": errors, "warnings": warnings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--animation", required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--allow-event-definitions", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        raise SystemExit("source and output must differ so preservation can be verified")
    result = validate(read_json(args.source), read_json(args.output), args.animation, read_json(args.plan), args.replace, args.allow_event_definitions)
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding="utf-8")
    print(text)
    raise SystemExit(1 if not result["ok"] else (2 if result.get("requires_review") else 0))


if __name__ == "__main__":
    main()
