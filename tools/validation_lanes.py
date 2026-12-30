#!/usr/bin/env python3
"""Reviewed candidate qualification lane policy, shared by CI and publication.

The exact observed interpreter/image identity still belongs to each receipt.
The experimental preview is separate from the stable interpreter set.
"""
import argparse
import json
from pathlib import Path
import re
import sys


LEGACY_SERIES = ("3.8", "3.12", "3.15")
RC5_PYTHON = {
    "3.8": "3.8.20", "3.9": "3.9.25", "3.10": "3.10.22", "3.11": "3.11.18",
    "3.12": "3.12.16", "3.13": "3.13.18", "3.14": "3.14.10", "3.15": "3.15.2",
}
PREVIEW = {"python": "3.16", "version": "3.16.0-alpha.2", "reported": "3.16.0a2",
           "preview": True}
LEGACY_LINUX = {
    "debian": "debian:13-slim", "ubuntu": "ubuntu:24.04",
    "arch": "archlinux:base", "fedora": "registry.fedoraproject.org/fedora:44",
    "rocky": "rockylinux/rockylinux:9", "alpine": "alpine:3.23",
    "systemrescue": "systemrescue-13.03-amd64.iso",
}
LINUX_IMAGES = {**LEGACY_LINUX, "debian12": "debian:12-slim",
                "rocky10": "rockylinux/rockylinux:10",
                "ubi8": "registry.access.redhat.com/ubi8/ubi:8.10",
                "ubi9": "registry.access.redhat.com/ubi9/ubi:latest",
                "ubi10": "registry.access.redhat.com/ubi10/ubi:latest"}
# Explicit reduced-tool userspace scope. Missing fio may be reported here;
# every other native control and every mandatory stable Python suite stays strict.
REDUCED_FIO_LANES = frozenset(("systemrescue", "ubi8", "ubi9", "ubi10"))
REDUCED_EXT4_LANES = frozenset(("ubi8", "ubi9", "ubi10"))
RC4_BASELINE = "v0.9.0-rc.4"
RC4_COMMIT = "ab611498f3c0c3a3e660eca3ac373bc44a391170"
RC7_COMMIT = "002ef53ffe07167a6334713125ac702bafb2b03f"
RC8_COMMIT = "840b189a5555903ac989dfbb03f5909ce1127898"
RC20_COMMIT = "d32136ae2fc656fc0ad548ba07356a4fcaa459a0"
RC21_COMMIT = "52d5859a1bfa9739858e446cf8b31788d253322e"
RC21_RUNTIME_SHA256 = "52b333b85d06900a5174c0531a060a4522b25178a6f031999fca3c36532e32ad"
RC20_RUNTIME_SHA256 = "33802a109b2e402b3bf6cd7b075540f531bf4543ec1e425e2088e00c89e06879"
RC19_COMMIT = "8d7a935f38259489ebce7d1e5975914ebbfec466"
RC19_RUNTIME_SHA256 = "f1df2541035fb3a3cafec424ea3b77c3b8af6d9a4500a37dc92a1988c06d6e62"
RC18_COMMIT = "afc3364070cf15d91c1fee1544459ab5254437a6"
RC18_RUNTIME_SHA256 = "5efacc0a743e3b0f7b574f551810364b09696dead9d70dd9aa80025aefbc2550"
RC17_COMMIT = "3a31acfee1effd541d2c8e5c87ad5d3de356a325"
RC17_RUNTIME_SHA256 = "ed5361898642cd6602663b86fc2bab75003dfe7a9cc14f7e8bcbf91cc49eb58a"
RC16_COMMIT = "eb4113e052cbfa675e7c4a5b74278db59758f44d"
RC16_RUNTIME_SHA256 = "a79cc1875430a45e85f4716eb8a4b1f02e461bf1975d2466598a0d43fce2db31"
RC15_COMMIT = "9d52240cc18a4c16b79e86676a89d9a2988d95ba"
RC15_RUNTIME_SHA256 = "0e9420812665469f6fd2518c42acbdd0de2bbb15c64274f21d8d98c0cc438ac3"
RC14_COMMIT = "e7d6543e1805d2fcb1d8da092d28b7f2e39a2127"
RC14_RUNTIME_SHA256 = "04e78c973a37da3ba66155edd3823a00b4872df808a831b2489200c23710e593"
# Failed qualification archive. A historical binding never grants gate credit.
RC13_COMMIT = "f57a36cc15bc15c604267685e5ee5c15dfbd0603"
RC13_RUNTIME_SHA256 = "f6ca21b31de9905a65ad7ba48b4f3beedeb300a19d86a3424751474ce7994462"
RC12_COMMIT = "08935e5118e73eed58fedba7ead2b222895d0c62"
RC12_RUNTIME_SHA256 = "304950f6747b33e0a0f988e85e9f7abf8762a32f26483cc7f729266ea6ab87ae"
RC11_COMMIT = "0af99477aa6f5ac4d3c9b7c81412e59c70d892ae"
RC11_RUNTIME_SHA256 = "a4952a74b75b4d82ff8fb1d6471a4923f93505127a08312b258d768a01b1cede"
RC10_COMMIT = "4b18af7caac9975563cf6ab84566b8ef85ec42b9"
RC10_RUNTIME_SHA256 = "bcb3436be94fa765e33dd6ce63310b918968871d399c684700c911f193589681"
RC9_COMMIT = "430bb4ce51f4541e8ce15bb9556d540103385b74"
RC9_RUNTIME_SHA256 = "2b21f4a48d8d2d7328773d2b7bcd5a95f6e985e97ccd4cf8506890b676eb6c83"
# Reviewed exact predecessors for candidate-specific workshop installation,
# profiling and public re-verification. A new candidate requires a new binding.
PREDECESSOR_RUNTIME = {"0.9.0-rc.10": RC9_RUNTIME_SHA256, "0.9.0-rc.11": RC10_RUNTIME_SHA256,
                       "0.9.0-rc.12": RC11_RUNTIME_SHA256, "0.9.0-rc.13": RC12_RUNTIME_SHA256,
                       "0.9.0-rc.14": RC13_RUNTIME_SHA256, "0.9.0-rc.15": RC14_RUNTIME_SHA256,
                       "0.9.0-rc.16": RC15_RUNTIME_SHA256, "0.9.0-rc.17": RC16_RUNTIME_SHA256,
                       "0.9.0-rc.18": RC17_RUNTIME_SHA256, "0.9.0-rc.19": RC18_RUNTIME_SHA256,
                       "0.9.0-rc.20": RC19_RUNTIME_SHA256, "0.9.0-rc.21": RC20_RUNTIME_SHA256, "0.9.0-rc.22": RC21_RUNTIME_SHA256}
# These reviewed producers use the RC10 source layout and schema-four verification.
RC10_LAYOUT = frozenset(("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12", "0.9.0-rc.13"))
MANAGED_UPGRADES = (("0.9.0-rc.4",RC4_COMMIT), ("0.9.0-rc.15",RC15_COMMIT),
                    ("0.9.0-rc.16",RC16_COMMIT), ("0.9.0-rc.17",RC17_COMMIT),
                    ("0.9.0-rc.18",RC18_COMMIT), ("0.9.0-rc.19",RC19_COMMIT), ("0.9.0-rc.20",RC20_COMMIT), ("0.9.0-rc.21",RC21_COMMIT))
WORKSHOP_PREDECESSORS = {
    "0.9.0-rc.21": ("0.9.0-rc.20", RC20_COMMIT),
    "0.9.0-rc.22": ("0.9.0-rc.21", RC21_COMMIT),
    "0.9.0-rc.20": ("0.9.0-rc.19", RC19_COMMIT),
    "0.9.0-rc.19": ("0.9.0-rc.18", RC18_COMMIT),
    "0.9.0-rc.18": ("0.9.0-rc.17", RC17_COMMIT),
    "0.9.0-rc.17": ("0.9.0-rc.16", RC16_COMMIT),
    "0.9.0-rc.16": ("0.9.0-rc.15", RC15_COMMIT),
    "0.9.0-rc.15": ("0.9.0-rc.14", RC14_COMMIT),
    "0.9.0-rc.14": ("0.9.0-rc.13", RC13_COMMIT),
    "0.9.0-rc.13": ("0.9.0-rc.12", RC12_COMMIT),
    "0.9.0-rc.12": ("0.9.0-rc.11", RC11_COMMIT),
    "0.9.0-rc.8": ("0.9.0-rc.7", RC7_COMMIT),
    "0.9.0-rc.9": ("0.9.0-rc.8", RC8_COMMIT),
    "0.9.0-rc.10": ("0.9.0-rc.9", RC9_COMMIT),
    "0.9.0-rc.11": ("0.9.0-rc.10", RC10_COMMIT),
}


def workshop_predecessor(version):
    previous = WORKSHOP_PREDECESSORS.get(version)
    # Compare the two mutable lookup tables with independent release pins.
    pins = {"0.9.0-rc.14": ("0.9.0-rc.13", RC13_COMMIT, RC13_RUNTIME_SHA256),
            "0.9.0-rc.15": ("0.9.0-rc.14", RC14_COMMIT, RC14_RUNTIME_SHA256),
            "0.9.0-rc.16": ("0.9.0-rc.15", RC15_COMMIT, RC15_RUNTIME_SHA256),
            "0.9.0-rc.17": ("0.9.0-rc.16", RC16_COMMIT, RC16_RUNTIME_SHA256),
            "0.9.0-rc.18": ("0.9.0-rc.17", RC17_COMMIT, RC17_RUNTIME_SHA256),
            "0.9.0-rc.19": ("0.9.0-rc.18", RC18_COMMIT, RC18_RUNTIME_SHA256),
            "0.9.0-rc.20": ("0.9.0-rc.19", RC19_COMMIT, RC19_RUNTIME_SHA256),
            "0.9.0-rc.21": ("0.9.0-rc.20", RC20_COMMIT, RC20_RUNTIME_SHA256),
            "0.9.0-rc.22": ("0.9.0-rc.21", RC21_COMMIT, RC21_RUNTIME_SHA256)}
    if version in pins:
        old, commit, digest = pins[version]
        if previous != (old, commit) or PREDECESSOR_RUNTIME.get(version) != digest:
            raise ValueError("Candidate %s lacks its reviewed previous archive binding" % version)
    numbered = re.fullmatch(r"0\.9\.0-rc\.(\d+)", version)
    if numbered and int(numbered.group(1)) >= 8 and previous is None:
        raise ValueError("Candidate %s has no reviewed previous-version source" % version)
    return previous



def workshop_followup(version):
    return text_transcripts(version) and version != "0.9.0-rc.7"


def baseline_commit(version):
    previous = workshop_predecessor(version)
    return previous[1] if previous else RC7_COMMIT if workshop_followup(version) else RC4_COMMIT


def expanded(version):
    match = re.fullmatch(r"([0-9]+)\.([0-9]+)\.([0-9]+)(?:-([A-Za-z0-9.-]+))?", version)
    if match is None:
        raise ValueError("Unsupported release version in validation lane policy")
    numbers = tuple(int(item) for item in match.groups()[:3])
    if numbers < (0, 9, 0):
        return False
    if numbers == (0, 9, 0) and match.group(4) in tuple("rc.%d" % n for n in range(1, 5)):
        return False
    return True



def text_transcripts(version):
    """RC7 and later require actual text evidence, not screenshots."""
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-rc\.(\d+))?", version)
    if not match:
        return False
    release = tuple(map(int, match.groups()[:3]))
    return release > (0, 9, 0) or release == (0, 9, 0) and (match[4] is None or int(match[4]) >= 7)


def required_python(version):
    """Series -> exact pinned patch for RC5; historical series remain intact."""
    return dict(RC5_PYTHON) if expanded(version) else {series: series for series in LEGACY_SERIES}


def preview_lane(version):
    return dict(PREVIEW) if expanded(version) else None


def python_matrix(version):
    rows = [{"python": series, "version": patch, "reported": patch, "preview": False}
            for series, patch in required_python(version).items()]
    preview = preview_lane(version)
    if preview:
        rows.append(preview)
    return {"include": rows}


def linux_images(version):
    return dict(LINUX_IMAGES if expanded(version) else LEGACY_LINUX)


def baseline_reference(version):
    previous = workshop_predecessor(version)
    return "v" + previous[0] if previous else "v0.9.0-rc.7" if workshop_followup(version) else RC4_BASELINE if expanded(version) else "v0.9.0-rc.3"


def require_interpreter(version, series, observed, require):
    preview = preview_lane(version)
    if preview and series == preview["python"]:
        require(observed == preview["reported"], "Experimental preview interpreter does not match its pinned build")
        return
    required = required_python(version)
    require(series in required, "Unexpected stable interpreter series")
    if expanded(version):
        require(observed == required[series], "Stable interpreter does not match the reviewed exact patch: " + series)
    else:
        require(isinstance(observed, str) and observed.startswith(series + "."),
                "Historical interpreter series does not match: " + series)


def require_preview_status(version, status, commit, require):
    selected = preview_lane(version)
    if selected is None:
        return
    require(isinstance(status, dict) and status.get("commit") == commit and
            status.get("series") == selected["python"] and status.get("requested") == selected["version"]
            and status.get("experimental") is True,
            "Missing, stale or wrong experimental preview attempt")
    require(status.get("status") == "passed" and status.get("setup_outcome") == "success",
            "Experimental preview did not pass; an explicit reviewed disposition is required before publication")


def current_version(root):
    from source_metadata import runtime_declarations
    return runtime_declarations(root / "run.py")["VERSION"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--version", help="Read policy for this exact release without loading a runtime")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--github-output", type=Path)
    mode.add_argument("--list-interpreters", action="store_true")
    mode.add_argument("--list-linux", action="store_true")
    mode.add_argument("--image", choices=tuple(LINUX_IMAGES))
    mode.add_argument("--baseline", action="store_true")
    mode.add_argument("--workshop-predecessor", action="store_true", help="Print the reviewed prior candidate version, if applicable")
    mode.add_argument("--expanded", action="store_true", help="Print whether complete current qualification is required")
    mode.add_argument("--text-transcripts", action="store_true", help="Require the complete text-only acceptance matrix")
    args = parser.parse_args(argv)
    if args.image:
        print(LINUX_IMAGES[args.image])
        return 0
    version = args.version or current_version(args.root)
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as output:
            output.write("python=" + json.dumps(python_matrix(version), separators=(",", ":")) + "\n")
            output.write("linux=" + json.dumps(list(linux_images(version)), separators=(",", ":")) + "\n")
            output.write("delivery_python=" + required_python(version)["3.12"] + "\n")
    elif args.list_interpreters:
        print("\n".join(row["python"] for row in python_matrix(version)["include"]))
    elif args.list_linux:
        print("\n".join(linux_images(version)))
    elif args.expanded:
        print("true" if expanded(version) else "false")
    elif args.text_transcripts:
        print("true" if text_transcripts(version) else "false")
    elif args.workshop_predecessor:
        previous = workshop_predecessor(version)
        print(previous[0] if previous else "")
    else:
        print(baseline_reference(version))
    return 0


if __name__ == "__main__":
    sys.exit(main())
