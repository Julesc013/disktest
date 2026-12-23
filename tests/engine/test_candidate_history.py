"""W14-07/08. Previous public candidates are independent of the RC14 layout."""
from pathlib import Path
import subprocess
import sys
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[2]


class HistoricalCandidates(TestCase):
    def test_rc14_must_check_every_retained_baseline_including_the_prior_branch_target(self):
        # Isolate the release tool imports from the authored application.
        script = r"""
import hashlib,json,sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
sys.path.insert(0,"tools")
import verify_published_release as check
from validation_lanes import RC13_COMMIT
with patch.object(check,"verify_candidate_baseline",side_effect=lambda *args:args[-1]):
    paths = check.preserved_candidates(None,"unused",Path.cwd(),"0.9.0-rc.14")
    assert paths == {"preserved_rc%d"%n:"docs/0.9.0/rc%d/receipts/rc%d-public-baseline.json"%(n+1,n)
                     for n in range(7,14)}, paths
    assert all(Path(p).is_file() for p in paths.values())
    old = check.preserved_candidates(None,"unused",Path.cwd(),"0.9.0-rc.13")
    assert len(old)==6 and "preserved_rc13" not in old
baseline = json.loads(Path(paths["preserved_rc13"]).read_text())
assert baseline["commit"] == RC13_COMMIT and baseline["tag"]=="v0.9.0-rc.13"
branch = "release/disktest-0.9.0-rc.13"
assert baseline["target_commitish"]==branch and len(baseline["assets"])==6
class Recorded:
    def api(self, url, **_):
        if "/releases/tags/" in url:
            return dict(snapshot, id=snapshot["release_id"], name=snapshot["title"], body="example",
                        tag_name=snapshot["tag"], target_commitish=target)
        if "/git/ref/tags/" in url:
            return dict(ref="refs/tags/"+snapshot["tag"],object=dict(type="commit",sha=tag))
        if url.endswith("/branches/"+branch):
            return dict(commit=dict(sha=head))
        if url.endswith("/branches/main"):
            return dict(commit=dict(sha=snapshot["main_commit"]))
        if url.endswith("/releases/latest"):
            return dict(tag_name=snapshot["latest_stable"])
        raise AssertionError(url)
with TemporaryDirectory() as folder:
    snapshot = dict(baseline,body_sha256=hashlib.sha256(b"example").hexdigest())
    (Path(folder)/"snapshot").write_text(json.dumps(snapshot))
    for target, tag, head in ((branch,RC13_COMMIT,RC13_COMMIT),("other",RC13_COMMIT,RC13_COMMIT),
                              (branch,"0"*40,RC13_COMMIT),(branch,RC13_COMMIT,"0"*40)):
        try: check.verify_candidate_baseline(Recorded(),"org/repo",Path(folder),"snapshot")
        except check.PublicationError:
            assert (target,tag,head)!=(branch,RC13_COMMIT,RC13_COMMIT)
        else:
            assert (target,tag,head)==(branch,RC13_COMMIT,RC13_COMMIT)
"""
        p = subprocess.run([sys.executable, "-IB", "-c", script], cwd=ROOT, capture_output=True)
        self.assertEqual(p.returncode, 0, p.stderr)
