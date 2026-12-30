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
    current = check.preserved_candidates(None,"unused",Path.cwd(),"0.9.0-rc.15")
    assert current == dict(paths, preserved_rc14="docs/0.9.0/rc14/receipts/rc14-public-baseline.json")
    from validation_lanes import RC14_COMMIT, workshop_predecessor
    prior = json.loads(Path(current["preserved_rc14"]).read_text())
    assert prior["commit"] == RC14_COMMIT and len(prior["assets"]) == 7
    assert workshop_predecessor("0.9.0-rc.15") == ("0.9.0-rc.14", RC14_COMMIT)
    upcoming = check.preserved_candidates(None,"unused",Path.cwd(),"0.9.0-rc.16")
    assert upcoming == dict(current, preserved_rc15="docs/0.9.0/rc14/receipts/rc15-public-baseline.json")
    from validation_lanes import RC15_COMMIT
    previous = json.loads(Path(upcoming["preserved_rc15"]).read_text())
    assert previous["commit"] == RC15_COMMIT and len(previous["assets"]) == 7
    assert workshop_predecessor("0.9.0-rc.16") == ("0.9.0-rc.15", RC15_COMMIT)
    with patch.object(check,"verify_promotion",return_value="f"*40) as promotion, \
            patch.object(check,"verify_candidate_baseline",side_effect=lambda *args,**kw:args[-1]) as verify:
        latest = check.preserved_candidates(None,"unused",Path.cwd(),"0.9.0-rc.17","a"*40)
        promotion.assert_called_once_with(None,"unused",Path.cwd(),"a"*40)
        assert len(verify.call_args_list)==10
        assert all(call[1]==dict(promoted=("f"*40,"a"*40)) for call in verify.call_args_list)
    assert latest == dict(upcoming, preserved_rc16="docs/0.9.0/rc14/receipts/rc16-public-baseline.json")
    from validation_lanes import RC16_COMMIT
    published = json.loads(Path(latest["preserved_rc16"]).read_text())
    assert published["commit"] == RC16_COMMIT and len(published["assets"]) == 7
    assert workshop_predecessor("0.9.0-rc.17") == ("0.9.0-rc.16", RC16_COMMIT)
    from validation_lanes import RC17_COMMIT
    with patch.object(check, "verify_promotion", return_value="f"*40), patch.object(check,"verify_candidate_baseline",side_effect=lambda *args,**kw:args[-1]) as verify:
        next_release = check.preserved_candidates(None,"unused",Path.cwd(),"0.9.0-rc.18","a"*40)
        assert next_release == dict(latest, preserved_rc17="docs/0.9.0/rc14/receipts/rc17-public-baseline.json")
        assert len(verify.call_args_list)==11 and verify.call_args[1]==dict(promoted=("f"*40,"a"*40))
    previous = json.loads(Path(next_release["preserved_rc17"]).read_text())
    assert previous["main_commit"] == previous["commit"] == RC17_COMMIT
    assert previous["release_branch"] != RC17_COMMIT and len(previous["assets"]) == 7
    assert workshop_predecessor("0.9.0-rc.18") == ("0.9.0-rc.17", RC17_COMMIT)
    from validation_lanes import RC18_COMMIT
    with patch.object(check,"verify_promotion",return_value="f"*40), patch.object(check,"verify_candidate_baseline",side_effect=lambda *args,**kw:args[-1]) as verify:
        upcoming = check.preserved_candidates(None,"unused",Path.cwd(),"0.9.0-rc.19","a"*40)
        assert upcoming == dict(next_release, preserved_rc18="docs/0.9.0/rc14/receipts/rc18-public-baseline.json")
        assert len(verify.call_args_list)==12 and verify.call_args[1]==dict(promoted=("f"*40,"a"*40))
    previous = json.loads(Path(upcoming["preserved_rc18"]).read_text())
    assert previous["main_commit"] == previous["commit"] == RC18_COMMIT
    assert previous["release_branch"] is None and len(previous["assets"]) == 7
    assert workshop_predecessor("0.9.0-rc.19") == ("0.9.0-rc.18", RC18_COMMIT)
    from validation_lanes import RC19_COMMIT
    with patch.object(check,"verify_promotion",return_value="f"*40), patch.object(check,"verify_candidate_baseline",side_effect=lambda *args,**kw:args[-1]) as verify:
        selected = check.preserved_candidates(None,"unused",Path.cwd(),"0.9.0-rc.20","a"*40)
        assert selected == dict(upcoming, preserved_rc19="docs/0.9.0/rc14/receipts/rc19-public-baseline.json")
        assert len(verify.call_args_list)==13 and verify.call_args[1]==dict(promoted=("f"*40,"a"*40))
    previous = json.loads(Path(selected["preserved_rc19"]).read_text())
    assert previous["main_commit"] == previous["commit"] == RC19_COMMIT
    assert previous["release_branch"] is None and len(previous["assets"]) == 7
    assert workshop_predecessor("0.9.0-rc.20") == ("0.9.0-rc.19", RC19_COMMIT)
    from validation_lanes import RC20_COMMIT
    with patch.object(check,"verify_promotion",return_value="f"*40), patch.object(check,"verify_candidate_baseline",side_effect=lambda *args,**kw:args[-1]):
        hotfix = check.preserved_candidates(None,"unused",Path.cwd(),"0.9.0-rc.21","a"*40)
        assert hotfix == dict(selected, preserved_rc20="docs/0.9.0/rc14/receipts/rc20-public-baseline.json")
    assert json.loads(Path(hotfix["preserved_rc20"]).read_text())["commit"] == RC20_COMMIT
    assert workshop_predecessor("0.9.0-rc.21") == ("0.9.0-rc.20", RC20_COMMIT)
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
    # Both direct-to-main releases must be ancestors of the promotion.
    for prior,expected in ((upcoming["preserved_rc18"],RC18_COMMIT),(selected["preserved_rc19"],RC19_COMMIT)):
        previous = json.loads(Path(prior).read_text())
        snapshot = dict(previous,body_sha256=hashlib.sha256(b"example").hexdigest())
        (Path(folder)/"snapshot").write_text(json.dumps(snapshot))
        target = tag = expected
        for ancestor in (expected, "f"*40):
            with patch.object(check,"git",return_value=ancestor.encode()):
                try: check.verify_candidate_baseline(Recorded(),"org/repo",Path(folder),"snapshot",promoted=("f"*40,expected))
                except check.PublicationError:
                    assert ancestor != expected
                else:
                    assert ancestor == expected
"""
        p = subprocess.run([sys.executable, "-IB", "-c", script], cwd=ROOT, capture_output=True)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_publisher_checks_history_before_mutations_before_exposure_and_after_publication(self):
        script = r"""
import sys
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0,"tools")
import publish_release as publish
import verify_published_release as verify
version = "0.9.0-rc.21"
local = dict(version=version, tag="v"+version, prerelease=True, make_latest=False, files={},
             title="fictional", notes={"path":"unused"}, commit="0"*40, root=str(Path.cwd()))
for changed in (0,1,2,None):
    client = Mock()
    trace = []
    def previous(*args):
        trace.append("history")
        if trace.count("history") == (0 if changed is None else changed+1):
            raise publish.PublicationError("prior metadata mismatch")
        return {"preserved_rc13": "consistent"}
    def command(args):
        trace.append(args[1])
    client.command.side_effect = command
    def remote(*args):
        state = "published" if "edit" in trace else "draft" if "create" in trace else "absent"
        return dict(state=state, tag_exists=False, missing_assets=[], release_id=1)
    with patch.object(verify,"preserved_candidates",side_effect=previous), \
            patch.object(publish,"check_readiness",return_value={}), \
            patch.object(publish,"unchanged_local"), patch.object(publish,"verify_release_access"), \
            patch.object(publish,"latest_release"), patch.object(publish,"remote_release",remote), \
            patch.object(publish,"tag_commit",return_value=local["commit"]), patch.object(publish,"current_branch"):
        try:
            publish.publish_preflighted("example/local",local,"main",True,client)
        except publish.PublicationError as exc:
            assert changed is not None and str(exc) == "prior metadata mismatch", (trace,exc)
        else:
            assert changed is None, trace
    expected = ["history","--method","create","history","edit","history"]
    assert trace == expected[:{0:1,1:4,2:6,None:6}[changed]], trace
"""
        p = subprocess.run([sys.executable, "-IB", "-c", script], cwd=ROOT, capture_output=True)
        self.assertEqual(p.returncode, 0, p.stderr)
