"""W14-08. A reviewed candidate on main must never advance stable or older assets."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]


class CandidatePromotion(unittest.TestCase):
    def test_branch_gate_archives_and_stable_identity(self):
        program=r"""
import copy,json,sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,'tools')
import publish_release as publish
import verify_published_release as verify
from publish_historical import PublicationError
version = '0.9.0-rc.23'
old = '0.9.0-rc.16'
assert publish.release_branch('0.9.0-rc.17')=='main'
assert publish.release_branch('0.9.0-rc.18')=='main'
assert publish.release_branch(version)=='main'
assert publish.release_branch('0.9.0')=='main'
assert publish.release_branch(old)=='release/disktest-'+old
for value,branch,release,latest in ((version,'dev',True,False),(version,'release/disktest-'+version,True,False),
        (version,'main',False,True),(version,'main',True,True),(old,'main',True,False),('0.9.0','main',True,False)):
    local=dict(version=value,tag='v'+value,prerelease=release,make_latest=latest)
    try: publish.publish_preflighted('org/repo',local,branch)
    except PublicationError:pass
    else:raise AssertionError((value,branch))
base=json.loads(Path('docs/0.9.0/rc14/receipts/stable-0.8.5.json').read_text())
head='a'*40
prior=base['main_at_rc17']
def fails(call):
    try:call()
    except PublicationError:return
    raise AssertionError('identity change accepted')
class Recorded:
    def api(self,url,**kw):
        if url.endswith('/branches/main'):return {'commit':{'sha':main}}
        if url.endswith('/releases/latest'):return latest
        if url.endswith('/git/ref/tags/v0.8.5'):return {'ref':'refs/tags/v0.8.5','object':{'type':'commit','sha':target}}
        raise AssertionError(url)
def inspect():
    return verify.verify_promotion(Recorded(),'org/repo',Path.cwd(),head)
main=head
target=base['target_commitish']
latest=copy.deepcopy(base)
def git(root,*actual):
    assert actual==('merge-base',prior,head),actual
    return ancestor.encode()
with patch.object(verify,'git',git):
    ancestor=prior
    assert inspect()==prior
    latest['assets'].reverse()
    assert inspect()==prior
    for key,bad in [('tag_name','v0.9.0-rc.23'),('draft',True),('prerelease',True),('id',0),('target_commitish',head)]:
        with patch.dict(latest,{key:bad}):fails(inspect)
    for field,value in [('name','changed'),('size',10),('id',0),('state','new'),('digest','sha256:'+'0'*64)]:
        with patch.dict(latest['assets'][0],{field:value}):fails(inspect)
    main=prior
    fails(inspect)
    main=head
    ancestor='0'*40
    fails(inspect)
    ancestor=prior
    target=head
    fails(inspect)
"""
        result=subprocess.run([sys.executable,"-IB","-c",program],capture_output=True,cwd=ROOT)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_only_the_candidate_path_handles_an_explicit_promotion(self):
        directory=ROOT/".github/workflows"
        if not directory.is_dir():
            # Packaging checks operate on the reviewed source checkout.
            return
        candidate=(directory/"candidate.yml").read_text()
        stable=(directory/"release.yml").read_text()
        old=(directory/"historical.yml").read_text()
        marker="startsWith(github.event.head_commit.message, 'Publish DiskTest prerelease ')"
        self.assertIn("branches: [main]",candidate)
        self.assertIn("github.ref == 'refs/heads/main'",candidate)
        self.assertIn(marker,candidate)
        self.assertIn("--prerelease --publish",candidate)
        self.assertIn("!"+marker,stable)
        self.assertIn("!"+marker,old)
        self.assertIn("!"+marker.replace("event.head_commit","event.workflow_run.head_commit"),old)
