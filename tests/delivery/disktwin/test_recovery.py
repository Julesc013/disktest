"""Reproducible process exits and an isolated release-feed stub. No live services."""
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

ROOT = Path(__file__).resolve().parents[3]


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT/"source/disktwin"/(name+".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


dt, setup = module("disktwin"), module("setup")


def stop_at(point, prefix):
    persist = setup.put

    def interrupted(path, data, *args, **kwargs):
        persist(path, data, *args, **kwargs)
        key = json.loads(data)["phase"] if path.name == "pending.json" else path.name
        if key == point:
            os._exit(79)

    setup.put = interrupted
    return setup.maintain(["setup", "--portable", prefix, "--offline", "--json", "--apply"],
                          Path(dt.__file__), dt.VERSION, dt.MAINTENANCE, dt.assemble, dt.resolve_tool)


class Recovery(unittest.TestCase):
    def test_interruption(self):
        with tempfile.TemporaryDirectory() as d:
            for point in ("prepared", "receipt.json", "disktwin.py", "disktwin", "current.json", "committed"):
                with self.subTest(point=point):
                    prefix = Path(d) / point
                    prefix.mkdir()
                    sample = prefix / "operator.tar.zst"
                    sample.write_bytes(b"keep")
                    r = subprocess.run([sys.executable, "-IBS", __file__, point, prefix],
                                       timeout=15, capture_output=True)
                    self.assertEqual(r.returncode, 79, (r.stdout, r.stderr))
                    for _ in range(2):
                        subprocess.check_output([sys.executable, "-IBS", dt.__file__, "recover", "--portable",
                                                 prefix, "--json", "--apply"], timeout=15)
                    self.assertEqual((prefix/"bin/disktwin").exists(), point == "committed")
                    self.assertEqual(sample.read_bytes(), b"keep")
                    self.assertFalse((prefix/"share/disktwin/pending.json").exists())

    def test_catalogue(self):
        def release(tag, candidate=False, draft=False):
            asset = dict(id=1, size=240, name="disktwin.py", state="uploaded")
            return dict(id=29, tag_name=tag, draft=draft, prerelease=candidate, assets=[asset])
        first = [release("v10.0.0")] * 97 + [release("disktwin-v0.4.0-rc.1", True),
                                          release("disktwin-v0.3.0"), release("disktwin-v9.0.0", draft=True)]
        second = [release("disktwin-v0.4.0"), release("disktwin-v0.10.0-rc.1", True)]

        def page(req, timeout):
            self.assertLess(timeout, 60)
            return io.BytesIO(json.dumps(first if req.full_url.endswith("page=1") else second).encode())

        args = setup.arguments(["update", "--online"], dt.MAINTENANCE)
        with patch("urllib.request.urlopen", side_effect=page):
            self.assertEqual(setup.published(args)[1]["tag"], "disktwin-v0.4.0")
            args.channel = "candidate"
            self.assertEqual(setup.published(args)[1]["tag"], "disktwin-v0.10.0-rc.1")
            second[-1]["assets"] *= 2
            with self.assertRaises(setup.Blocked):
                setup.published(args)
            second[-1]["assets"].clear()
            with self.assertRaises(setup.Blocked):
                setup.published(args)
        with patch("urllib.request.urlopen", side_effect=TimeoutError), self.assertRaises(TimeoutError):
            setup.published(args)

    def test_no_network(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError), \
             patch("socket.getaddrinfo", side_effect=AssertionError):
            args = setup.arguments(["setup", "--offline"], dt.MAINTENANCE)
            payload, _ = setup.media(args, ROOT, dt.assemble)
            self.assertIn(b"DiskTwin", payload)
            args.interactive = True
            with patch("builtins.input", return_value="online"), self.assertRaises(setup.Blocked):
                setup.source_selection(args, Path(dt.__file__), True, False)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        sys.exit(stop_at(*sys.argv[1:]))
    unittest.main()
