"""DiskTwin maintenance. Never import or invoke the capture path to inspect software."""
import argparse
import ast
import contextlib
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid
import zipfile

PRODUCT = "DiskTwin"
FORMAT = 1
MAX_MEDIA = 16 * 1024 * 1024
APP = "source/disktwin/disktwin.py"
SETUP = "source/disktwin/setup.py"
SEMVER = r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-rc\.([1-9]\d*))?"
ACTIONS = ("setup", "install", "update", "upgrade")
MUTATIONS = ("setup", "update", "repair", "rollback", "recover", "cleanup", "uninstall")


class Blocked(Exception):
    def __init__(self, reason, code=3):
        super().__init__(reason)
        self.code = code


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoded(data):
    return (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()


def version_key(text):
    match = re.fullmatch(SEMVER, text)
    if not match:
        raise Blocked("Invalid DiskTwin version")
    major, minor, patch, candidate = match.groups()
    return int(major), int(minor), int(patch), candidate is None, int(candidate or 0)


def arguments(argv, verbs):
    parser = argparse.ArgumentParser(prog="disktwin " + argv[0], allow_abbrev=False,
        description="Independent DiskTwin maintenance. No capture or device access.",
        epilog="Commands: " + ", ".join(verbs) + ". Use --verify FILE.tar.zst outside setup for evidence.")
    parser.add_argument("media", nargs="?")
    parser.add_argument("--source", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--user", dest="scope", action="store_const", const="user")
    group.add_argument("--system", dest="scope", action="store_const", const="system")
    group.add_argument("--portable", type=Path, metavar="DIR")
    group.add_argument("--scope", choices=("user", "system", "portable"))
    parser.add_argument("--prefix", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true")
    group.add_argument("--apply", "--yes", action="store_true")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--online", action="store_true")
    group.add_argument("--offline", action="store_true")
    parser.add_argument("--verify", choices=("auto", "required", "off"), default="auto")
    parser.add_argument("--expected-sha256")
    parser.add_argument("--channel", choices=("stable", "candidate"))
    parser.add_argument("--tag")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--pin")
    group.add_argument("--unpin")
    for opt in ("force", "allow-downgrade", "setup-only", "non-interactive", "json", "smoke"):
        parser.add_argument("--"+opt, action="store_true")
    parser.add_argument("--accept-mismatch", metavar="OBSERVED_SHA256")
    args = parser.parse_args(argv[1:])
    action = {"install": "setup", "upgrade": "update"}.get(argv[0], argv[0])
    if args.media and args.source:
        parser.error("specify the source once")
    args.source = Path(args.media) if args.media else args.source
    if args.portable and args.prefix:
        parser.error("--portable already selects a prefix")
    if args.scope == "portable" and not args.prefix:
        parser.error("--scope portable requires --prefix")
    if args.source and action not in (*ACTIONS, "compare", "repair", "verify"):
        parser.error("unexpected source for " + action)
    if args.tag and not args.online or args.online and args.source and args.tag:
        parser.error("--tag requires a remote source with --online")
    if args.online and action not in ("setup", "update", "repair", "verify", "compare"):
        parser.error("online acquisition is not applicable")
    if args.setup_only and action not in ("update", "rollback", "repair"):
        parser.error("--setup-only requires update, rollback or repair")
    if args.smoke and action != "doctor" or (args.pin or args.unpin) and action != "versions":
        parser.error("use doctor --smoke or versions --pin/--unpin")
    if args.accept_mismatch and (not args.force or args.verify == "required"):
        parser.error("a mismatch exception requires --force and non-strict verification")
    if args.expected_sha256 and not re.fullmatch("[a-fA-F0-9]{64}", args.expected_sha256):
        parser.error("expected SHA-256 must be 64 hex digits")
    args.action = action
    args.interactive = not (args.non_interactive or args.json) and sys.stdin.isatty()
    return args


def bounded(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_MEDIA:
        raise Blocked(f"Expected a regular software file of at most {MAX_MEDIA} bytes at {path}")
    with path.open("rb") as src:
        data = src.read(MAX_MEDIA+1)
    if len(data) > MAX_MEDIA:
        raise Blocked("Software input changed size")
    return data


def members(data):
    result = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        entries = z.infolist()
        if len(entries) > 256 or sum(i.file_size for i in entries) > MAX_MEDIA:
            raise Blocked("Software ZIP exceeds the package limits")
        for i in entries:
            p = PurePosixPath(i.filename)
            if (p.is_absolute() or ".." in p.parts or "\\" in i.filename or str(p) != i.filename
                    or i.filename in result or i.is_dir() or stat.S_IFMT(i.external_attr >> 16)
                    not in (0, stat.S_IFREG)):
                raise Blocked("Unsafe or duplicate software member")
            result[i.filename] = z.read(i)
    manifest = json.loads(result.pop("manifest.json", b"{}"))
    if (manifest.get("product") != PRODUCT or manifest.get("schema") != FORMAT or
            manifest.get("files") != {n: {"sha256": sha(v), "bytes": len(v)} for n, v in result.items()}):
        raise Blocked("Invalid package inventory")
    if manifest.get("kind") == "setup":
        if set(result) != {"disktwin.py", "__main__.py", "README.md"}:
            raise Blocked("Invalid setup layout")
    elif manifest.get("kind") != "source" or not {APP, SETUP, "tools/disktwin/build.py"} <= result.keys():
        raise Blocked("Expected a complete DiskTwin source package")
    return result, manifest


def inspect_program(data):
    # Classify without executing incoming media, imports or build hooks.
    tree = ast.parse(data)
    if not (ast.get_docstring(tree) or "").startswith("DiskTwin "):
        raise Blocked("Expected DiskTwin program")
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    if not {"maintenance", "assemble", "capture", "main", "verify"} <= funcs.keys():
        raise Blocked("Incomplete DiskTwin program")
    if not any(isinstance(n, ast.FunctionDef) and n.name == "maintain" for n in funcs["maintenance"].body):
        raise Blocked("Use the complete source directory or official portable download")
    values = [ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
              and any(isinstance(k, ast.Name) and k.id == "VERSION" for k in n.targets)]
    if len(values) != 1:
        raise Blocked("Missing version identity")
    version_key(values[0])
    compile(tree, "<DiskTwin>", "exec")
    return values[0]


def published(args, version=None, fetch=False):
    """Select a product release from the public API. No credentials or arbitrary asset URLs."""
    from urllib.request import Request, urlopen
    api = "https://api.github.com/repos/Julesc013/disktest/releases"
    def get(url, binary=False):
        req = Request(url, headers={"Accept": "application/octet-stream" if binary else "application/vnd.github+json",
                                    "User-Agent": "DiskTwin-setup"})
        with urlopen(req, timeout=12) as r:
            data = r.read(MAX_MEDIA+1)
        if len(data) > MAX_MEDIA:
            raise Blocked("Unexpected release response size")
        return data if binary else json.loads(data)

    target = args.tag or ("disktwin-v"+version if version else None)
    candidates = []
    if target:
        if not re.fullmatch("disktwin-v"+SEMVER, target):
            raise Blocked("Use an exact DiskTwin release tag")
        entries = [get(api+"/tags/"+target)]
    else:
        entries = []
        for page in range(1, 51):
            group = get(f"{api}?per_page=100&page={page}")
            entries.extend(group)
            if len(group) < 100:
                break
        else:
            raise Blocked("Incomplete release listing. Use an explicit tag")
    for release in entries:
        tag = release["tag_name"]
        if release["draft"] or not re.fullmatch("disktwin-v"+SEMVER, tag) or target and tag != target:
            continue
        if args.channel != "candidate" and ("-rc." in tag or release["prerelease"]):
            continue
        candidates.append((version_key(tag[10:]), release))
    if not candidates:
        raise Blocked("No matching DiskTwin release")
    release = max(candidates, key=lambda x: x[0])[1]
    assets = [a for a in release["assets"] if a["name"] == "disktwin.py" and a["state"] == "uploaded"]
    if len(assets) != 1 or not 0 < assets[0]["size"] <= MAX_MEDIA:
        raise Blocked("Expected exactly one complete portable asset")
    asset = assets[0]
    data = get(api+"/assets/"+str(int(asset["id"])), True) if fetch else None
    if data is not None and (len(data) != asset["size"] or "disktwin-v"+inspect_program(data) != release["tag_name"]):
        raise Blocked("Release identity or size changed")
    return data, dict(release=release["id"], tag=release["tag_name"], asset=asset["id"],
                      size=asset["size"], digest=asset.get("digest"))


def media(args, source, assemble, remote_version=None):
    manifest = remote = None
    pin = args.expected_sha256
    references = []
    if source is None:
        if not args.online:
            raise Blocked("Specify a local source or explicitly choose --online", 2)
        outer, remote = published(args, remote_version, True)
        data = outer
    elif source.is_dir():
        if source.is_symlink() or any((source / p).is_symlink() for p in ("source", "source/disktwin")):
            raise Blocked("Linked product source")
        if (source / APP).is_file():
            data = assemble(bounded(source/APP).decode(), bounded(source/SETUP).decode()).encode()
        else:
            data = bounded(source/"disktwin.py")
        outer = data
    else:
        outer = bounded(source)
        if outer.startswith(b"PK"):
            parts, manifest = members(outer)
            data = (parts["disktwin.py"] if manifest["kind"] == "setup" else
                    assemble(parts[APP].decode(), parts[SETUP].decode()).encode())
        else:
            data = outer
        checks = source.with_name("SHA256SUMS")
        if args.verify != "off" and checks.is_file():
            for line in bounded(checks).decode().splitlines():
                fields = line.split(maxsplit=1)
                if len(fields) == 2 and fields[1].lstrip("*") == source.name:
                    references.append(("sidecar", fields[0].lower(), sha(outer)))
    version = inspect_program(data)
    if manifest and (manifest.get("version") != version or manifest.get("payload_sha256") != sha(data)
                     or manifest.get("reader") != FORMAT or manifest.get("protocol") != FORMAT):
        raise Blocked("Incompatible manifest or payload")
    if args.online and not remote and args.verify != "off" and not pin:
        try:
            _, remote = published(args, version)
        except (OSError, ValueError, KeyError, Blocked) as exc:
            if args.verify == "required":
                raise Blocked("Cannot obtain independent reference") from exc
    if pin:
        references.append(("explicit pin", pin.lower(), sha(outer)))
    if remote and remote.get("digest") and args.verify != "off":
        references.append(("GitHub", remote["digest"].partition(":")[2], sha(data)))
    mismatches = [f"{kind} expected {want}, observed {got}" for kind, want, got in references if want != got]
    if mismatches and args.accept_mismatch != sha(outer):
        raise Blocked(" · ".join(mismatches))
    trusted = not mismatches and any(k != "sidecar" for k, _, _ in references)
    if args.verify == "required" and not trusted:
        raise Blocked("Supply a trusted --expected-sha256 or use --online with a published digest")
    proof = dict(sha256=sha(data), media_sha256=sha(outer), version=version, provider_version=version,
                 origin="reference matched" if trusted else "unverified", remote=remote,
                 verification=args.verify, exceptions=mismatches)
    return data, proof


# The stable command only chooses a verified instance. Do not import source or discover devices here.
LAUNCH = r'''
import sys, os, json, hashlib, fcntl, stat
from pathlib import Path

def checked(path, expected):
    if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("modified or missing " + str(path))

try:
    root = Path(__file__).resolve().parent.parent / "share/disktwin"
    fd = os.open(root / "lock", os.O_RDONLY | os.O_NOFOLLOW)
    fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
    if (root / "pending.json").exists():
        raise ValueError("interrupted change. Use recover from fresh media")
    cfg = json.loads((root / "current.json").read_bytes())
    if cfg["product"] != "DiskTwin" or cfg["schema"] != 1:
        raise ValueError("unknown software state")
    checked(Path(__file__), cfg["launcher"])
    admin = len(sys.argv) > 1 and sys.argv[1] in VERBS
    key = cfg["provider" if admin else "app"]
    if not key or Path(key).name != key or key in (".", ".."):
        raise ValueError("invalid selection")
    d = root / "instances" / key
    if d.is_symlink() or d.resolve() != d:
        raise ValueError("linked selection")
    checked(d / "receipt.json", cfg["receipts"][key])
    receipt = json.loads((d / "receipt.json").read_bytes())
    if receipt["product"] != "DiskTwin" or receipt["instance"] != key:
        raise ValueError("unexpected receipt")
    program = d / "disktwin.py"
    checked(program, receipt["sha256"])
    os.set_inheritable(fd, not admin)
    os.execv(sys.executable, [sys.executable, "-IBS", str(program), *sys.argv[1:]])
except BlockingIOError:
    print("DiskTwin maintenance is busy", file=sys.stderr)
    sys.exit(4)
except (OSError, ValueError, TypeError, KeyError) as exc:
    print("DiskTwin:", exc, "· use fresh media for recovery or repair", file=sys.stderr)
    sys.exit(5 if (root / "pending.json").exists() else 3)
'''


def launcher(verbs, interpreter=None):
    import textwrap
    interpreter = interpreter or os.path.realpath(sys.executable)
    if any(c.isspace() for c in interpreter) or len(interpreter) > 220:
        raise Blocked("Choose a Python interpreter with a short path without spaces")
    return (f"#!{interpreter} -IBS\nVERBS = {verbs!r}\n" + textwrap.dedent(LAUNCH)).encode()


def scope_for(args, entry):
    scope, prefix = args.scope, args.portable or args.prefix
    managed = (entry.parent.parent.name == "instances" and entry.parent.parent.parent.name == "disktwin")
    if not prefix and not scope and managed:
        prefix = entry.parents[4]
        scope = "installed"
    if args.portable:
        scope = "portable"
    if not prefix and not scope:
        if os.geteuid() == 0 and args.action in MUTATIONS:
            raise Blocked("Choose the installation scope explicitly when elevated", 2)
        choices = [k for k, p in (("user", Path.home()/".local"), ("system", Path("/usr/local")))
                   if (p/"share/disktwin/current.json").is_file()]
        if len(choices) > 1:
            if not args.interactive:
                raise Blocked("Multiple installations. Choose --user or --system", 4)
            scope = input("Scope (user/system) > ").strip()
            if scope not in choices:
                raise Blocked("No installation selected", 4)
        else:
            scope = choices[0] if choices else "user"
    if not prefix:
        prefix = Path("/usr/local") if scope == "system" else Path.home()/".local"
    prefix = Path(os.path.abspath(prefix.expanduser()))
    if prefix in (Path("/"), Path("/usr")) or prefix.resolve() != prefix:
        raise Blocked("Unsafe, linked or distribution-managed prefix", 4)
    return scope or "custom", prefix, managed


def sync_dir(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def put(path, data, mode=0o644, new=False):
    """Same filesystem publication. A new owned name must not collide."""
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".disktwin-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
        if new:
            # Publish in one step. Linking then unlinking can leave a live two-link journal.
            import ctypes
            rename = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
            if not rename:
                raise Blocked("Atomic no-replace publication is unavailable. Use loose mode", 4)
            if rename(-100, os.fsencode(name), -100, os.fsencode(path), 1):
                err = ctypes.get_errno()
                raise OSError(err, os.strerror(err), str(path))
        else:
            os.replace(name, path)
        sync_dir(path.parent)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def mkdir(path):
    if not path.exists():
        mkdir(path.parent)
        try:
            path.mkdir(mode=0o755)
            sync_dir(path.parent)
        except FileExistsError:
            pass
    if not path.is_dir() or path.is_symlink():
        raise Blocked(f"Unexpected directory {path}", 4)


def erase(path):
    path.unlink()
    sync_dir(path.parent)


def check_names(state):
    if state is None:
        return
    if (state.get("schema") != FORMAT or state.get("product") != PRODUCT or
            not isinstance(state.get("receipts"), dict) or not isinstance(state.get("pins"), list)):
        raise Blocked("Unsupported installation state. Use compatible media or another prefix")
    ids = state["receipts"]
    if (not isinstance(state.get("payloads"), dict) or set(state["payloads"]) != set(ids)
            or any(not re.fullmatch("[0-9a-f]{64}", v) for v in state["payloads"].values())):
        raise Blocked("Invalid payload fingerprint inventory")
    if any(not re.fullmatch(SEMVER+r"-[0-9a-f]{16}", k) for k in ids):
        raise Blocked("Invalid instance name")
    if any(k and k not in ids for k in protected(state)):
        raise Blocked("Invalid installation reference")


def protected(state):
    return set(state["pins"]) | {state.get(k) for k in ("app", "provider", "previous", "prior_provider")}


def checked_file(path, digest, mode=None):
    return (not path.is_symlink() and path.is_file() and (not mode or stat.S_IMODE(path.stat().st_mode) == mode)
            and sha(bounded(path)) == digest)


class Store:
    def __init__(self, prefix, verbs):
        self.prefix = prefix
        self.root = prefix/"share/disktwin"
        self.command = prefix/"bin/disktwin"
        self.instances = self.root/"instances"
        self.selector = self.root/"current.json"
        self.intent = self.root/"pending.json"
        self.lock = self.root/"lock"
        self.stage = self.root/"stage"
        self.verbs = verbs
        self.launch = launcher(verbs)

    def layout(self, write=False):
        for item in (self.prefix, self.prefix/"bin", self.prefix/"share", self.root, self.instances, self.stage):
            if item.is_symlink() or item.exists() and not item.is_dir():
                raise Blocked(f"Linked or conflicting destination {item}", 4)
        for path in (self.command, self.selector, self.intent, self.lock):
            if path.is_symlink() or path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
                raise Blocked(f"Foreign or linked file {path}", 4)
        if write:
            for d in (self.prefix, *self.prefix.parents, self.prefix/"bin", self.prefix/"share", self.root,
                      self.instances, self.stage):
                if not d.exists():
                    continue
                info = d.stat()
                if os.geteuid() == 0 and (info.st_uid or info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX):
                    raise Blocked(f"Not an administrator-controlled directory: {d}", 4)
                if d in (self.root, self.instances, self.stage) and info.st_uid != os.geteuid():
                    raise Blocked("Use the installation owner to maintain this prefix", 4)

    def load(self):
        self.layout()
        state = json.loads(bounded(self.selector)) if self.selector.exists() else None
        check_names(state)
        if state and state.get("interpreter") and not self.command.exists():
            recorded = launcher(self.verbs, state["interpreter"])
            if sha(recorded) == state["launcher"] and os.access(state["interpreter"], os.X_OK):
                self.launch = recorded
        return state

    def inspect(self, state):
        entries = {}
        for key, checksum in (state or {}).get("receipts", {}).items():
            d = self.instances/key
            path = d/"disktwin.py"
            item = entries[key] = dict(condition="missing", bytes=0, path=str(d),
                                       sha256=state["payloads"][key], version=key.rsplit("-", 1)[0])
            try:
                if d.is_symlink():
                    item["condition"] = "modified"
                    continue
                if not d.is_dir() or not (d/"receipt.json").exists():
                    continue
                if not checked_file(d/"receipt.json", checksum, 0o644):
                    item["condition"] = "modified"
                    continue
                receipt = json.loads(bounded(d/"receipt.json"))
                if (receipt["instance"] != key or receipt["product"] != PRODUCT or
                        receipt["sha256"] != item["sha256"] or receipt["version"] != item["version"]):
                    raise Blocked("Inconsistent receipt")
                item.update(version=receipt["version"], sha256=receipt["sha256"], origin=receipt["origin"])
                if not path.exists():
                    continue
                if not checked_file(path, receipt["sha256"], 0o755):
                    item["condition"] = "modified"
                    continue
                item.update(condition="intact", bytes=sum(p.stat().st_blocks*512 for p in (d/"receipt.json", path)
                                                         if p.stat().st_nlink == 1))
            except (ValueError, KeyError, OSError, Blocked):
                item["condition"] = "unreadable"
        return entries

    def check_entry(self, state):
        if self.command.exists() and (not state or not checked_file(self.command, state["launcher"], 0o755)):
            raise Blocked(f"Preserving foreign or changed launcher {self.command}", 4)

    @contextlib.contextmanager
    def exclusive(self):
        self.layout(True)
        for d in (self.root, self.instances, self.stage, self.command.parent):
            mkdir(d)
        fd = os.open(self.lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o644)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise Blocked("Installation busy. Retry after the running command exits", 4) from exc
            self.layout(True)
            yield
        finally:
            os.close(fd)

    def smoke(self, state, exclude=()):
        for key in {state["app"], state["provider"]} - set(exclude):
            folder = self.instances/key
            version = json.loads(bounded(folder/"receipt.json"))["version"]
            for flags in (["--version"], ["setup", "--help"]):
                cp = subprocess.run([sys.executable, "-IBS", folder/"disktwin.py", *flags],
                                    capture_output=True, timeout=12, stdin=subprocess.DEVNULL)
                if cp.returncode or (flags[0] == "--version" and
                                     cp.stdout.strip() != ("DiskTwin "+version).encode()):
                    raise Blocked("Installed version or setup entry check failed", 1)

    def check_launch(self, state):
        version = state["app"].rsplit("-", 1)[0]
        for args in (["--version"], ["setup", "--help"]):
            cp = subprocess.run([self.command, *args], stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=12)
            if cp.returncode or args == ["--version"] and cp.stdout.strip() != ("DiskTwin "+version).encode():
                raise Blocked("Installed launcher check failed. Use fresh media to repair")

    def remove_instance(self, state, key, directory=None):
        d = directory or self.instances/key
        if d.is_symlink():
            raise Blocked("Changed instance during recovery", 5)
        receipt = d/"receipt.json"
        app = d/"disktwin.py"
        if not d.exists():
            return
        if receipt.exists():
            if not checked_file(receipt, state["receipts"][key], 0o644):
                raise Blocked("Changed receipt preserved", 5)
            if app.exists():
                if not checked_file(app, json.loads(bounded(receipt))["sha256"], 0o755):
                    raise Blocked("Changed program preserved", 5)
                erase(app)
            erase(receipt)
        if not any(d.iterdir()):
            d.rmdir()
            sync_dir(d.parent)

    def settle(self):
        if not self.intent.exists():
            return
        try:
            tx = json.loads(bounded(self.intent))
        except (ValueError, OSError, Blocked) as exc:
            raise Blocked("Unreadable journal. Preserve the installation for reconciliation", 5) from exc
        if tx.get("root") != str(self.root) or tx.get("phase") not in ("prepared", "committed"):
            raise Blocked("Unknown or relocated journal. Preserve this prefix", 5)
        old, new = tx["before"], tx["after"]
        check_names(old)
        check_names(new)
        if self.load() not in (old, new):
            raise Blocked("Selector changed during recovery", 5)
        committed = tx["phase"] == "committed"
        wanted = new if committed else old
        others = old if committed else new
        if self.command.exists():
            self.check_entry(old or new)
        if wanted:
            if self.load() != wanted:
                put(self.selector, encoded(wanted))
        elif self.selector.exists():
            erase(self.selector)
        if wanted and wanted.get("app") and (committed or tx["had_command"]):
            if not self.command.exists():
                if sha(self.launch) != wanted["launcher"]:
                    raise Blocked("Use the original launcher provider to recover", 5)
                put(self.command, self.launch, 0o755, True)
        elif self.command.exists():
            erase(self.command)
        obsolete = set((others or {}).get("receipts", {})) - set((wanted or {}).get("receipts", {}))
        for key in sorted(obsolete):
            self.remove_instance(others, key)
            if not committed:
                self.remove_instance(others, key, self.stage/key)
        erase(self.intent)


    def apply(self, old, plan, entries, payload, receipt, pending_repair=None):
        with self.exclusive():
            if self.intent.exists():
                raise Blocked("Run recover first", 5)
            if self.load() != old or self.inspect(old) != entries:
                raise Blocked("Installation changed since preview", 4)
            self.check_entry(old)
            check_names(plan)
            tx = dict(root=str(self.root), transaction=uuid.uuid4().hex, phase="prepared",
                      before=old, after=plan, had_command=self.command.exists())
            put(self.intent, encoded(tx), 0o600, True)
            try:
                if receipt:
                    key = receipt["instance"]
                    stage = self.stage/key
                    stage.mkdir()
                    put(stage/"receipt.json", encoded(receipt), new=True)
                    put(stage/"disktwin.py", payload, 0o755, True)
                    if not checked_file(stage/"disktwin.py", receipt["sha256"], 0o755):
                        raise Blocked("Staging digest changed")
                    if (self.instances/key).exists():
                        raise Blocked("Instance collision", 4)
                    stage.rename(self.instances/key)
                    sync_dir(self.instances)
                    sync_dir(self.stage)
                if plan and plan.get("app"):
                    inspected = self.inspect(plan)
                    broken = {plan[k] for k in ("app", "provider") if inspected[plan[k]]["condition"] != "intact"}
                    if broken != ({pending_repair} if pending_repair else set()):
                        raise Blocked("Damaged active pair. Repair the selected copy first")
                    self.smoke(plan, broken)
                    if not self.command.exists():
                        if sha(self.launch) != plan["launcher"]:
                            raise Blocked("Incompatible launcher. Use matching repair media")
                        put(self.command, self.launch, 0o755, True)
                    self.check_entry(plan)
                if plan:
                    put(self.selector, encoded(plan))
                elif self.selector.exists():
                    erase(self.selector)
                if self.load() != plan:
                    raise Blocked("Selector check failed", 5)
                tx["phase"] = "committed"
                put(self.intent, encoded(tx), 0o600)
            except BaseException:
                self.settle()
                raise
            self.settle()


def source_selection(args, entry, managed, repair):
    if args.source or args.online:
        return args.source
    if repair:
        return None
    if managed:
        if not args.interactive:
            raise Blocked("Choose a local source or --online", 2)
        answer = input("Package path"+("" if args.offline else ", online")+" or Enter to cancel > ").strip()
        if not answer:
            raise EOFError
        if answer == "online":
            if args.offline:
                raise Blocked("Online selection disabled by --offline", 2)
            args.online = True
            return None
        return Path(answer)
    if entry.parts[-3:] == ("source", "disktwin", "disktwin.py") and (entry.parent/"setup.py").exists():
        return entry.parents[2]
    return entry


def prepare(args, entry, assemble, store, old, entries, managed, result):
    """Construct the complete desired selector without making a filesystem change."""
    import copy
    proposed = copy.deepcopy(old) if old else dict(product=PRODUCT, schema=FORMAT, sequence=0,
        receipts={}, payloads={}, interpreter=os.path.realpath(sys.executable), pins=[], app=None, provider=None, previous=None, prior_provider=None,
        launcher=sha(store.launch), channel="stable", scope=args.scope)
    action = args.action
    current = proposed["provider" if args.setup_only else "app"]
    active = {proposed["app"], proposed["provider"]} - {None}
    intact = {k for k, v in entries.items() if v["condition"] == "intact"}
    changes = result["changes"]
    payload = receipt = None
    if action in ("setup", "update") or (action in ("repair", "verify", "compare") and
                                          (args.source or args.online or action == "compare")):
        repair = action == "repair"
        source = source_selection(args, entry, managed, repair)
        if source is not None:
            result["source"] = str(source)
        elif args.online:
            result["source"] = "GitHub"
        version = current.rsplit("-", 1)[0] if current else None
        args.channel = args.channel or proposed["channel"]
        payload, proof = media(args, source, assemble, version if repair else None)
        result.update(origin=proof["origin"], integrity=proof["sha256"], package=proof)
        if action in ("verify", "compare"):
            result["comparison"] = dict(current=entries.get(current), source=proof, mode="0755",
                                        change="unchanged" if current in intact and
                                        entries[current]["sha256"] == proof["sha256"] else "install new instance")
            return old, None, None
        if args.setup_only and not current:
            raise Blocked("No existing setup provider")
        if repair and (not current or entries[current].get("sha256") != proof["sha256"]):
            raise Blocked("Repair needs exact recorded bytes " + str(entries.get(current, {}).get("sha256")))
        if current and not repair:
            if version_key(proof["version"]) < version_key(version) and not args.allow_downgrade:
                raise Blocked("Use --allow-downgrade for this older release")
            if (proof["version"] == version and entries[current].get("sha256") != proof["sha256"]
                    and not args.force):
                raise Blocked("Different bytes at this version. Acknowledge with --force")
        key = next((k for k in sorted(intact) if entries[k]["sha256"] == proof["sha256"]), None)
        if not key:
            key = proof["version"]+"-"+uuid.uuid4().hex[:16]
            receipt = dict(proof, product=PRODUCT, instance=key, reader=FORMAT, protocol=FORMAT,
                           size=len(payload), mode="0755")
            proposed["receipts"][key] = sha(encoded(receipt))
            proposed["payloads"][key] = proof["sha256"]
            changes.append("stage "+str(store.instances/key))
        for role, prior in (("app", "previous"), ("provider", "prior_provider")):
            if args.setup_only and role == "app":
                continue
            prev = proposed[role]
            if repair and prev != current:
                continue
            if (role == "provider" and not args.setup_only and prev in intact and
                    version_key(entries[prev]["version"]) > version_key(proof["version"])):
                continue
            if key != prev:
                if prev in intact:
                    proposed[prior] = prev
                proposed[role] = key
                changes.append(role + " → " + key)
        if args.channel != proposed["channel"]:
            proposed["channel"] = args.channel
            changes.append("channel → "+args.channel)
    elif action == "repair":
        if not current:
            raise Blocked("No recorded program to repair")
        if active - intact:
            broken = sorted(active - intact)[0]
            want = entries[broken].get("sha256")
            raise Blocked("Supply exact repair media for " + broken + " SHA-256 " + str(want))
    elif action == "rollback":
        role, prior = ("provider", "prior_provider") if args.setup_only else ("app", "previous")
        key = proposed[prior]
        if key not in intact:
            raise Blocked("No eligible rollback")
        proposed[role], proposed[prior] = key, current
        changes.append(role + " → " + key)
    elif action == "versions" and (args.pin or args.unpin):
        key = args.pin or args.unpin
        if key not in entries:
            raise Blocked("Unknown instance")
        pins = set(proposed["pins"])
        if args.pin:
            pins.add(key)
        else:
            pins.discard(key)
        proposed["pins"] = sorted(pins)
        if proposed["pins"] != old["pins"]:
            changes.append("pins → " + str(sorted(pins)))
    elif action in ("cleanup", "uninstall") and old:
        if action == "uninstall":
            if current:
                changes.append("retire " + str(store.command))
            proposed.update(app=None, previous=None, provider=None, prior_provider=None)
        for key in sorted(intact - protected(proposed)):
            changes.append("remove owned files in "+str(store.instances/key))
            result["reclaim_bytes"] += entries[key]["bytes"]
            del proposed["receipts"][key], proposed["payloads"][key]
        if not proposed["receipts"]:
            proposed = None
    if action in ("setup", "update", "repair") and not store.command.exists():
        changes.append("create command " + str(store.command))
    if action == "repair" and not store.lock.exists():
        changes.append("restore lock " + str(store.lock))
    if changes and proposed and proposed["app"]:
        intact_after = intact | ({receipt["instance"]} if receipt else set())
        damaged = {proposed[k] for k in ("app", "provider")} - intact_after
        if damaged:
            # Only advance the requested broken role with its exact recorded bytes.
            # The other damaged copy stays untouched until its own media is supplied.
            if action != "repair" or len(damaged) != 1 or current not in active-intact or current in damaged:
                raise Blocked("Repair missing active media first: " + ", ".join(sorted(damaged)))
            remaining, = damaged
            result["pending_repair"] = remaining
            flags = "--setup-only " if proposed["provider"] == remaining else ""
            result["next"] = "Use fresh media for repair " + flags + "with SHA-256 " + entries[remaining]["sha256"]
    if changes and proposed:
        proposed["sequence"] += 1
    return (proposed if changes else old), payload, receipt


def display(result):
    for name in ("action", "outcome", "scope", "prefix", "command", "path_winner", "source",
                 "active", "proposed", "origin", "integrity", "comparison", "helpers", "changes", "retained",
                 "stage_bytes", "reclaim_bytes", "blockers", "next"):
        value = result.get(name)
        if value not in (None, [], {}):
            if isinstance(value, list):
                for item in value:
                    print("  " + str(item))
            elif name == "retained":
                for k, v in value.items():
                    print("  ", k, v["condition"], ", ".join(v["roles"]))
            else:
                print(f"{name.replace('_', ' '):15} {value}")


def selection(state):
    if state:
        return {k: state.get(k) for k in ("app", "provider", "previous", "prior_provider", "channel", "sequence")}
    return None


def operate(args, entry, verbs, assemble, resolve, result):
    scope, prefix, managed = scope_for(args, entry)
    args.scope = scope
    store = Store(prefix, verbs)
    action = args.action
    result.update(scope=scope, prefix=str(prefix), command=str(store.command),
                  path_winner=shutil.which("disktwin"))
    store.layout()
    if store.intent.exists():
        result["pending"] = str(store.intent)
        if action != "recover":
            result.update(outcome="pending recovery", next="Run recover from fresh DiskTwin media")
            raise Blocked("Interrupted software change at " + str(store.intent), 5)
        pending = sha(bounded(store.intent))
        result["changes"].append("settle "+str(store.intent))
        if consent(args, result):
            with store.exclusive():
                if not store.intent.exists() or sha(bounded(store.intent)) != pending:
                    raise Blocked("Pending operation changed", 5)
                store.settle()
            result["outcome"] = "applied"
        return
    if action == "recover":
        return
    old = store.load()
    entries = store.inspect(old)
    active = selection(old)
    result.update(active=active, retained={k: dict(v, roles=(
        [r for r in ("app", "provider", "previous", "prior_provider") if old[r] == k] +
        (["pinned"] if k in old["pins"] else []))) for k, v in entries.items()})
    if old:
        result["scope"] = old.get("scope") or scope
    if action == "doctor":
        result["helpers"] = {name: resolve(name) for name in
            "lsblk blockdev udevadm nvme smartctl lsscsi sg_inq sg_logs sg_modes sg_vpd sg_readcap sg_opcodes sg_sat_identify hdparm sdparm blkzone zstd".split()}
        import ctypes
        try:
            ctypes.CDLL("libzstd.so.1")
            result["helpers"]["libzstd"] = True
        except OSError:
            result["helpers"]["libzstd"] = False
    if (action in ("status", "doctor") or action == "versions" and not (args.pin or args.unpin)
            or action == "verify" and not (args.source or args.online)):
        if old and old["app"]:
            store.check_entry(old)
            ok = (store.command.exists() and store.lock.is_file() and os.access(store.lock, os.R_OK)
                  and os.access(store.command, os.X_OK) and os.access(old.get("interpreter", ""), os.X_OK)
                  and all(entries[old[k]]["condition"] == "intact" for k in ("app", "provider")))
            result["integrity"] = "intact" if ok else "drift"
            if not ok:
                result["outcome"] = "drift"
                raise Blocked("Active installation needs repair")
            app = entries[old["app"]]
            if args.expected_sha256 and args.expected_sha256.lower() != app["sha256"]:
                raise Blocked(f"SHA-256 mismatch. Expected {args.expected_sha256}, observed {app['sha256']}")
            if args.verify == "required" and not args.expected_sha256 and app.get("origin") != "reference matched":
                raise Blocked("No independently verified app. Supply --expected-sha256")
            result["origin"] = "reference matched" if args.expected_sha256 else app.get("origin")
            if args.smoke:
                store.smoke(old)
                store.check_launch(old)
        else:
            result["integrity"] = "not installed"
            if action == "verify" or args.smoke:
                raise Blocked("No installed pair to check")
        return
    if action not in ("verify", "compare"):
        store.check_entry(old)
        if action in MUTATIONS and not old and store.root.exists():
            foreign = {p.name for p in store.root.iterdir()} - {"stage", "instances", "lock"}
            if foreign or store.instances.is_dir() and any(store.instances.iterdir()):
                raise Blocked("Unmanaged software root. Choose a different prefix", 4)
    plan, payload, receipt = prepare(args, entry, assemble, store, old, entries, managed, result)
    result["proposed"] = selection(plan)
    if not result["changes"]:
        return
    ancestor = next(p for p in (prefix, *prefix.parents) if p.exists())
    result["stage_bytes"] = (len(payload) if receipt else 0) + len(store.launch) + len(encoded(plan))*3 + 16384
    if shutil.disk_usage(ancestor).free < result["stage_bytes"]:
        raise Blocked("Insufficient staging space", 1)
    if not consent(args, result):
        return
    if scope == "system" and os.geteuid():
        raise Blocked("System installation needs administrator permissions. No automatic elevation", 4)
    store.apply(old, plan, entries, payload, receipt, result.get("pending_repair"))
    result["outcome"] = "partial repair" if result.get("pending_repair") else "applied"
    result["active"] = selection(store.load())


def consent(args, result):
    if args.dry_run or not args.apply and not args.interactive:
        result["outcome"] = "preview"
        result["next"] = result.get("next") or "Use --apply to commit the displayed change"
        return False
    if not args.apply:
        result["outcome"] = "preview"
        display(result)
        if input("Apply these changes? [y/N] ").strip().lower() not in ("y", "yes"):
            result["outcome"] = "cancelled"
            return False
    return True


def maintain(argv, entry, version, verbs, assemble, resolve):
    args = arguments(argv, verbs)
    result = dict(schema=FORMAT, action=args.action, outcome="unchanged", version=version,
                  scope=None, source=None, active=None, proposed=None, origin=None, integrity=None,
                  changes=[], retained={}, blockers=[], next=None, stage_bytes=0, reclaim_bytes=0)
    code = 0
    try:
        operate(args, entry, verbs, assemble, resolve, result)
        if result["outcome"] == "partial repair":
            code = 3
    except EOFError:
        result["outcome"] = "cancelled"
    except KeyboardInterrupt:
        code = 130
        result["outcome"] = "cancelled"
    except (Blocked, OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, SyntaxError,
            OverflowError, RecursionError, zipfile.BadZipFile, subprocess.SubprocessError, RuntimeError) as exc:
        code = exc.code if isinstance(exc, Blocked) else 1 if isinstance(exc, OSError) else 3
        result["blockers"].append(str(exc))
        if result["outcome"] not in ("drift", "pending recovery"):
            result["outcome"] = "blocked"
    if args.json:
        print(json.dumps(result, sort_keys=True))
    else:
        display(result)
    return code
