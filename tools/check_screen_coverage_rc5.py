#!/usr/bin/env python3
"""Reconcile every registered screen to actual viewport evidence or explicit gaps.

This checks semantic markers and manifest membership; it does not claim that
a representative frame proves every variation or human usability. The
publication reviewer may require complete rows; no missing state is implicit.
"""
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

from validation_lanes import RC10_LAYOUT
from source_metadata import runtime_declarations, verify_runtime_binding

ROOT = Path(__file__).resolve().parents[1]
REGISTER = Path("docs/0.9.0/rc5/screens.csv")
MAP = Path("docs/0.9.0/rc5/screen-evidence.json")
CATALOGS = {"startup": (Path("docs/images"), "startup-manifest.json"),
            "control": (Path("docs/0.9.0/rc5/control-gallery"), "control-manifest.json"),
            "route": (Path("docs/0.9.0/rc5/route-gallery"), "route-manifest.json")}


def require(value, explanation):
    if not value:
        raise ValueError(explanation)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve_current_tokens(tokens, version):
    """Current source/package witnesses, not a substitution of historical tags."""
    match = re.fullmatch(r'(\d+\.\d+\.\d+)(?:-rc\.(\d+))?', version)
    require(match is not None, 'Unsupported authored current version for screen bindings')
    package = match[1] + ('rc' + match[2] if match[2] else '')
    return [token.replace('@CURRENT_VERSION@', version).replace('@CURRENT_PACKAGE_VERSION@', package) for token in tokens]


def apply_markers(records, changes):
    """Share all existing frames. Amend only the specified expectations."""
    frames = {(row["screen_id"], item["frame"]): item for row in records for item in row["evidence"]}
    require(isinstance(changes, list) and changes, "Missing screen expectations")
    for change in changes:
        require(isinstance(change, dict) and set(change) == {"screen", "frame", "tokens"}
                and all(isinstance(change[k], str) for k in ("screen", "frame"))
                and isinstance(change["tokens"], list) and change["tokens"]
                and all(isinstance(t, str) and t.strip() for t in change["tokens"]),
                "Invalid screen expectation")
        item = frames.pop((change["screen"], change["frame"]), None)
        require(item is not None, "Unknown or repeated screen expectation")
        item["tokens"] = change["tokens"]


def verify(root, *, require_complete=False, text_evidence=None):
    with (root / REGISTER).open(encoding="utf-8", newline="") as stream:
        register = list(csv.DictReader(stream))
    ids = {row["screen_id"] for row in register}
    version = runtime_declarations(root / "run.py")["VERSION"] if text_evidence is not None else None
    from delivery_formats import format_schema
    mapping = (Path("docs/0.9.0/rc10/screen-evidence.json" if version in RC10_LAYOUT else
                    "docs/0.9.0/rc9/screen-evidence.json" if version == "0.9.0-rc.9" else
                    "docs/0.9.0/rc8/screen-evidence.json" if format_schema(version) == 2 else
                    "docs/0.9.0/rc7/screen-evidence.json") if text_evidence is not None else MAP)
    doc = json.loads((root / mapping).read_text(encoding="utf-8"))
    require(set(doc) == {"schema", "screens"} and doc["schema"] == 1, "Screen evidence schema")
    records = doc["screens"]
    require(isinstance(records, list) and len(records) == len(ids) and
            {row["screen_id"] for row in records} == ids, "Missing, duplicated or unexpected screen evidence identity")
    marker_revisions = {"0.9.0-rc.12": ("rc12",), "0.9.0-rc.13": ("rc12", "rc13")}
    for revision in marker_revisions.get(version, ()):
        path = root / "docs/0.9.0" / revision / "screen-markers.json"
        apply_markers(records, json.loads(path.read_text(encoding="utf-8")))
    manifests = {}
    for key, (directory, filename) in CATALOGS.items():
        location = Path(text_evidence) / key if text_evidence is not None else root / directory
        manifest = json.loads((location / filename).read_text(encoding="utf-8"))
        verify_runtime_binding(manifest, root, require)
        manifests[key] = (location, {row["name"]: row for row in manifest["cases"]})
    count_frames = 0
    gaps = []
    for row in records:
        screen = row["screen_id"]
        require(set(row) == {"screen_id", "evidence", "remaining"} and isinstance(row["remaining"], str)
                and isinstance(row["evidence"], list), "Malformed screen row: " + screen)
        if row["remaining"]:
            gaps.append({"screen_id": screen, "remaining": row["remaining"]})
        else:
            require(bool(row["evidence"]), "A closed screen must have actual evidence: " + screen)
        seen = set()
        for item in row["evidence"]:
            require(set(item) == {"catalog", "case", "frame", "tokens"} and item["catalog"] in manifests
                    and isinstance(item["tokens"], list) and item["tokens"] and
                    all(isinstance(t, str) and t for t in item["tokens"]), "Malformed frame binding: " + screen)
            directory, cases = manifests[item["catalog"]]
            filename = item["frame"]
            identity = (item["catalog"], item["case"], filename)
            require(identity not in seen and isinstance(filename, str) and Path(filename).name == filename
                    and filename.endswith(".png"), "Unsafe or repeated frame binding: " + screen)
            seen.add(identity)
            require(item["case"] in cases, "Missing actual case for " + screen + ": " + item["case"])
            case = cases[item["case"]]
            if text_evidence is not None:
                filename = str(Path(filename).with_suffix(".viewport.txt"))
            images = [record for record in case["images"] if record["file"] == filename]
            require(len(images) == 1, "Frame is not bound to the asserted case: " + screen + "/" + filename)
            frame = images[0]
            viewport = directory / (filename if text_evidence is not None else str(Path(filename).with_suffix(".viewport.txt")))
            require(viewport.is_file() and sha(viewport) == frame["viewport_sha256"],
                    "Viewport is missing/stale: " + filename)
            text = " ".join(viewport.read_text(encoding="utf-8").split()).lower()
            raw = (directory / (item["case"] + ".ansi.txt")).read_bytes()
            end = frame.get("source_end_byte")
            require(type(end) is int and 0 <= end <= len(raw) and
                    hashlib.sha256(raw).hexdigest() == frame["source_sha256"],
                    "Semantic frame source transcript changed: " + filename)
            prefix = raw[:end].decode("utf-8", "replace")
            prefix = " ".join(re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", prefix).split()).lower()
            # Native soft wraps may split a copyable token or a redirected
            # logical line across physical cells. Exact cell replay is checked
            # separately. Match words against the raw prefix, and ignore only
            # whitespace in the text viewport (never missing characters).
            def visible_token(token):
                wanted = " ".join(token.split()).lower()
                return (("".join(wanted.split()) in "".join(text.split())) if text_evidence is not None else wanted in text)
            tokens = resolve_current_tokens(item["tokens"], version) if version is not None else item["tokens"]
            require(all(visible_token(token) and
                        ("".join(token.lower().split()) in "".join(prefix.split()) if text_evidence is not None
                         else " ".join(token.split()).lower() in prefix) for token in tokens),
                    "Semantic markers missing from the actual viewport/transcript prefix: " + screen + "/" + filename)
            count_frames += 1
    require(not require_complete or not gaps, "There are %d explicit outstanding registered screen contracts" % len(gaps))
    return {"schema": 1, "status": "complete" if not gaps else "mapped-with-open-contracts",
            "registered_screens": len(ids), "with_representative_frames": sum(bool(r["evidence"]) for r in records),
            "semantic_frame_bindings": count_frames, "closed_screen_contracts": len(ids) - len(gaps),
            "remaining": gaps, "physical_or_operator_qualification": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--text-evidence", type=Path, help="Current raw terminal catalogs")
    args = parser.parse_args()
    result = verify(args.root.resolve(), require_complete=args.require_complete, text_evidence=args.text_evidence)
    raw = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(raw)
    print(raw, end="")


if __name__ == "__main__":
    main()
