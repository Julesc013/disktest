"""Read authored runtime identities without importing or executing application code."""
import ast
import hashlib
import json
from pathlib import Path


OFFLINE_SCOPE = ("Offline fixtures, subprocess/PTY supervision and disposable regular files"
                 "; no physical disk qualification")


def application_inputs(root):
    """Additional current-suite evidence, separate from archived receipt schemas."""
    def members(directory):
        return {p for p in (root / directory).rglob("*") if p.is_file()
                and "__pycache__" not in p.parts and p.suffix not in (".pyc", ".pyo")}
    fixtures = {p for p in members("tests/engine") if p.suffix != ".py"}
    documents = members("docs/0.9.0/rc14")
    for pattern in ("*.md", "docs/*.md", "docs/0.9.0/rc1[23]/TRACEABILITY.csv",
                    "docs/0.9.0/rc5/RELEASE-READINESS.json"):
        documents.update(p for p in root.glob(pattern) if p.is_file())
    if any(p.is_symlink() for p in documents | fixtures):
        raise ValueError("Application evidence must be an ordinary file")
    return fixtures, documents


def literal_declarations(source, names):
    values = {}
    for item in ast.parse(source).body:
        if not isinstance(item, ast.Assign):
            continue
        for target in item.targets:
            if not isinstance(target, ast.Name) or target.id not in names:
                continue
            if target.id in values:
                raise RuntimeError("Ambiguous runtime declaration: " + target.id)
            if isinstance(item.value, ast.Dict):
                keys = [ast.literal_eval(key) if key is not None else None for key in item.value.keys]
                if (any(not isinstance(key, str) or not key for key in keys)
                        or len(set(keys)) != len(keys)):
                    raise RuntimeError("Scenario dictionary contains duplicate or invalid literal keys")
            values[target.id] = ast.literal_eval(item.value)
    return values


def package_directory(root):
    """Allow inspection of a historical checkout without combining layouts."""
    root = Path(root)
    current = root / "source/disktest"
    legacy = root / "disktest_core"
    if current.parent.is_symlink() or current.is_symlink() or legacy.is_symlink():
        raise RuntimeError("Runtime package must be an ordinary directory")
    if current.exists() and legacy.exists():
        raise RuntimeError("Ambiguous runtime package roots")
    return legacy if legacy.is_dir() else current


def metadata_sources(script):
    """A complete ordinary package is authoritative; old one-file fixtures remain readable."""
    script = Path(script)
    package = package_directory(script.parent)
    if (package / "engine.py").is_file() or (package / "procedure.py").is_file():
        if not (package / "version.py").is_file():
            raise RuntimeError("Runtime package is incomplete: version.py is missing")
        scenario_source = package / "scenario_catalog.py"
        if not scenario_source.is_file():
            scenario_source = package / "simulation.py"
        if not scenario_source.is_file():
            scenario_source = package / ("engine.py" if (package / "engine.py").is_file() else "procedure.py")
        return package / "version.py", scenario_source
    return script, script


def runtime_declarations(script):
    version_source, scenario_source = metadata_sources(script)
    values = literal_declarations(version_source.read_text(encoding="utf-8"), {"VERSION"})
    values.update(literal_declarations(scenario_source.read_text(encoding="utf-8"), {"SCENARIOS"}))
    return values


def runtime_files(root):
    """All application imports/resources, excluding caches and development tooling."""
    root = Path(root)
    package = package_directory(root)
    legacy = (root / "disktest.py").is_file()
    if legacy and ((root / "run.py").exists() or (root / "source/disktest").exists()):
        raise RuntimeError("Ambiguous runtime entry points")
    files = [root / ("disktest.py" if legacy else "run.py")]
    if package.exists():
        if package.is_symlink() or not package.is_dir():
            raise RuntimeError("Runtime package must be an ordinary directory")
        for path in sorted(package.rglob("*")):
            if "__pycache__" in path.parts or path.suffix in (".pyc", ".pyo"):
                continue
            if path.is_symlink():
                raise RuntimeError("Runtime package contains a symbolic link: " + str(path))
            if path.is_file():
                files.append(path)
    if (root / "source/disktest_entry.py").is_file():
        files.append(root / "source/disktest_entry.py")
        # The recursive walk already includes the current product-owned setup.
        setup = package / "setup"
        legacy_setup = root / "source/disktest_setup"
        if legacy_setup.exists() or legacy_setup.is_symlink():
            if legacy_setup.is_symlink() or not legacy_setup.is_dir():
                raise RuntimeError("Setup source must be an ordinary directory")
            if setup.exists():
                if any(p.name not in ("README.md", "__pycache__") for p in legacy_setup.iterdir()):
                    raise RuntimeError("Ambiguous setup source")
            else:
                files.extend(sorted(legacy_setup.glob("*.py")))
        elif not setup.is_dir():
            raise RuntimeError("Missing DiskTest setup source")
        if any(p.is_symlink() for p in files):
            raise RuntimeError("Linked runtime member")
    return tuple(files)


def runtime_hashes(root):
    root = Path(root)
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in runtime_files(root)}


def runtime_digest(root):
    """Schema-1 digest binds exact relative paths and each authored runtime byte."""
    manifest = {"schema": 1, "files": runtime_hashes(root)}
    return hashlib.sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def runtime_binding_from_hashes(files):
    """Bind already verified authored member hashes with the shared schema."""
    encoded = json.dumps({"schema": 1, "files": files}, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    return {"runtime_source_schema": 1, "runtime_source_hashes": files,
            "runtime_tree_sha256": hashlib.sha256(encoded).hexdigest()}


def runtime_binding(root):
    return runtime_binding_from_hashes(runtime_hashes(root))


def verify_runtime_binding(record, root, require):
    """Legacy monolithic fixtures stay readable; package receipts require all bytes."""
    if (package_directory(root) / "engine.py").is_file() or "runtime_source_schema" in record:
        expected = runtime_binding(root)
        require(all(record.get(key) == value for key, value in expected.items()),
                "Receipt does not bind the complete current runtime source tree")
