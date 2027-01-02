"""B14. Run software cases with imports bound to a verified copy of one download."""
from pathlib import Path
import subprocess
import sys
import zipfile
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[3]
# These modules explicitly build or load the checkout. Run them in discovery.
CHECKOUT_TESTS = {"test_package", "test_scaffold", "test_publication", "test_setup", "test_activation"}


def verify_download(download, folder):
    # Rebuild in another interpreter so the checkout cannot preload disktest.
    reference = folder / "reference"
    subprocess.run([sys.executable, "-IBS", ROOT / "tools/direct_archive.py", reference],
                   check=True, timeout=30)
    expected = reference / download.name
    if not expected.is_file():
        raise SystemExit("Expected the release PYZ or runnable source ZIP for this checkout")
    data = download.read_bytes()
    if data != expected.read_bytes():
        raise SystemExit("Download differs from the local build. No tests started.")
    # Use the exact bytes checked above even if the original path later changes.
    package = folder / download.name
    package.write_bytes(data)
    if package.name.endswith("-setup.zip"):
        with zipfile.ZipFile(package) as archive:
            package = folder / "disktest.pyz"
            package.write_bytes(archive.read("disktest.pyz"))
    return package if package.suffix == ".pyz" else package / "source"


def run(download):
    sys.path.insert(0, str(ROOT))
    with TemporaryDirectory() as tmp:
        package = verify_download(download, Path(tmp))
        sys.path.insert(0, str(package))
        import disktest

        def origins():
            paths = [Path(module.__file__) for name, module in sys.modules.items()
                     if name == "disktest" or name.startswith("disktest.")]
            if not paths or any(not path.is_relative_to(package) for path in paths):
                raise SystemExit("Application imported from outside the selected package")
            return len(paths)

        origins()
        files = sorted((ROOT / "tests/engine").glob("test_*.py"))
        names = ["tests.engine." + f.stem for f in files if f.stem not in CHECKOUT_TESTS]
        suite = unittest.defaultTestLoader.loadTestsFromNames(names)
        result = unittest.TextTestRunner().run(suite)
        print(f"DiskTest {disktest.VERSION} from {download.name}, {origins()} application modules")
        if not result.wasSuccessful() or not result.testsRun:
            raise SystemExit(1)
        for case, reason in result.skipped:
            if reason != "B15 pending future menu":
                raise SystemExit(f"Unexpected skip in {case} — {reason}")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not sys.flags.isolated:
        raise SystemExit("Use python3 -IBS tests/engine/fixtures/packed_suite.py DOWNLOAD")
    run(Path(sys.argv[1]))
