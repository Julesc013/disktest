#!/usr/bin/env python3
"""Publish only an independently checked alsblk build on its dedicated branch."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
REPO = "Julesc013/disktest"
TAG = "alsblk-v2.2.0"
TITLE = "Adaptive LSBLK 2.2.0"
MARKER = "Release alsblk 2.2.0"
RECEIPT = "docs/alsblk/validation-2.2.0.json"
NAMES = ("alsblk.py", "alsblk-setup-v2.2.0.zip")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def api(path, method="GET", fields=None, download=False, pages=False):
    cmd = ["gh", "api", "--method", method, "repos/" + REPO + "/" + path]
    if download:
        cmd += ["-H", "Accept: application/octet-stream"]
    if pages:
        cmd += ["--paginate", "--slurp"]
    if fields is not None:
        cmd += ["--input", "-"]
    data = subprocess.check_output(cmd, input=json.dumps(fields).encode() if fields else None)
    return data if download else json.loads(data)


def validate(sha, parent, receipt, files):
    require(receipt["candidate"] == parent and receipt["tag"] == TAG, "wrong qualification input")
    require(set(files) == set(NAMES), "wrong product assets")
    hashes = {n: hashlib.sha256(data).hexdigest() for n, data in files.items()}
    require(hashes == receipt["sha256"], "downloads differ from reviewed assets")
    reviewers = receipt["reviews"]
    require({r["scope"] for r in reviewers} == {"runtime", "delivery"} and
            len({r["id"] for r in reviewers}) >= 2, "two distinct review scopes required")
    for review in reviewers:
        require(review["independent"] is True and review["approved"] is True and review["id"]
                and review["source_commit"] == parent and review["checks"], "unconfirmed review")
    run = api("actions/runs/" + str(int(receipt["run"])))
    require(run["head_sha"] == parent and run["head_branch"] == "alsblk" and
            run["path"] == ".github/workflows/alsblk.yml" and run["event"] == "push" and
            run["conclusion"] == "success", "candidate qualification failed or mismatched")
    jobs = api("actions/runs/%s/jobs" % run["id"])["jobs"]
    passed = {j["name"] for j in jobs if j["conclusion"] == "success"}
    require({"compatibility (3.8)", "compatibility (3.13)", "delivery", "shell_trial"} <= passed,
            "missing candidate jobs")
    require(sha != parent, "release marker must follow the reviewed commit")
    return hashes


def check_remote(sha):
    require(api("git/ref/heads/alsblk")["object"]["sha"] == sha, "branch moved")
    latest = api("releases/latest")
    require((latest["id"], latest["tag_name"]) == (468526072, "v0.8.5"), "latest moved")
    tags = api("git/matching-refs/tags/" + TAG)
    require(not any(t["ref"] == "refs/tags/" + TAG for t in tags), "tag already exists")


def verify_assets(release, files, complete):
    seen = set()
    for asset in release["assets"]:
        name = asset["name"]
        require(name in files and name not in seen and asset["state"] == "uploaded",
                "foreign, duplicate or incomplete asset")
        data = api("releases/assets/" + str(asset["id"]), download=True)
        require(files[name] == data, "remote bytes differ for " + name)
        seen.add(name)
    require(not complete or seen == set(files), "missing asset")
    return seen


def publish(sha, files, body, directory):
    check_remote(sha)
    releases = [r for page in api("releases?per_page=100", pages=True)
                for r in page if r["tag_name"] == TAG]
    require(len(releases) <= 1, "ambiguous release")
    meta = dict(tag_name=TAG, target_commitish=sha, name=TITLE, body=body,
                draft=True, prerelease=False)
    draft = releases[0] if releases else api("releases", "POST", dict(meta, make_latest="false"))
    require(all(draft[k] == v for k, v in meta.items()), "existing release or unrelated draft")
    path = "releases/" + str(draft["id"])
    seen = verify_assets(draft, files, False)
    for name in NAMES:
        if name in seen:
            continue
        subprocess.run(["gh", "api", "--method", "POST",
                        "https://uploads.github.com/repos/" + REPO + "/" + path + "/assets?name=" + name,
                        "-H", "Content-Type: application/octet-stream", "--silent",
                        "--input", str(directory / name)], check=True)
    staged = api(path)
    require(all(staged[k] == v for k, v in meta.items()), "draft metadata changed")
    verify_assets(staged, files, True)
    check_remote(sha)
    api(path, "PATCH", dict(draft=False, make_latest="false"))
    released = api("releases/tags/" + TAG)
    require(released["id"] == draft["id"] and not released["draft"] and not released["prerelease"]
            and released["body"] == body and released["name"] == TITLE, "wrong release")
    require(api("git/ref/tags/" + TAG)["object"]["sha"] == sha, "tag mismatch")
    latest = api("releases/latest")
    require((latest["id"], latest["tag_name"]) == (468526072, "v0.8.5"), "latest changed")
    verify_assets(released, files, True)
    print(released["html_url"])


def main():
    env = os.environ
    require(env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_REF"] == "refs/heads/alsblk"
            and env["GITHUB_EVENT_NAME"] == "push", "wrong repository, event or branch")
    sha = env["GITHUB_SHA"]
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text())
    require(re.fullmatch("[0-9a-f]{40}", sha) and sha == event["after"] == git("rev-parse", "HEAD")
            and event["head_commit"]["message"] == MARKER == git("log", "-1", "--format=%B")
            and not event["forced"] and not git("status", "--porcelain"), "unmarked or dirty build")
    parent = git("rev-parse", "HEAD^")
    require(parent == event["before"] and git("diff", "--name-only", parent, sha) == RECEIPT,
            "marker may change only the validation receipt")
    receipt = json.loads((ROOT / RECEIPT).read_text())
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)
        subprocess.run([sys.executable, "-IBS", str(ROOT / "tools/alsblk/build.py"),
                        tmp, "--tag", TAG], check=True)
        files = {p.name: p.read_bytes() for p in dest.iterdir()}
        hashes = validate(sha, parent, receipt, files)
        body = (ROOT / "docs/alsblk/RELEASE.md").read_text().strip()
        require(body and not body.startswith("#"), "invalid release notes")
        body += "\n\n## SHA-256\n\n```text\n" + "".join(hashes[n] + "  " + n + "\n" for n in NAMES)
        body += "```\n\n[Verification record](https://github.com/" + REPO + "/blob/" + sha + "/" + RECEIPT + ")"
        publish(sha, files, body, dest)


if __name__ == "__main__":
    main()
