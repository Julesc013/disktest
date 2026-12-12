"""Additional genuine entry, delivery, recovery and companion route captures.

All destinations are caller-owned private disposable paths. The ordinary
account guard remains active; no real target or administrator setup is used.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import zipfile

from source_metadata import runtime_declarations


VERSION = runtime_declarations(Path(__file__).resolve().parents[1] / "disktest.py")["VERSION"]


def delivery_rules(version):
    """Version-specific route expectations; source declarations are parsed only."""
    NO_ARGUMENTS = ("DISKTEST " + version, "administrator access required", "No disk command was run")
    rules = {
        "source-noargs": ("guard-refusal", 2, "stdout", NO_ARGUMENTS),
        "extracted-source-help": ("target-free", 0, "stdout", ("usage:", "Python 3.8+")),
        "extracted-source-version": ("target-free", 0, "stdout", ("disktest " + version,)),
        "extracted-source-noargs": ("guard-refusal", 2, "stdout", NO_ARGUMENTS),
        "pyz-noargs": ("guard-refusal", 2, "stdout", NO_ARGUMENTS),
        "managed-help": ("target-free", 0, "stdout", ("usage:", "Python 3.8+")),
        "managed-noargs": ("guard-refusal", 2, "stdout", NO_ARGUMENTS),
        "wheel-noargs": ("guard-refusal", 2, "stdout", NO_ARGUMENTS),
        "sdist-help": ("target-free", 0, "stdout", ("usage: disktest", "Python 3.8+")),
        "sdist-noargs": ("guard-refusal", 2, "stdout", NO_ARGUMENTS),
        "doctor-controlled-human": ("fixture-host-capabilities", 0, "stdout", ("No target is opened", "FIXTURE smartctl 1.0", "version unverified", "not installed")),
        "doctor-controlled-json": ("fixture-host-capabilities", 0, "stdout", ('"operation_authorization": false', '"target_accessed": false', "FIXTURE smartctl 1.0")),
        "installer-system-refusal": ("guard-refusal", 2, "stderr", ("System installation requires an explicitly elevated invocation",)),
        "installer-system-status": ("target-free", 0, "stdout", ("read-only status", "Scope: system", "not-installed", "No changes")),
        "installer-missing-python": ("guard-refusal", 2, "stderr", ("Selected Python interpreter is unavailable", "--interpreter")),
        "installer-prefix-conflict": ("guard-refusal", 2, "stderr", ("Existing file is externally owned", "choose another prefix")),
        "installer-permission-refusal": ("guard-refusal", 2, "stderr", ("Permission denied", "Choose a writable owned", "Check status and pending recovery", "no automatic elevation")),
        "managed-custom-preview": ("disposable-installation", 0, "stdout", ("DiskTools install preview", "Scope: custom", "selected version: " + version, "No installation changes")),
        "managed-custom-install": ("disposable-installation", 0, "stdout", ("Scope: custom", "Status: committed", version)),
        "managed-custom-status": ("disposable-installation", 0, "stdout", ("Scope: custom", "record-matches", "PATH:", version, "No changes")),
        "managed-custom-version": ("target-free", 0, "stdout", ("disktest " + version,)),
        "managed-custom-uninstall-preview": ("disposable-installation", 0, "stdout", ("Scope: custom", "remove recorded product", "Python: not required", "No installation changes")),
        "managed-custom-uninstall": ("disposable-installation", 0, "stdout", ("Scope: custom", "Status: committed", "remove recorded product")),
        "managed-portable-preview": ("disposable-installation", 0, "stdout", ("Scope: portable", "selected version: " + version, "No installation changes")),
        "managed-portable-install": ("disposable-installation", 0, "stdout", ("Scope: portable", "Status: committed", version)),
        "managed-portable-status": ("disposable-installation", 0, "stdout", ("Scope: portable", "record-matches", "PATH:", version)),
        "managed-portable-version": ("target-free", 0, "stdout", ("disktest " + version,)),
        "managed-portable-uninstall": ("disposable-installation", 0, "stdout", ("Scope: portable", "Status: committed")),
        "managed-interrupted-preview": ("disposable-installation", 0, "stdout", ('"journal_status": "applying"', '"transaction":', '"writes_performed": false', "--apply")),
        "managed-interrupted-recover": ("disposable-installation", 0, "stdout", ('"status": "rolled-back"', '"conflicts": []', '"transaction":')),
        "managed-conflict-preview": ("disposable-installation", 0, "stdout", ('"journal_status": "applying"', '"writes_performed": false', '"transaction":')),
        "managed-conflict-recover": ("disposable-installation", 2, "stdout", ('"status": "rollback-pending"', '"conflicts":', '"transaction":')),
        "managed-conflict-retained": ("disposable-installation", 0, "stdout", ('"journal_status": "rollback-pending"', '"recorded_conflicts":', '"writes_performed": false')),
        "companion-preview": ("disposable-installation", 0, "stdout", ("Product: lsblk-auto", "selected version: 2.0.0", "No installation changes")),
        "companion-install": ("disposable-installation", 0, "stdout", ("Product: lsblk-auto", "Status: committed", "2.0.0")),
        "companion-bash-help": ("target-free", 0, "stdout", ("--auto-help",)),
        "companion-zsh-help": ("target-free", 0, "stdout", ("--auto-help",)),
        "managed-companion-reference": ("disposable-installation", 0, "stdout", ("Keep external reference: bin/lsblk-auto", "Status: committed", version)),
        "managed-companion-status": ("disposable-installation", 0, "stdout", ("disktest: record-matches", "lsblk-auto: record-matches", "Recorded provider:", '"ownership": "managed"', "Shell: bash", "Shell: zsh")),
        "managed-companion-disktest-uninstall": ("disposable-installation", 0, "stdout", ("Product: disktest", "Status: committed")),
        "managed-companion-retained": ("disposable-installation", 0, "stdout", ("disktest: not-installed", "lsblk-auto: record-matches", "2.0.0")),
        "companion-independent-uninstall": ("disposable-installation", 0, "stdout", ("Product: lsblk-auto", "Status: committed")),
        "managed-external-reference": ("disposable-installation", 0, "stdout", ("Keep external reference:", "Status: committed", version)),
        "managed-external-status": ("disposable-installation", 0, "stdout", ("record-matches", "Recorded provider:", '"ownership": "external"', "external provider fixture")),
        "managed-external-version": ("target-free", 0, "stdout", ("disktest " + version,)),
        "managed-external-uninstall": ("disposable-installation", 0, "stdout", ("Product: disktest", "Status: committed")),
    }
    from validation_lanes import text_transcripts
    if text_transcripts(version):
        noargs = ("DISKTEST " + version, "Log level", "Input ended; no further work was approved", "No qualification stage started")
        for name in ("source-noargs", "extracted-source-noargs", "pyz-noargs", "managed-noargs", "wheel-noargs", "sdist-noargs"):
            rules[name] = ("guard-refusal", 130, "stdout", noargs)
        # --no-inventory intentionally avoids registering a new implicit
        # companion provider. The actual separate product must remain intact.
        rules["managed-companion-reference"] = ("disposable-installation", 0, "stdout",
                ("Product: disktest", "selected version: " + version, "Status: committed"))
        rules["managed-companion-status"] = ("disposable-installation", 0, "stdout",
                ("disktest: record-matches", "lsblk-auto: record-matches", "Shell: bash", "Shell: zsh"))
        rules["source-unprivileged-start"] = ("fixture-review-guard", 2, "stdout",
            ("SYNTHETIC REVIEW FIXTURE", "Selected drive", "Administrator access required to start",
             "Read-only discovery and plan review are available", "sudo /usr/local/bin/disktest"))
    from delivery_formats import format_schema
    if format_schema(version) == 2:
        noargs = ("DISKTEST " + version, "Administrator access required to start", "No disk command was run")
        for name in ("source-noargs", "extracted-source-noargs", "pyz-noargs", "managed-noargs", "wheel-noargs", "sdist-noargs"):
            rules[name] = ("guard-refusal", 2, "stdout", noargs)
        rules["source-unprivileged-start"] = ("fixture-review-guard", 2, "stdout",
            ("SYNTHETIC REVIEW FIXTURE", "Administrator access required to start", "No disk command was run", "sudo /usr/local/bin/disktest"))
        for name, (scope, code, channel, tokens) in list(rules.items()):
            rules[name] = (scope, code, channel, tuple(
                "DiskTest install preview" if token == "DiskTools install preview" else
                "DiskTest status" if token == "read-only status" else token for token in tokens))
    return rules


DELIVERY_RULES = delivery_rules(VERSION)


def extracted_and_portable(execute, root, base, archive, portable):
    destination = root / "extracted source ü"
    # This is the complete ZIP freshly built by the reviewed release builder
    # from a clean committed source; not an arbitrary downloaded archive.
    with zipfile.ZipFile(archive) as package:
        package.extractall(destination)
    sources = list(destination.glob("*/disktest.py"))
    if len(sources) != 1:
        raise RuntimeError("Delivered source has no unique entrypoint")
    extracted = base[:-1] + [sources[0]]
    execute("extracted-source-help", extracted + ["--help"])
    execute("extracted-source-version", extracted + ["--version"])
    execute("extracted-source-noargs", extracted)
    execute("pyz-noargs", portable)


def _tree(prefix):
    return {str(path.relative_to(prefix)): (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mode & 0o7777)
            for path in prefix.rglob("*") if path.is_file() and not path.is_symlink()}


def managed_variants(execute, run, root, installer, archive, old, fixture, companion):
    archive_digest = hashlib.sha256(Path(archive).read_bytes()).hexdigest()
    def manage(action, prefix, *tail, scope="custom"):
        if action == "install" and "--source" in tail and tail[tail.index("--source") + 1] == archive:
            tail += ("--expected-sha256", archive_digest)
        return [sys.executable, "-I", "-S", "-B", installer, action, "--scope", scope, "--prefix", prefix,
                *tail]
    def install(prefix, scope="custom", apply=False, *tail):
        return manage("install", prefix, "--source", archive, "--no-inventory", "--native-inventory",
                      "--disktest-shell", "none", *tail, *(["--apply"] if apply else []), scope=scope)
    # Ordinary account correctly refuses a system install; read-only status of
    # the selected *disposable* system-scope location is a separate valid route.
    system = root / "system scope never applied"
    execute("installer-system-refusal", install(system,"system"))
    execute("installer-system-status", manage("status",system,scope="system"))
    if system.exists(): raise RuntimeError("Ordinary system preview or status wrote its prefix")
    missing = root / "missing-python never created"
    execute("installer-missing-python", install(missing,"custom",False,"--interpreter",root/"absent-python"))
    if missing.exists(): raise RuntimeError("Missing interpreter created prefix")
    conflict = root / "conflict prefix"; (conflict/"bin").mkdir(parents=True)
    marker = conflict / "bin/disktest"; marker.write_bytes(b"operator-owned entrypoint stays\n")
    execute("installer-prefix-conflict", install(conflict,"custom",True))
    if marker.read_bytes() != b"operator-owned entrypoint stays\n" or (conflict/"share").exists():
        raise RuntimeError("Existing external file or prefix changed on conflict")
    denied = root / "readonly prefix"; denied.mkdir(mode=0o500)
    try:
        execute("installer-permission-refusal", install(denied,"custom",True,"--json"))
        if list(denied.iterdir()): raise RuntimeError("Denied prefix retained unexpected content")
    finally:
        denied.chmod(0o700)
    custom = root / "custom prefix ü"
    execute("managed-custom-preview", install(custom))
    if custom.exists(): raise RuntimeError("Custom preview created a prefix")
    execute("managed-custom-install", install(custom,"custom",True))
    env = {"PATH":str(custom/"bin") + os.pathsep + os.defpath}
    status = execute("managed-custom-status",manage("status",custom),extra_env=env)
    # Exact actual PATH lookup, not only a direct-path invocation.
    if json.dumps(str(custom/"bin/disktest")).encode() not in status.stdout:
        raise RuntimeError("Status did not retain actual custom entry path")
    execute("managed-custom-version", ["disktest","--version"], extra_env=env)
    log, prefs = custom/"operator.log", custom/"preferences.json"
    log_bytes, prefs_bytes = b"real operator fixture log stays\n", b'{"fixture":true}\n'
    log.write_bytes(log_bytes); prefs.write_bytes(prefs_bytes)
    # The manager uses its own Python; uninstall must not need the missing
    # former installed interpreter or reacquire an unrelated source file.
    wrong = root/"not-a-source.zip"; wrong.write_bytes(b"not a source package")
    removal = manage("uninstall",custom,"--source",wrong,"--interpreter",root/"absent-python")
    snapshot = _tree(custom)
    execute("managed-custom-uninstall-preview", removal)
    if snapshot != _tree(custom): raise RuntimeError("Uninstall preview changed a recorded file")
    execute("managed-custom-uninstall", removal+["--apply"])
    if (custom/"bin/disktest").exists() or log.read_bytes()!=log_bytes or prefs.read_bytes()!=prefs_bytes:
        raise RuntimeError("Custom uninstall affected operator log/preferences or retained entry")
    portable = root/"portable before move"
    execute("managed-portable-preview",install(portable,"portable"))
    if portable.exists(): raise RuntimeError("Portable preview wrote prefix")
    execute("managed-portable-install",install(portable,"portable",True))
    relocated = root/"relocated portable ü"; portable.rename(relocated)
    env = {"PATH":str(relocated/"bin") + os.pathsep + os.defpath}
    execute("managed-portable-status",manage("status",relocated,scope="portable"),extra_env=env)
    execute("managed-portable-version",["disktest","--version"],extra_env=env)
    execute("managed-portable-uninstall",manage("uninstall",relocated,"--apply",scope="portable"))
    if (relocated/"bin/disktest").exists(): raise RuntimeError("Portable uninstall retained entry")
    # Actual abrupt process exit using the production transaction owner at a
    # predetermined safe file boundary. This is an installer fault fixture,
    # not a random host kill or inferred interrupted-transaction claim.
    for collision in (False,True):
        prefix = root/("actual interrupted transaction conflict" if collision else "actual interrupted transaction")
        prefix.mkdir(); payload=prefix/"fixture-owned-file"; payload.write_bytes(b"before\n")
        result=run([sys.executable,"-I","-S","-B",fixture,"interrupt",prefix,installer])
        if result.returncode!=37 or result.stdout or result.stderr or payload.read_bytes()!=b"after\n":
            raise RuntimeError("Installer fault fixture did not stop at reviewed actual mutation")
        active=prefix/"share/disktools/active.json"
        txn=json.loads(active.read_text())["id"]
        if collision: payload.write_bytes(b"operator edit remains\n")
        state=_tree(prefix)
        tag="managed-conflict" if collision else "managed-interrupted"
        p=execute(tag+"-preview",manage("recover",prefix))
        if json.loads(p.stdout)["transaction"]!=txn or state!=_tree(prefix):
            raise RuntimeError("Recovery preview misidentified or changed actual transaction")
        p=execute(tag+"-recover",manage("recover",prefix,"--apply"))
        if json.loads(p.stdout)["transaction"]!=txn:
            raise RuntimeError("Recovery applied a different transaction")
        if collision:
            if not active.is_file() or payload.read_bytes()!=b"operator edit remains\n":
                raise RuntimeError("Recover overwrote later operator content or cleared conflict")
            p=execute(tag+"-retained",manage("recover",prefix))
            if str(payload) not in json.loads(p.stdout)["recorded_conflicts"]:
                raise RuntimeError("Recovery preview lost exact conflicted file")
        elif active.exists() or payload.read_bytes()!=b"before\n":
            raise RuntimeError("Actual interrupted transaction did not restore exact prior bytes")
    # Independent frozen companion and DiskTest share only explicitly selected
    # shell setup. Test actual help via each shell, not physical enumeration.
    shared=root/"independent products"; profiles=root/"profiles"; profiles.mkdir()
    bash,zsh=profiles/".bashrc",profiles/".zshrc"
    sentinel=b"# retained operator shell text\n"; bash.write_bytes(sentinel); zsh.write_bytes(sentinel)
    shell_args=("--bashrc",bash,"--zshrc",zsh)
    c=manage("install",shared,"--product","lsblk-auto","--lsblk-package",companion,"--lsblk-auto-shell","both",*shell_args)
    execute("companion-preview",c)
    if shared.exists() or bash.read_bytes()!=sentinel or zsh.read_bytes()!=sentinel:
        raise RuntimeError("Companion preview changed prefix/profile")
    execute("companion-install",c+["--apply"])
    frozen=shared/"share/lsblk-auto/versions"; bundles=list(frozen.glob("*/lsblk-auto-2.0.zip"))
    if len(bundles)!=1 or bundles[0].read_bytes()!=Path(companion).read_bytes():
        raise RuntimeError("Companion original archive changed")
    frozen_tree=_tree(frozen)
    execute("companion-bash-help",["/bin/bash","--noprofile","--norc","-c",'. "$1"; case "$(typeset -f lsblk 2>/dev/null)" in *"__disktools_managed_09="*) lsblk --auto-help;; *) exit 99;; esac',"fixture",bash])
    execute("companion-zsh-help",["/usr/bin/zsh","-f","-c",'. "$1"; case "$(typeset -f lsblk 2>/dev/null)" in *"__disktools_managed_09="*) lsblk --auto-help;; *) exit 99;; esac',"fixture",zsh])
    execute("managed-companion-reference",manage("install",shared,"--source",archive,"--no-inventory","--disktest-shell","both",*shell_args,"--apply"))
    p=execute("managed-companion-status",manage("status",shared,"--product","both"))
    if _tree(frozen)!=frozen_tree: raise RuntimeError("DiskTest install changed independent companion")
    execute("managed-companion-disktest-uninstall",manage("uninstall",shared,"--product","disktest","--apply"))
    if _tree(frozen)!=frozen_tree or not (shared/"bin/lsblk-auto").is_file() or (shared/"bin/disktest").exists():
        raise RuntimeError("DiskTest uninstall affected companion ownership")
    execute("managed-companion-retained",manage("status",shared,"--product","both"))
    execute("companion-independent-uninstall",manage("uninstall",shared,"--product","lsblk-auto","--apply"))
    if (shared/"bin/lsblk-auto").exists() or bash.read_bytes()!=sentinel or zsh.read_bytes()!=sentinel:
        raise RuntimeError("Independent uninstall affected unrelated shell setup")
    # Explicit external provider selection is a separate ownership boundary.
    # Its harmless fixture must not be invoked during status/version or removed
    # when the selected managed product is uninstalled.
    external=root/"external provider fixture"; marker=root/"external provider called"
    provider_bytes=("#!/bin/sh\nprintf called > '"+str(marker)+"'\nprintf 'FIXTURE PROVIDER\n'\n").encode()
    external.write_bytes(provider_bytes); external.chmod(0o700)
    execute("managed-external-reference",manage("install",shared,"--source",archive,"--provider",external,
            "--no-inventory","--disktest-shell","none","--apply"))
    execute("managed-external-status",manage("status",shared))
    execute("managed-external-version",[shared/"bin/disktest","--version"])
    execute("managed-external-uninstall",manage("uninstall",shared,"--apply"))
    if external.read_bytes()!=provider_bytes or marker.exists():
        raise RuntimeError("External provider was changed or launched by a target-free route")
