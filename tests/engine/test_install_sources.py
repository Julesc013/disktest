"""W14-07. Ask for the program or a release, never a separate checksum file."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("station_install",ROOT/"install.py")
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)
VERSION = setup.runtime_version((ROOT/"source/disktest/version.py").read_bytes())
TAG = "v"+VERSION
NAME = "DiskTest-"+VERSION
URL = "https://github.com/Julesc013/disktest/releases/download/"+TAG+"/"


def archive(entries,root=""):
    output = io.BytesIO()
    with zipfile.ZipFile(output,"w",zipfile.ZIP_DEFLATED) as stream:
        for name,data in entries.items():
            stream.writestr(root+name,data)
    return output.getvalue()


def contents():
    paths = [ROOT/p for p in ("install.py","run.py","tools/disktest_launcher.py",
                              "tools/inventory_custody.py","pyproject.toml")]
    paths += [p for p in (ROOT/"source/disktest").rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    return {p.relative_to(ROOT).as_posix():p.read_bytes() for p in paths}


def packaged(files):
    files = dict(files)
    records = [dict(path=k,sha256=setup.digest(v),bytes=len(v),mode="100644") for k,v in files.items()]
    files["RELEASE_MANIFEST.json"] = setup.json_bytes(dict(schema=1,version=VERSION,files=records,
                                                         runtime_sha256=setup.digest(files["run.py"])))
    files["SHA256SUMS"] = "".join(setup.digest(v)+"  "+k+"\n" for k,v in sorted(files.items())).encode()
    return archive(files,NAME+"-python/")


class InstallerSources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = contents()
        cls.upload = packaged(cls.files)
        cls.snapshot = archive(cls.files,"disktest-release-disktest-"+VERSION+"/")
        cls.portable = archive({"__main__.py":b"raise AssertionError", "disktest/version.py":cls.files["source/disktest/version.py"]})

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.prefix = self.home/"managed"
        self.package = self.home/"download with spaces.zip"
        self.package.write_bytes(self.upload)
        self.calls = []
        self.release = dict(tag_name=TAG,prerelease=True,draft=False,assets=[
            dict(name=n,size=len(v),browser_download_url=URL+n,state="uploaded",digest="sha256:"+setup.digest(v))
            for n,v in ((NAME+"-python.zip",self.upload),(NAME+".pyz",self.portable))])
        def get(req,timeout):
            self.calls.append(req.full_url)
            if req.full_url=="https://api.github.com/repos/Julesc013/disktest/releases/tags/"+TAG:
                return io.BytesIO(json.dumps(self.release).encode())
            self.assertEqual(req.full_url,URL+NAME+"-python.zip")
            return io.BytesIO(self.upload)
        fake = patch.object(setup.urllib.request,"urlopen",side_effect=get)
        fake.start()
        self.addCleanup(fake.stop)

    def invoke(self,*argv,fails=False):
        out,err = io.StringIO(),io.StringIO()
        args = [*(str(a) for a in argv),"--json","--prefix",str(self.prefix)]
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            code=setup.main(args)
        self.assertEqual(code,2 if fails else 0,(err.getvalue(),out.getvalue()[:160]))
        if fails:
            return err.getvalue()
        return json.loads(out.getvalue())

    def test_preserve_changed_old_release_but_never_take_a_shared_wrapper(self):
        old = dict(self.files)
        old["source/disktest/version.py"] = b'VERSION = "0.9.0-rc.15"\n'
        self.package.write_bytes(archive(old, "disktest-old/"))
        self.invoke("setup", self.package, "--apply")
        manifest = setup.Planner(self.prefix).load("disktest")
        previous = self.prefix / manifest["active_version_directory"]
        changed = previous / "source/disktest/version.py"
        changed.write_bytes(b'VERSION = "0.9.0-rc.16"\n')
        wrapper = self.prefix / "bin/disktest"
        original = wrapper.read_bytes()
        wrapper.write_bytes(b"local wrapper")
        self.package.write_bytes(self.upload)
        self.invoke("setup", self.package, "--apply", fails=True)
        self.assertEqual(wrapper.read_bytes(), b"local wrapper")
        wrapper.write_bytes(original)
        self.invoke("setup", self.package, "--apply")
        self.assertIn(b"rc.16", changed.read_bytes())
        status = setup.Planner(self.prefix).status("disktest")
        self.assertEqual(status["state"], "record-matches")
        self.assertEqual(status["version"], VERSION)
        self.assertIn("modified-preserved", {row["state"] for row in status["versions"]})
        self.invoke("cleanup", "--apply")
        self.assertIn(b"rc.16", changed.read_bytes())

    def test_complete_portable_is_a_local_installer_and_rejects_corruption(self):
        with zipfile.ZipFile(self.package) as stream:
            files = {name.split("/",1)[1]:stream.read(name) for name in stream.namelist()}
        pyz = {"__main__.py":files["run.py"]}
        pyz.update({name[7:]:data for name,data in files.items() if name.startswith("source/")})
        pyz.update({"station/"+name:files[name] for name in
                    ("install.py", "tools/disktest_launcher.py", "tools/inventory_custody.py",
                     "SHA256SUMS", "RELEASE_MANIFEST.json")})
        portable = self.home/"portable.pyz"
        portable.write_bytes(archive(pyz))
        self.assertEqual(self.invoke("setup", portable)["plan_sha256"],
                         self.invoke("setup", self.package)["plan_sha256"])
        pyz["station/install.py"] += b"# corrupted"
        portable.write_bytes(archive(pyz))
        self.invoke("setup", portable, "--apply", fails=True)
        self.assertFalse(self.calls)
        self.assertFalse(self.prefix.exists())

    def test_source_and_managed_update_can_bootstrap_without_a_checksum(self):
        for entry in ([sys.executable, "-IBS", ROOT/"run.py"], [self.prefix/"bin/disktest"]):
            for flag in ("--dry-run", "--apply"):
                result = subprocess.run([*entry, "update", self.package, "--non-interactive",
                    "--json", flag, *([] if len(entry)==1 else ["--prefix", self.prefix])],
                    capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout)["applied"], flag=="--apply")

    def test_implicit_maintenance_preview_uses_the_recorded_scope(self):
        result = self.invoke("setup", self.package, "--scope", "user", "--apply")
        rollback = ("rollback", "--transaction", result["transaction"])
        for request in (("status",), ("uninstall",), rollback):
            with self.subTest(request=request):
                preview = self.invoke(*request)
                self.assertEqual(preview["scope"], "user")
                self.assertEqual(Path(preview["prefix"]), self.prefix)
                self.assertEqual(self.invoke(*request, "--scope", "custom")["scope"], "custom")
        self.assertTrue((self.prefix/"bin/disktest").is_file())

    def test_bootstrap_help_tracks_the_authored_version_even_without_a_checkout(self):
        script = self.home/"install.py"
        script.write_bytes((ROOT/"install.py").read_bytes())
        body = subprocess.check_output([sys.executable, "-IBS", script, "--help"],
                                       text=True, cwd=self.home)
        self.assertIn("disktest setup "+TAG, body)
        self.assertIn("disktest upgrade ./"+NAME+"-python.zip --apply", body)

    def test_exact_tag_uses_verified_public_metadata_and_keeps_explicit_pins(self):
        preview=self.invoke("setup",TAG)
        self.assertEqual(preview["selected_products"][0]["selected_version"],VERSION)
        self.assertEqual(preview["status"],"preview")
        self.assertEqual(len(self.calls),2)
        self.assertIn("unapproved prerelease",self.invoke("setup","--download-tag",TAG,fails=True))
        self.invoke("setup",TAG,"--expected-sha256","0"*64,fails=True)
        self.invoke("setup","--source",self.package,"--download-tag",TAG,"--allow-prerelease",fails=True)
        self.assertFalse((self.prefix/"bin/disktest").exists())

    def test_blank_or_duplicate_selection_never_substitutes_a_local_copy(self):
        pin=setup.digest(self.upload)
        for choice in (("",), ("--download-tag",""), ("--source",""), ("--source"," ",),
                       ("--source",self.package,"--source",self.package),
                       ("--download-tag",TAG,"--download-tag",TAG,"--allow-prerelease"),
                       (self.package,"--expected-sha256","0"*64,"--expected-sha256",pin)):
            with self.subTest(choice=choice):
                self.invoke("setup",*choice,fails=True)
        self.assertFalse(self.calls)
        self.assertIn("not found",self.invoke("setup",self.home/"missing.zip",fails=True))
        self.assertEqual(self.invoke("setup",VERSION)["status"],"preview")

    def test_metadata_must_identify_the_exact_uploaded_bytes(self):
        for change in (dict(digest=None),dict(digest="sha256:"+"1"*64),dict(digest="other"),dict(state="new"),
                       dict(browser_download_url=URL+"other"),dict(size=0),dict(size=len(self.upload)+1)):
            with self.subTest(change=change), patch.dict(self.release["assets"][0],change):
                self.invoke("setup",TAG,"--apply",fails=True)
        self.assertFalse((self.prefix/"bin/disktest").exists())

    def test_folder_and_both_zip_types_converge_and_corruption_never_falls_back(self):
        personal=self.invoke("setup",ROOT)
        uploaded=self.invoke("setup","--source",self.package)
        self.package.write_bytes(self.snapshot)
        source=self.invoke("setup",self.package)
        self.assertEqual(personal["plan_sha256"],uploaded["plan_sha256"])
        self.assertEqual(source["plan_sha256"],uploaded["plan_sha256"])
        for bad in (archive(self.files,NAME+"-python/"),
                    archive(dict(self.files, SHA256SUMS=b"broken"),"disktest-main/"),
                    archive({"run.py":b"no installer"},"disktest-main/")):
            self.package.write_bytes(bad)
            self.invoke("setup",self.package,"--apply",fails=True)
        self.assertEqual(self.calls,[])
        self.assertFalse((self.prefix/"bin/disktest").exists())

    def test_workshop_inventory_includes_all_authored_code_and_data(self):
        files={k[len("source/disktest/"):] for k in self.files
               if k.startswith("source/disktest/") and k.endswith((".py",".json"))}
        self.assertEqual(files,setup.WORKSHOP_FILES)

    def test_missing_late_imports_or_data_never_reach_activation(self):
        for missing in ("workshop.py","simulation/rehearse.py","hardware.json","sas_wire.py"):
            with self.subTest(missing=missing):
                files=dict(self.files)
                del files["source/disktest/"+missing]
                self.package.write_bytes(archive(files,"disktest-main/"))
                self.assertIn(missing,self.invoke("setup",self.package,"--apply",fails=True))
        self.assertFalse(self.prefix.exists())

    def test_extracted_installer_verifies_actual_runtime_bytes_and_metadata_pair(self):
        source=self.home/(NAME+"-python")
        for name,content in (("source/disktest/workshop.py",None),
                             ("source/disktest/simulation/rehearse.py",b"# empty"),
                             ("source/disktest/workshop.json",b"{}"),
                             ("install.py",b"# changed"),
                             ("tools/disktest_launcher.py",b"# changed"),
                             ("SHA256SUMS",None),("RELEASE_MANIFEST.json",None)):
            with self.subTest(name=name):
                with zipfile.ZipFile(self.package) as stream:
                    stream.extractall(self.home)
                if content is None:
                    (source/name).unlink()
                else:
                    (source/name).write_bytes(content)
                self.invoke("setup",source,"--apply",fails=True)
                self.assertFalse(self.prefix.exists())
        with zipfile.ZipFile(self.package) as stream:
            stream.extractall(self.home)
        self.assertEqual(self.invoke("setup",source)["plan_sha256"],self.invoke("setup",self.package)["plan_sha256"])

    def test_missing_multiple_modules_cannot_disguise_a_broken_workshop_as_a_legacy_install(self):
        folder=self.home/"loose"
        lost={"workshop.py","session.py","linux_view.py","simulation/__init__.py","workflow.py"}
        for name,content in self.files.items():
            if name.startswith("source/disktest/") and name.split("/",2)[2] in lost:
                continue
            path=folder/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(content)
        for version in (VERSION,"0.9.0-rc.13","0.9.0"):
            with self.subTest(version=version):
                (folder/"source/disktest/version.py").write_text('VERSION = "' + version + '"\n')
                self.invoke("setup",folder,"--apply",fails=True)
                self.assertFalse(self.prefix.exists())

    def test_changed_version_never_disables_integrity_or_missing_module_checks(self):
        folder=self.home/(NAME+"-python")
        with zipfile.ZipFile(self.package) as stream:
            stream.extractall(self.home)
        next_rc = VERSION.rsplit(".", 1)
        future = next_rc[0]+"."+str(int(next_rc[1])+1)
        for version in ("0.9.0-rc.13",future,"0.9.0"):
            with self.subTest(version=version):
                files=dict(self.files)
                files["source/disktest/version.py"]=('VERSION = "' + version + '"\n').encode()
                (folder/"source/disktest/version.py").write_bytes(files["source/disktest/version.py"])
                self.invoke("setup",folder,fails=True)
                del files["source/disktest/workshop.py"]
                self.package.write_bytes(archive(files,"disktest-main/"))
                self.invoke("setup",self.package,fails=True)
        self.assertFalse(self.prefix.exists())

    def test_repository_history_is_never_expanded_and_cannot_mask_a_second_root(self):
        root="disktest-release-disktest-"+VERSION+"/"
        files={root+k:v for k,v in self.files.items()}
        size=sum(map(len,files.values()))+1024
        files[root+"docs/not-installed.bin"]=b"x"*size
        with patch.object(setup,"MAX_EXPANDED_ARCHIVE",size):
            self.package.write_bytes(archive(files))
            self.assertEqual(self.invoke("setup",self.package)["status"],"preview")
            for key in ("second-root/readme","../elsewhere","source/disktest/extra.py"):
                with self.subTest(key=key):
                    name=key if key.startswith("second") else root+key
                    self.package.write_bytes(archive({**files,name:b"x"*size}))
                    self.invoke("setup",self.package,"--apply",fails=True)
            self.assertFalse((self.prefix/"bin/disktest").exists())

    def test_user_download_for_administration_checks_installed_inputs(self):
        for data in (self.upload,self.snapshot):
            self.package.write_bytes(data)
            with tempfile.TemporaryDirectory() as d:
                setup.stage_disktest(self.package,Path(d),None,check_release=True)
        self.assertTrue(self.calls)
        for bad in (packaged(dict(self.files,**{"install.py":b"changed"})),
                    archive(dict(self.files,**{"source/disktest/extra.py":b"extra"}),"disktest-main/")):
            self.package.write_bytes(bad)
            with tempfile.TemporaryDirectory() as d,self.assertRaises(setup.InstallError):
                setup.stage_disktest(self.package,Path(d),None,check_release=True)

    def test_stage_reads_each_distinct_archive_once_and_still_checks_the_published_index(self):
        for selected, count in ((self.snapshot, 2), (self.upload, 1), (self.portable, 2)):
            self.package.write_bytes(selected)
            with tempfile.TemporaryDirectory() as folder, patch.object(
                    setup, "safe_members", wraps=setup.safe_members) as reads:
                staged = setup.stage_disktest(self.package, Path(folder), None, check_release=True)
                self.assertEqual((staged/"install.py").read_bytes(), self.files["install.py"])
                self.assertEqual(reads.call_count, count)
        self.package.write_bytes(self.snapshot)
        invalid = archive({"run.py": b"wrong"}, NAME+"-python/")
        with tempfile.TemporaryDirectory() as folder, patch.object(setup, "release_asset", return_value=invalid):
            with self.assertRaises(setup.InstallError):
                setup.stage_disktest(self.package, Path(folder), None, check_release=True)
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_portable_selects_only_its_matching_official_installer(self):
        self.package.write_bytes(self.portable)
        preview=self.invoke("setup",self.package)
        self.assertIn(NAME+"-python.zip",self.calls[-1])
        self.assertEqual(preview["status"],"preview")
        self.package.write_bytes(self.portable+b"changed")
        self.invoke("setup",self.package,"--apply",fails=True)
        self.assertFalse((self.prefix/"bin/disktest").exists())

    def test_only_explicit_consent_can_select_an_older_release_on_a_managed_prefix(self):
        self.assertTrue(self.invoke("setup",self.package,"--apply")["verified"])
        earlier=dict(self.files)
        earlier["source/disktest/version.py"]=b'VERSION = "0.9.0-rc.9"\n'
        self.package.write_bytes(archive(earlier,"disktest-old/"))
        for action in ("setup","upgrade","install"):
            with self.subTest(action=action):
                self.assertIn("--allow-downgrade",self.invoke(action,self.package,fails=True))
        self.assertIn("--allow-downgrade",self.invoke("--source",self.package,fails=True))
        plan=self.invoke("install",self.package,"--allow-downgrade")
        self.assertEqual(plan["selected_products"][0]["selected_version"],"0.9.0-rc.9")
        self.assertEqual(plan["selected_products"][0]["recorded_version"],VERSION)

    def test_scope_options_and_archive_names_can_be_in_either_order(self):
        for selection in (TAG,self.package):
            self.assertEqual(self.invoke("setup","--scope","custom",selection)["plan_sha256"],
                             self.invoke("setup",selection,"--scope","custom")["plan_sha256"])

    def test_archived_workshop_custody_and_version_declaration_are_data_only(self):
        files=dict(self.files)
        files["source/disktest/inventory_custody.py"]=files.pop("tools/inventory_custody.py")
        declared=b'"""Authoritative DiskTest application version."""\nVERSION = "0.9.0-rc.13"\n'
        files["source/disktest/version.py"]=declared
        self.assertEqual(setup._installation_files(files)["source/disktest/version.py"],declared)
        self.assertEqual(setup._declared_release(declared),"0.9.0-rc.13")
        for value in (declared+b"pass", b"import sys\n"+declared, declared+declared):
            with self.assertRaises(setup.InstallError):
                setup._declared_release(value)
        del files["source/disktest/inventory_custody.py"]
        with self.assertRaises(setup.InstallError):
            setup._installation_files(files)

    def test_documented_bootstrap_checks_the_installer_before_running_it(self):
        body=(ROOT/"docs/INSTALLATION.md").read_text(encoding="utf-8")
        sample=body.split("## First workshop system installation",1)[1].split("```sh\n",1)[1].split("\n```",1)[0]
        import shlex
        sudo,python,flags,option,script,version=shlex.split(sample)
        self.assertEqual((sudo,python,flags,option,version),("sudo","/usr/bin/python3","-IBS","-c",TAG))
        raw=(ROOT/"install.py").read_bytes()
        def execute(command):
            self.assertEqual(command[1],"-IBS")
            self.assertEqual(Path(command[2]).read_bytes(),raw)
            self.assertEqual(command[3:],["setup",TAG,"--scope","system"])
            return 0
        for data in (raw,raw+b"\n"):
            with patch.object(sys,"argv",["-c",version]), \
                    patch.object(setup.urllib.request,"urlopen",return_value=io.BytesIO(data)) as download, \
                    patch.object(subprocess,"call",side_effect=execute) as launch, self.assertRaises(SystemExit) as stop:
                exec(script,{})
            download.assert_called_once_with("https://raw.githubusercontent.com/Julesc013/disktest/"+TAG+"/install.py",timeout=45)
            self.assertEqual(stop.exception.code==0,data==raw)
            self.assertEqual(launch.call_count,int(data==raw))

    def test_one_installed_entry_can_manage_its_own_prefix_without_opening_the_picker(self):
        self.assertTrue(self.invoke("setup",self.package,"--apply")["verified"])
        command=self.prefix/"bin/disktest"
        env=dict(HOME=str(self.home),PATH=os.defpath)
        def call(*args,fail=False):
            run=subprocess.run([command,*args,"--json"],env=env,cwd=self.home,stdin=subprocess.DEVNULL,
                               capture_output=True,timeout=30)
            self.assertNotIn(b"Drive",run.stdout)
            if fail:
                self.assertNotEqual(run.returncode,0)
                return
            self.assertEqual(run.returncode,0,run.stderr)
            return json.loads(run.stdout)
        self.assertEqual(Path(call("status")["prefix"]),self.prefix)
        self.assertTrue(call("doctor","--smoke")["executables_launched"])
        for action in ("setup","upgrade","repair","reinstall"):
            self.assertEqual(call(action,self.package)["status"],"preview")
        alternate=self.home/"unrelated"
        call("upgrade",self.package,"--prefix",alternate,"--apply",fail=True)
        call("setup",self.package,"--prefix="+str(alternate),"--apply",fail=True)
        self.assertFalse(alternate.exists())
        call("upgrad",self.package,"--apply",fail=True)
        call("rollback","--transaction","missing",fail=True)
        self.assertEqual(call("uninstall")["status"],"preview")
        self.assertTrue(command.is_file())
        self.assertEqual(call("uninstall","--apply")["status"],"committed")
        self.assertFalse(command.exists())

    def test_installed_command_with_spaces_and_no_manual_digest(self):
        code=self.invoke("setup",self.package,"--apply")
        self.assertTrue(code["verified"])
        command=self.prefix/"bin/disktest-manage"
        env=dict(HOME=str(self.home),PATH=os.defpath)
        preview=subprocess.run([command,"upgrade",self.package,"--json"],env=env,cwd=self.home,
                               capture_output=True,timeout=30)
        self.assertEqual(preview.returncode,0,preview.stderr)
        self.assertEqual(json.loads(preview.stdout)["status"],"preview")
        self.assertTrue(self.invoke("doctor","--smoke")["executables_launched"])
        self.invoke("uninstall",self.package,"--apply",fails=True)
        self.assertTrue(command.is_file())
        self.assertEqual(self.invoke("uninstall","--apply")["status"],"committed")
        self.assertFalse(command.exists())
