"""Offline positive and adverse publication controls. No GitHub calls."""
import copy
import hashlib
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("alsblk_publish", ROOT / "tools/alsblk/publish.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


class Publication(unittest.TestCase):
    def setUp(self):
        self.sha, self.parent = "1" * 40, "2" * 40
        self.files = dict(zip(p.NAMES, (b"program", b"archive")))
        self.hashes = {k: hashlib.sha256(v).hexdigest() for k, v in self.files.items()}
        self.receipt = dict(candidate=self.parent, tag=p.TAG, run=12, sha256=self.hashes,
                            reviews=[dict(scope=s, id=s, independent=True, approved=True,
                                          source_commit=self.parent, checks=["ok"])
                                     for s in ("runtime", "delivery")])
        self.data = {
            "actions/runs/12": dict(id=12, head_sha=self.parent, head_branch="alsblk", event="push",
                                    path=".github/workflows/alsblk.yml", conclusion="success"),
            "actions/runs/12/jobs": dict(jobs=[dict(name=n, conclusion="success")
                                               for n in ("compatibility (3.8)", "compatibility (3.13)", "delivery", "shell_trial")]),
            "git/ref/heads/alsblk": dict(object=dict(sha=self.sha)),
            "releases/latest": dict(id=468526072, tag_name="v0.8.5"),
            "git/matching-refs/tags/" + p.TAG: [],
            "git/ref/tags/" + p.TAG: dict(object=dict(sha=self.sha)),
            "releases?per_page=100": [[]],
        }
        self.writes = []
        self.draft = None
        self.uploads = []
        self.start_patch("api", self.api)
        run = patch.object(p.subprocess, "run", side_effect=self.upload)
        run.start()
        self.addCleanup(run.stop)

    def start_patch(self, name, fn):
        mock = patch.object(p, name, side_effect=fn)
        mock.start()
        self.addCleanup(mock.stop)

    def api(self, path, method="GET", fields=None, **kwargs):
        if method != "GET":
            self.assertEqual(fields["make_latest"], "false")
            self.writes.append((path, method))
            if method == "POST":
                self.draft = dict(fields, id=15, assets=[], html_url="local-test")
                self.data["releases/15"] = self.draft
                self.data["releases?per_page=100"] = [[self.draft]]
            else:
                self.assertEqual((path, method), ("releases/15", "PATCH"))
                self.assertFalse(fields["draft"])
                self.draft["draft"] = False
                self.data["releases/tags/" + p.TAG] = self.draft
            return self.draft
        return self.data[path]

    def upload(self, cmd, check):
        name = Path(cmd[-1]).name
        self.uploads.append(name)
        self.draft["assets"].append(dict(id=len(self.uploads), name=name, state="uploaded"))
        self.data["releases/assets/" + str(len(self.uploads))] = self.files[name]

    def submit(self):
        p.publish(self.sha, self.files, "body", Path("disposable"))

    def validate(self):
        return p.validate(self.sha, self.parent, self.receipt, self.files)

    def test_receipt_binds_review_source_assets_and_jobs(self):
        self.assertEqual(self.hashes, self.validate())
        good = copy.deepcopy(self.receipt)
        for key, value in (("sha256", {}), ("candidate", "different"), ("reviews", []),
                           ("tag", "v0.9.0")):
            self.receipt = dict(good, **{key: value})
            self.assertRaises(ValueError, self.validate)
        self.receipt = copy.deepcopy(good)
        self.receipt["reviews"][0]["approved"] = False
        self.assertRaises(ValueError, self.validate)
        self.receipt = good
        self.data["actions/runs/12/jobs"]["jobs"][0]["conclusion"] = "skipped"
        self.assertRaises(ValueError, self.validate)
        self.assertFalse(self.writes)

    def test_draft_readback_both_assets_and_duplicate_rejection(self):
        self.submit()
        self.assertEqual(self.uploads, list(p.NAMES))
        self.assertEqual(self.writes, [("releases", "POST"), ("releases/15", "PATCH")])
        self.assertRaises(ValueError, self.submit)
        self.assertEqual(len(self.writes), 2)

    def test_draft_recovery_and_wrong_bytes(self):
        self.submit()
        self.draft["draft"] = True
        self.draft["assets"].pop()
        self.uploads.pop()
        self.data["releases/assets/1"] = b"foreign"
        self.assertRaises(ValueError, self.submit)
        self.assertEqual(len(self.uploads), 1)
        self.data["releases/assets/1"] = self.files[p.NAMES[0]]
        self.submit()
        self.assertEqual(self.uploads, list(p.NAMES))
        self.assertEqual(len(self.writes), 3)

    def test_changed_branch_latest_or_existing_tag_stops_before_writing(self):
        for key, bad in (("git/ref/heads/alsblk", dict(object=dict(sha="other"))),
                         ("releases/latest", dict(id=1234, tag_name="later")),
                         ("git/matching-refs/tags/" + p.TAG, [dict(ref="refs/tags/" + p.TAG)])):
            with patch.dict(self.data, {key: bad}):
                self.assertRaises(ValueError, self.submit)
        self.assertFalse(self.writes)

    def test_wrong_branch(self):
        with patch.dict(p.os.environ, GITHUB_REPOSITORY=p.REPO, GITHUB_REF="refs/heads/main"):
            self.assertRaises(ValueError, p.main)
        self.assertFalse(self.writes)
