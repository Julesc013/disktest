#!/usr/bin/env python3
"""Read-only verification of fresh public release downloads and delivered entries.

Run after publication from the exact clean release checkout. GitHub metadata
uses GET requests; asset bytes use anonymous public URLs. No tag, release or
asset is created, edited or deleted. All application smoke uses simulations.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

from delivery_formats import BACKEND, format_schema, payload_names, title_and_labels, installable, source_archive, extract_source
from build_release import PackageError, atomic_write, clean_snapshot, digest, git
from check_screen_coverage_rc5 import verify as verify_screen
from publish_historical import GitHubCLI, PublicationError, require, tag_commit
from publish_release import local_release, remote_release
from release_readiness import check_readiness
from source_metadata import runtime_binding, runtime_declarations
from validation_lanes import RC10_LAYOUT
from validation_lanes import workshop_predecessor

ROOT = Path(__file__).resolve().parents[1]
MAX_ASSET_BYTES = 128 * 1024 * 1024


def asset_names(version):
    return set(payload_names(version).values()) | {"DELIVERY_MANIFEST.json", "VALIDATION.json", "SHA256SUMS"}


def file_hash(path):
    checksum = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


def download_public(url, path, expected_bytes):
    """Fetch only public bytes, with bounded reads and no authorization header."""
    request = urllib.request.Request(url, headers={"User-Agent": "DiskTest-public-verification"})
    with urllib.request.urlopen(request, timeout=60) as response, Path(path).open("xb") as output:
        received = 0
        while True:
            block = response.read(min(1024 * 1024, expected_bytes - received + 1))
            if not block:
                break
            received += len(block)
            require(received <= expected_bytes, "Public asset exceeds its declared size")
            output.write(block)
    require(received == expected_bytes, "Public asset download was truncated")


def check_metadata(release, repository, version, commit):
    tag = "v" + version
    require(isinstance(release, dict) and type(release.get("id")) is int and release["id"] > 0 and
            release.get("tag_name") == tag and release.get("target_commitish") == commit and
            release.get("draft") is False and release.get("prerelease") is ("-rc." in version),
            "Published release identity or state differs from the expected source")
    require(release.get("immutable") is False, "Expected GitHub release immutability to remain disabled")
    require(release.get("html_url") == "https://github.com/" + repository + "/releases/tag/" + tag,
            "Unexpected published release URL")
    require(isinstance(release.get("published_at"), str) and bool(release["published_at"]),
            "Published release has no publication timestamp")
    rows = release.get("assets")
    require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows), "Missing asset metadata")
    names = [row.get("name") for row in rows]
    require(all(isinstance(name, str) for name in names) and len(names) == len(set(names)) and
            set(names) == asset_names(version), "Published release must contain exactly the seven expected assets")
    if format_schema(version) == 2:
        title, labels = title_and_labels(version)
        require(release.get("name") == title, "Published release title mismatch")
        require(all(row.get("label") == labels[row["name"]] for row in rows), "Published asset label mismatch")
    for row in rows:
        require(row.get("state") == "uploaded" and type(row.get("size")) is int and
                0 < row["size"] <= MAX_ASSET_BYTES and type(row.get("id")) is int and row["id"] > 0,
                "Incomplete or oversized public asset: " + row["name"])
        require(row.get("browser_download_url") == "https://github.com/" + repository +
                "/releases/download/" + tag + "/" + row["name"], "Unexpected public asset URL")
        require(isinstance(row.get("digest"), str) and re.fullmatch(r"sha256:[0-9a-f]{64}", row["digest"]),
                "Public asset has no usable API SHA-256: " + row["name"])
    # Counts and other observational API fields legitimately change when these
    # very downloads run. Compare only asset identity and publication fields.
    keys = ("id", "name", "size", "digest", "browser_download_url", "state", "label")
    return sorted(({key: row.get(key) for key in keys} for row in rows), key=lambda row: row["name"])


def verify_promotion(client, repository, root, commit):
    """A fast-forward can advance main without replacing the stable tag or its files."""
    record = json.loads((Path(root)/"docs/0.9.0/rc14/receipts/stable-0.8.5.json").read_text())
    base = record["main_at_rc17"]
    require(isinstance(commit, str) and re.fullmatch("[0-9a-f]{40}", commit) and commit != base and
            client.api("repos/" + repository + "/branches/main")["commit"]["sha"] == commit and
            git(root, "merge-base", base, commit).decode("ascii").strip() == base,
            "Candidate is not the reviewed descendant at main")
    latest = client.api("repos/" + repository + "/releases/latest")
    for key in ("id", "tag_name", "target_commitish", "draft", "prerelease", "published_at"):
        require(latest.get(key) == record[key], "Stable release changed: " + key)
    actual = [{k: a.get(k) for k in ("id", "name", "size", "digest", "state")} for a in latest["assets"]]
    require(sorted(actual, key=lambda item: item["name"]) == record["assets"] and
            tag_commit(client, repository, record["tag_name"]) == record["target_commitish"],
            "Stable tag or published files changed")
    return base


def preserve_previous(client, repository, receipt, promotion=None, root=ROOT):
    """Preserve prior assets and stable code across reviewed documentation updates."""
    require(isinstance(receipt, dict) and receipt.get("status") == "passed", "Invalid preservation receipt")
    tag, commit = receipt["tag"], receipt["commit"]
    require(tag == "v" + receipt["version"] and re.fullmatch(r"[0-9a-f]{40}", commit),
            "Invalid preserved release identity")
    release = client.api("repos/" + repository + "/releases/tags/" + tag)
    rows = check_metadata(release, repository, receipt["version"], commit)
    require(release["id"] == receipt["release_id"] and release.get("published_at") == receipt["published_at"] and
            tag_commit(client, repository, tag) == commit, "Earlier release identity changed")
    actual = [{"name": row["name"], "bytes": row["size"], "sha256": row["digest"][7:]} for row in rows]
    expected = sorted(({key: row[key] for key in ("name", "bytes", "sha256")} for row in receipt["assets"]),
                      key=lambda row: row["name"])
    require(actual == expected, "Earlier release asset identity changed")
    latest = client.api("repos/" + repository + "/releases/latest")
    main = client.api("repos/" + repository + "/branches/main")
    require(isinstance(latest, dict) and latest.get("tag_name") == receipt["latest_stable"] and
            latest.get("draft") is False and latest.get("prerelease") is False,
            "Latest stable release changed during candidate publication")
    baseline = receipt.get("main_commit")
    current = main.get("commit", {}).get("sha") if isinstance(main, dict) and isinstance(main.get("commit"), dict) else None
    require(isinstance(baseline, str) and re.fullmatch(r"[0-9a-f]{40}", baseline) and
            isinstance(current, str) and re.fullmatch(r"[0-9a-f]{40}", current), "Stable main identity is invalid")
    reviewed = current
    if promotion is not None:
        require(current == promotion, "Main moved while verifying published releases")
        reviewed = verify_promotion(client, repository, root, promotion)
    main_scope = "unchanged"
    if reviewed != baseline:
        comparison = client.api("repos/" + repository + "/compare/" + baseline + "..." + reviewed)
        require(isinstance(comparison, dict) and comparison.get("status") == "ahead" and
                isinstance(comparison.get("base_commit"), dict) and comparison["base_commit"].get("sha") == baseline and
                isinstance(comparison.get("merge_base_commit"), dict) and comparison["merge_base_commit"].get("sha") == baseline and
                type(comparison.get("ahead_by")) is int and comparison["ahead_by"] > 0 and
                type(comparison.get("behind_by")) is int and comparison["behind_by"] == 0 and
                type(comparison.get("total_commits")) is int and comparison["total_commits"] == comparison["ahead_by"],
                "Stable main is not a verified descendant of the recorded baseline")
        files = comparison.get("files")
        # This exact blob is the reviewed public formatting contract added to main.
        # Keep the historical baseline and all other paths, renames and edits guarded.
        pinned_agent_rules = False
        if repository.lower() == "julesc013/disktest" and baseline == "bb5dda89f516231fb27edff3dd56f7c3e63a52c2" and isinstance(files, list) and len(files) == 2:
            for row in files:
                if (isinstance(row, dict) and row.get("filename") == "AGENTS.md" and row.get("status") == "added"
                        and row.get("sha") == "92908e6f704e9f298d8777bb78646c3be137bafb" and "previous_filename" not in row):
                    files = [other for other in files if other is not row]
                    pinned_agent_rules = True
                    break
        require(isinstance(files, list) and len(files) == 1 and isinstance(files[0], dict) and
                files[0].get("filename") == "README.md" and files[0].get("status") == "modified" and
                "previous_filename" not in files[0] and isinstance(files[0].get("sha"), str) and
                re.fullmatch(r"[0-9a-f]{40}", files[0]["sha"]),
                "Stable main differs outside a verified README.md-only modification")
        main_scope = "README.md and pinned AGENTS.md" if pinned_agent_rules else "README.md-only"
    return {"tag": tag, "commit": commit, "release_id": release["id"], "assets_unchanged": True,
            "latest_stable": latest["tag_name"], "main_commit": current,
            "main_baseline_commit": baseline, "main_diff_scope": main_scope if not promotion else "reviewed prerelease",
            "main_stable_code_preserved": promotion is None,
            **({"prior_main": reviewed, "prior_main_scope": main_scope, "stable_release_unchanged": True} if promotion else {}),
            "github_immutable_flag": release["immutable"], "comparison": "recorded tag and public asset metadata SHA-256"}


def verify_candidate_baseline(client, repository, root, snapshot_path, *, promoted=None):
    """Preserve exact observed release metadata, assets and candidate branch."""
    snapshot = json.loads((Path(root) / snapshot_path).read_text())
    release = client.api("repos/" + repository + "/releases/tags/" + snapshot["tag"])
    for field, expected in (("id", snapshot["release_id"]), ("name", snapshot["title"]),
                            ("target_commitish", snapshot.get("target_commitish", snapshot["commit"])),
                            ("tag_name", snapshot["tag"]),
                            ("published_at", snapshot["published_at"]),
                            ("prerelease", snapshot["prerelease"]), ("draft", snapshot["draft"])):
        require(release.get(field) == expected, snapshot["tag"] + " publication field changed: " + field)
    if snapshot["tag"] != "v0.9.0-rc.10":
        # RC10's two retained publication receipts record published_at only.
        require(release.get("updated_at") == snapshot["updated_at"], "Previous release updated_at changed")
    require(digest(release["body"].encode()) == snapshot["body_sha256"], "Prior candidate release notes changed")
    actual = [{key: row.get(key) for key in ("name", "id", "label", "size", "digest")} for row in release["assets"]]
    require(sorted(actual, key=lambda r: r["name"]) == sorted(snapshot["assets"], key=lambda r: r["name"]),
            "Prior candidate assets or labels changed")
    require(tag_commit(client, repository, snapshot["tag"]) == snapshot["commit"], "Prior candidate tag changed")
    # RC17 was published on main. Its earlier untagged release branch is
    # separately preserved and must never be substituted for the tag.
    prior = snapshot["tag"] == "v0.9.0-rc.17"
    branch = snapshot["release_branch"] if prior else snapshot["commit"]
    require(client.api("repos/" + repository + "/branches/release/disktest-" + snapshot["tag"][1:])["commit"]["sha"] == branch,
            "Prior candidate source branch changed")
    if promoted:
        if prior:
            from validation_lanes import RC17_COMMIT
            require(snapshot["main_commit"] == snapshot["commit"] == RC17_COMMIT and
                    git(root, "merge-base", RC17_COMMIT, promoted[1]).decode().strip() == RC17_COMMIT,
                    "Missing published RC17 ancestor")
        else:
            require(snapshot["main_commit"] == promoted[0], "Unexpected prior main baseline")
    expected_main = promoted[1] if promoted else snapshot["main_commit"]
    require(client.api("repos/" + repository + "/branches/main")["commit"]["sha"] == expected_main and
            client.api("repos/" + repository + "/releases/latest")["tag_name"] == snapshot["latest_stable"],
            "Stable publication changed during candidate release")
    return {"tag": snapshot["tag"], "commit": snapshot["commit"], "unchanged": True}


def preserved_candidates(client, repository, root, version, commit=None):
    """Keep the original sources, releases and branch tips for RC7 through RC17."""
    match = re.fullmatch(r"0\.9\.0-rc\.(8|9|1[0-8])", version)
    if not match:
        return {}
    number = int(match.group(1))
    options = {}
    if number in (17, 18):
        options["promoted"] = (verify_promotion(client, repository, root, commit), commit)
    def baseline(prior):
        generation = min(prior+1, 14)
        path = "docs/0.9.0/rc%d/receipts/rc%d-public-baseline.json" % (generation, prior)
        return verify_candidate_baseline(client, repository, root, path, **options)
    return {"preserved_rc%d" % n: baseline(n) for n in range(7, number)}


def predecessor_runtime(previous):
    """Select the archived runtime layout by producer, including the RC11 upgrade to RC12."""
    if previous in RC10_LAYOUT:
        return ("run.py", "source/disktest")
    return ("disktest.py", "disktest_core")


def application_entries(directory, manifest, root):
    """Check the supplied RC18 files with the same offline journeys used before publication."""
    from validation_lanes import MANAGED_UPGRADES
    current = clean_snapshot(root)
    names = payload_names("0.9.0-rc.18")
    directory = Path(directory).resolve(strict=True)
    require(manifest.get("commit")==current and manifest.get("formats")==names,
            "Wrong application revision or formats")
    for name in names.values():
        path = directory/name
        require(not path.is_symlink() and path.is_file()
                and manifest["files"].get(name)=={"bytes":path.stat().st_size,"sha256":file_hash(path)},
                "Changed application distribution: "+name)

    def run(script, *options):
        tool = Path(root)/"tests"/"engine"/script
        with tempfile.TemporaryDirectory() as home:
            env = dict(HOME=home, XDG_STATE_HOME=home+"/state", XDG_CONFIG_HOME=home+"/config",
                       PATH=os.environ["PATH"], PYTHONDONTWRITEBYTECODE="1", LC_ALL="C.UTF-8",
                       PIP_NO_INDEX="1", PIP_CONFIG_FILE=os.devnull)
            process = subprocess.run([sys.executable,"-IB",str(tool.resolve()),*options],
                cwd=home, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=360)
            require(process.returncode==0, script+" failed: "+process.stderr.decode("utf-8","replace")[-1000:])
            result = json.loads(process.stdout)
            require(result["source"]==current, "Application check used a different source")
            return result, digest(process.stdout)

    delivery, proof = run("measure_delivery.py", "--downloads", directory)
    results = []
    for kind in ("zip","pyz","source","wheel"):
        direct = delivery["direct"][kind]
        require(delivery["cases"][kind]==["PASS","PASS","STOP"] and delivery["settings"][kind]
                and all(direct[k]=="PASS" for k in ("result","ssd","pi2","support_copy")),
                "Missing current application checks for "+kind)
        results.append(dict(check="Downloaded application", entry=kind, exit=0, stdout_sha256=proof,
                            cases=delivery["cases"][kind], direct=direct))
    archive = directory/names["installable"]
    for previous, pin in MANAGED_UPGRADES:
        life, proof = run("measure_install.py","--predecessor",previous,"--downloaded",archive)
        require(life["archive_sha256"]==file_hash(archive) and life["predecessor"]==previous
                and life["predecessor_commit"]==pin and life["install_scope"]=="user"
                and life["matched_reports"]==8 and life["results"]==["PASS"]*8
                and life["shells"]==["bash","zsh","dash"] and life["saved_destinations"]==4
                and all(life[key] is True for key in ("preferences_preserved","refused_cross_read",
                                                     "refused_wrong_archive")),
                "Incomplete installed transition from "+previous)
        results.append(dict(check="Downloaded managed lifecycle", predecessor=previous, exit=0,
                            stdout_sha256=proof, workshop_transition=life))
    clean_snapshot(root, current)
    return results


def smoke_entries(directory, manifest, version, root=ROOT):
    require(os.geteuid() != 0, "Public wheel verification must use an ordinary account")
    if version=="0.9.0-rc.18":
        return application_entries(directory, manifest, root)
    results = []
    with tempfile.TemporaryDirectory(prefix="disktest-public-smoke-") as temporary:
        temporary = Path(temporary)
        environment = dict(os.environ, PIP_NO_INDEX="1", PIP_DISABLE_PIP_VERSION_CHECK="1",
                           PIP_CONFIG_FILE=os.devnull, PYTHONDONTWRITEBYTECODE="1")

        def run(label, arguments, marker=None):
            result = subprocess.run([str(value) for value in arguments], cwd=str(temporary), env=environment,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
            require(result.returncode == 0, label + " failed: " + result.stderr.decode("utf-8", "replace")[-1000:])
            require(marker is None or marker.encode("utf-8") in result.stdout, label + " omitted expected output")
            results.append({"check": label, "exit": result.returncode,
                            "stdout_sha256": digest(result.stdout), "stderr_sha256": digest(result.stderr)})

        extracted = temporary / "source"
        with zipfile.ZipFile(directory / installable(manifest)) as archive:
            for name in archive.namelist():
                path = PurePosixPath(name)
                require(not path.is_absolute() and ".." not in path.parts and "\\" not in name,
                        "Unsafe source archive member")
            archive.extractall(extracted)
        source = extracted / ("DiskTest-" + version + "-python") / "run.py"
        portable = directory / manifest["formats"]["pyz"]
        for label, entry in (("extracted source", source), ("public pyz", portable)):
            run(label + " version", [sys.executable, "-I", "-S", entry, "--version"], "disktest " + version)
            run(label + " safe synthetic plan", [sys.executable, "-I", "-S", entry,
                                                 "--simulate", "sata-ssd", "--plan-only", "--no-log"], "SIMULATION")
        virtual = temporary / "wheel-venv"
        run("disposable ordinary venv", [sys.executable, "-m", "venv", virtual])
        run("offline public wheel install", [virtual / "bin/python", "-m", "pip", "install", "--no-index", "--no-deps",
                                             directory / manifest["formats"]["wheel"]])
        run("installed wheel version", [virtual / "bin/disktest", "--version"], "disktest " + version)
        run("installed wheel safe synthetic plan", [virtual / "bin/disktest", "--simulate", "sata-ssd",
                                                     "--plan-only", "--no-log"], "SIMULATION")
        if format_schema(version) == 2:
            rebuilt_source = extract_source(directory / source_archive(manifest), temporary / "source-project", version)
            rebuilt = temporary / "rebuilt"
            backend = rebuilt_source / BACKEND
            if version in ("0.9.0-rc.8", "0.9.0-rc.9") and not backend.is_file():
                backend = rebuilt_source / "disktest_build.py"
            require(backend.is_file(), "Missing verified build backend")
            script = ("import sys; sys.path.insert(0,sys.argv[1]); import disktest_build; "
                      "disktest_build.build_wheel(sys.argv[2])")
            process = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", script, str(backend.parent), str(rebuilt)],
                cwd=rebuilt_source, env=environment, capture_output=True, timeout=90)
            require(process.returncode == 0, "Public source rebuild failed")
            wheel = manifest["formats"]["wheel"]
            require((rebuilt / wheel).read_bytes() == (directory / wheel).read_bytes(), "Public source wheel rebuild differs")
            results.append({"check": "Zstandard source rebuild", "exit": 0})
        predecessor = workshop_predecessor(version)
        if predecessor:
            previous_version, pinned_commit = predecessor
            previous_option = "--rc%s-source" % previous_version.rsplit(".", 1)[-1]
            require(git(root, "rev-parse", "v" + previous_version + "^{commit}").decode().strip() == pinned_commit,
                    "Published transition rehearsal requires the immutable predecessor")
            # Independently rehearse the actual downloaded ZIP, not a local
            # package named like it. Only explicit immutable tracked paths
            # enter these disposable ordinary-user prefixes.
            historical = []
            for previous in ("0.9.0-rc.4", previous_version):
                old = temporary / previous
                old.mkdir()
                runtime = predecessor_runtime(previous)
                archive = git(root, "archive", "v" + previous, "--", *runtime, "install.py",
                              "tools/disktest_launcher.py")
                subprocess.run(["tar", "-x", "-C", str(old)], input=archive, check=True, timeout=30)
                historical.append(old)
            process = subprocess.run([sys.executable, "-I", "-S", "-B", str(root / "tools/qualify_managed_lifecycle_rc5.py"),
                "--installer", str(source.parent / "install.py"), "--old-source", str(historical[0]),
                previous_option, str(historical[1]), "--current-source", str(directory / installable(manifest)),
                "--commit", manifest["commit"]], cwd=temporary, env=environment, stdin=subprocess.DEVNULL,
                capture_output=True, timeout=300)
            require(process.returncode == 0, "Downloaded managed lifecycle failed: " + process.stderr.decode("utf-8", "replace")[-1000:])
            lifecycle = json.loads(process.stdout)
            require(lifecycle["status"] == "passed" and lifecycle["physical_target_operations"] == 0 and
                    lifecycle["current_archive_sha256"] == file_hash(directory / installable(manifest)) and
                    lifecycle["workshop_transition"]["from"] == previous_version and
                    lifecycle["workshop_transition"]["to"] == version,
                    "Downloaded prior-version transition evidence is not bound to the actual archive")
            from validation_lanes import PREDECESSOR_RUNTIME
            transition = lifecycle["workshop_transition"]
            if version in PREDECESSOR_RUNTIME:
                require(transition.get("historical_runtime_tree_sha256") == PREDECESSOR_RUNTIME[version],
                        "Downloaded transition has the wrong historical runtime")
            if version in RC10_LAYOUT:
                flags = transition.get("maintenance", {})
                require(set(flags) == {"explicit_reinstall_verified", "missing_entry_repair_verified", "owned_reset_verified",
                                       "target_free_doctor_verified", "unrelated_operator_bytes_preserved"} and
                        all(value is True for value in flags.values()),
                        "Downloaded RC10 maintenance and complete RC9 identity evidence is missing")
                from assemble_validation import validate_rc10_installed_job_journey
                validate_rc10_installed_job_journey(transition.get("installed_job_journey"),
                                                    runtime_binding(root)["runtime_tree_sha256"], require=require)
            results.append({"check": "Downloaded managed lifecycle from " + previous_version, "exit": 0,
                            "stdout_sha256": digest(process.stdout), "stderr_sha256": digest(process.stderr),
                            "workshop_transition": lifecycle["workshop_transition"], "count": lifecycle["count"]})
    return results


def verify_publication(root, repository, commit, directory, preserve_receipt=None,
                       client=None, download=None, smoke=None):
    root, directory = Path(root).resolve(), Path(directory).resolve()
    require(isinstance(repository, str) and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository),
            "Repository must use owner/name form")
    require(isinstance(commit, str) and re.fullmatch(r"[0-9a-f]{40}", commit), "Exact release commit required")
    clean_snapshot(root, commit)
    version = runtime_declarations(root / "run.py")["VERSION"]
    tag = "v" + version
    client = client or GitHubCLI()
    release = client.api("repos/" + repository + "/releases/tags/" + tag)
    rows = check_metadata(release, repository, version, commit)
    require(tag_commit(client, repository, tag) == commit, "Published tag differs from the exact checkout")
    promotion = commit if version == "0.9.0-rc.18" else None
    preserved = preserve_previous(client, repository, preserve_receipt, promotion, root) if preserve_receipt else None
    candidates = preserved_candidates(client, repository, root, version, commit)
    require(not directory.exists(), "Use a new empty download destination")
    directory.mkdir(parents=True)
    download = download or download_public
    assets = []
    for row in rows:
        path = directory / row["name"]
        download(row["browser_download_url"], path, row["size"])
        checksum = file_hash(path)
        require(path.is_file() and not path.is_symlink() and path.stat().st_size == row["size"] and
                "sha256:" + checksum == row["digest"], "Public downloaded bytes differ: " + row["name"])
        assets.append({"name": row["name"], "id": row["id"], "bytes": row["size"], "sha256": checksum,
                       "api_digest": row["digest"]})
    # This rebuilds every format, checks exact checksum membership, and checks
    # all downloaded software/lifecycle receipts against the checked-out source.
    local = local_release(root, directory, commit, root / "docs" / ("RELEASE_" + version + ".md"))
    local = dict(local, prerelease=("-rc." in version))
    require(remote_release(client, repository, local)["state"] == "published", "Release changed during download")
    readiness = check_readiness(root, version)
    from validation_lanes import text_transcripts
    if version=="0.9.0-rc.18":
        # local_release checked all terminal groups and CLI replay receipts.
        record = json.loads((directory/"VALIDATION.json").read_text(encoding="utf-8"))
        screen = dict(foreground=record["foreground"],
                      verified_cli_reports=record["application_matrix"]["verified_cli_reports"])
    elif text_transcripts(version):
        # local_release has independently validated the delivered attachment.
        screen = json.loads((directory / "VALIDATION.json").read_text(encoding="utf-8"))["text_acceptance"]["screens"]
    else:
        screen = verify_screen(root, require_complete=True)
    manifest = json.loads((directory / "DELIVERY_MANIFEST.json").read_text(encoding="utf-8"))
    results = smoke(directory, manifest, version) if smoke else smoke_entries(directory, manifest, version, root)
    clean_snapshot(root, commit)
    require(check_metadata(client.api("repos/" + repository + "/releases/tags/" + tag), repository, version, commit) == rows,
            "Public asset metadata changed during verification")
    require(tag_commit(client, repository, tag) == commit, "Published tag changed during verification")
    require(preserve_receipt is None or preserve_previous(client, repository, preserve_receipt, promotion, root) == preserved,
            "Preserved release state changed during verification")
    require(preserved_candidates(client, repository, root, version, commit) == candidates,
            "Prior candidate preservation changed during verification")
    return {"schema": 1, "status": "passed", "preserved_rc7": candidates.get("preserved_rc7"),
            "preserved_rc8": candidates.get("preserved_rc8"), "preserved_rc9": candidates.get("preserved_rc9"),
            "preserved_rc10": candidates.get("preserved_rc10"), "preserved_rc11": candidates.get("preserved_rc11"),
            "preserved_rc12": candidates.get("preserved_rc12"),
            **({"preserved_rc13": candidates["preserved_rc13"]} if "preserved_rc13" in candidates else {}),
            **({"preserved_rc14": candidates["preserved_rc14"]} if "preserved_rc14" in candidates else {}),
            **({"preserved_rc15": candidates["preserved_rc15"]} if "preserved_rc15" in candidates else {}),
            **({"preserved_rc16": candidates["preserved_rc16"]} if "preserved_rc16" in candidates else {}),
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "repository": repository, "version": version, "tag": tag, "commit": commit,
            "tree": git(root, "rev-parse", "HEAD^{tree}").decode("ascii").strip(),
            "release_id": release["id"], "release_url": release["html_url"], "published_at": release["published_at"],
            "prerelease": release["prerelease"], "draft": False, "github_immutable_flag": release["immutable"],
            "assets": assets, "anonymous_public_downloads": True, "readiness": readiness,
            **({"application_journeys":screen} if version=="0.9.0-rc.18" else
               {"screen_contracts":screen["closed_screen_contracts"]}),
            "preserved_release": preserved,
            "independent_exact_rebuild_and_validation": True, "check_results": results,
            "validation_sha256": file_hash(directory / "VALIDATION.json"),
            "runtime_tree_sha256": manifest["runtime_tree_sha256"],
            "physical_qualification": False, "operator_qualification": False,
            "workflow_url": os.environ.get("GITHUB_SERVER_URL", "https://github.com") + "/" + repository +
                            "/actions/runs/" + os.environ.get("GITHUB_RUN_ID", "local")}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--preserve-receipt", type=Path)
    parser.add_argument("--report-json", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        previous = json.loads(args.preserve_receipt.read_text(encoding="utf-8")) if args.preserve_receipt else None
        report = verify_publication(args.root, args.repo, args.commit, args.directory, previous)
        code = 0
    except (PackageError, OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError,
            zipfile.BadZipFile) as error:
        report = {"schema": 1, "status": "failed", "commit": args.commit, "error": str(error),
                  "physical_qualification": False}
        code = 1
    args.report_json.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(args.report_json, (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    print(json.dumps(report, indent=2, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
