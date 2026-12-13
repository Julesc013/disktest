"""Shared publication fixtures. Test cases own the expected outcomes."""
import copy
import json
from pathlib import Path
import sys
from support.paths import ROOT
sys.path.insert(0, str(ROOT / "tools"))
import publish_release as publication


REPOSITORY = "FixtureOwner/FixtureRepo"

COMMIT = "a" * 40

def synthetic_local(directory):
    directory = Path(directory)
    notes = directory / "notes.md"
    notes.write_text("# Synthetic release notes\n\nNo real publication.\n")
    files = {}
    for name, label in (("DiskTest-0.8.3-python.zip", "DiskTest 0.8.3 (python)"),
                        ("VALIDATION.json", "Software validation receipts"),
                        ("SHA256SUMS", "SHA-256 checksums")):
        path = directory / name
        path.write_bytes(("SYNTHETIC PUBLICATION FIXTURE " + name).encode())
        files[name] = publication.file_info(path, label)
    return {"version": "0.8.3", "tag": "v0.8.3", "commit": COMMIT,
            "title": "DiskTest 0.8.3", "notes": publication.file_info(notes),
            "body": notes.read_text(), "root": str(directory), "files": files}

class FakeCurrentGitHub:
    def __init__(self, local):
        self.local = local
        self.events = []
        self.main = COMMIT
        self.tag = None
        self.release = None
        self.latest = {"id": 82, "tag_name": "v0.8.2"}
        self.permission = True
        self.probe_error = None
        self.errors = {}
        self.downloads = {}
        self.after_command = None

    def seed(self, draft, names=()):
        self.tag = self.local["commit"]
        self.release = {"id": 83, "tag_name": self.local["tag"], "name": self.local["title"],
                        "target_commitish": self.local["commit"], "body": self.local["body"],
                        "draft": draft, "prerelease": False, "assets": [],
                        "html_url": "https://example.invalid/releases/v0.8.3"}
        for name in names:
            self.add_asset(name)

    def add_asset(self, name):
        if any(asset["name"] == name for asset in self.release["assets"]):
            raise AssertionError("Existing assets must never be replaced")
        info = self.local["files"][name]
        identifier = len(self.downloads) + 1
        self.downloads[identifier] = Path(info["path"]).read_bytes()
        self.release["assets"].append({"id": identifier, "name": name, "label": info["label"],
                                        "state": "uploaded", "size": info["bytes"],
                                        "digest": "sha256:" + info["sha256"]})

    def api(self, endpoint, missing_ok=False):
        self.events.append(("api", endpoint))
        if endpoint in self.errors:
            raise publication.PublicationError(self.errors[endpoint])
        prefix = "repos/" + REPOSITORY
        if endpoint == prefix:
            result = {"full_name": REPOSITORY}
            if self.permission is not None:
                result["permissions"] = {"push": self.permission}
        elif endpoint == prefix + "/git/ref/heads/main":
            result = {"ref": "refs/heads/main", "object": {"type": "commit", "sha": self.main}}
        elif endpoint == prefix + "/git/ref/tags/" + self.local["tag"]:
            result = ({"ref": "refs/tags/" + self.local["tag"],
                       "object": {"type": "commit", "sha": self.tag}} if self.tag else None)
        elif endpoint == prefix + "/releases/latest":
            result = self.latest
        elif endpoint == prefix + "/releases/tags/" + self.local["tag"]:
            # Faithful to the documented endpoint: a draft is not a published release.
            result = self.release if self.release and not self.release["draft"] else None
        elif endpoint == prefix + "/releases?per_page=100&page=1":
            result = [self.release] if self.release else []
        elif endpoint == prefix + "/releases/83":
            result = self.release
        else:
            raise AssertionError("Unexpected API endpoint: " + endpoint)
        if result is None and not missing_ok:
            raise publication.PublicationError("Synthetic required object HTTP 404")
        return copy.deepcopy(result)

    def command(self, arguments, missing_ok=False):
        arguments = list(arguments)
        if arguments[:2] == ["api", "graphql"]:
            self.events.append(("graphql", arguments))
            if not {"owner=FixtureOwner", "name=FixtureRepo", "tagName=" + self.local["tag"]}.issubset(arguments):
                raise AssertionError("Draft lookup must use exact repository/tag variables")
            row = ({"databaseId": self.release["id"], "tagName": self.release["tag_name"],
                    "isDraft": self.release["draft"]} if self.release else None)
            return json.dumps({"data": {"repository": {"release": row}}}).encode()
        if arguments[:4] == ["api", "--method", "POST", "repos/" + REPOSITORY + "/releases/generate-notes"]:
            self.events.append(("probe", arguments))
            if "tag_name=" + self.local["tag"] not in arguments or "target_commitish=" + COMMIT not in arguments:
                raise AssertionError("Authorization probe must use the intended release")
            if self.probe_error:
                raise publication.PublicationError(self.probe_error)
            return b'{"name": "Synthetic generated notes", "body": "Not saved"}'
        self.events.append(("command", arguments))
        if arguments[:3] == ["api", "--method", "POST"]:
            if self.tag is not None:
                raise publication.PublicationError("Synthetic HTTP 422 existing ref")
            if "ref=refs/tags/" + self.local["tag"] not in arguments or "sha=" + COMMIT not in arguments:
                raise AssertionError("Tag creation must bind the exact reference and commit")
            self.tag = COMMIT
        elif arguments[:2] == ["release", "create"]:
            if self.release or self.tag != COMMIT:
                raise AssertionError("Draft needs an existing exact tag and absent release")
            self.seed(True)
        elif arguments[:2] == ["release", "upload"]:
            if not self.release or not self.release["draft"]:
                raise AssertionError("Uploads must occur only while draft")
            path, label = arguments[3].split("#", 1)
            name = Path(path).name
            if label != self.local["files"][name]["label"]:
                raise AssertionError("Incorrect upload label")
            self.add_asset(name)
        elif arguments[:2] == ["release", "edit"]:
            if not self.release or not self.release["draft"] or len(self.release["assets"]) != 3:
                raise AssertionError("Only a complete draft can publish")
            self.release["draft"] = False
            self.latest = {"id": self.release["id"], "tag_name": self.release["tag_name"]}
        else:
            raise AssertionError("Unexpected mutation command: " + repr(arguments))
        if self.after_command:
            self.after_command(arguments)
        return b"synthetic command result\n"

    def asset_bytes(self, repository, identifier):
        self.events.append(("download", identifier))
        return self.downloads[identifier]

    @property
    def commands(self):
        return [value for kind, value in self.events if kind == "command"]
