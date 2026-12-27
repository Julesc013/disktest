"""W14-05/06 A26–A29. Fail at write, encode, verification and publication."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest import archive, diagnostics
from disktest.preferences import Preferences


def decoded(path):
    with path.open("rb") as data:
        codec = archive.Gzip() if path.suffix == ".gz" else archive.Zstd()
        return b"".join(codec.read(data))


def entries(path):
    return [json.loads(line)["data"] for line in decoded(path).splitlines()]


class Diagnostics(TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.defaults = Preferences(debug_directory=d.name)
        self.errors = StringIO()
        context = redirect_stderr(self.errors)
        context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)

    def run_once(self):
        with diagnostics.recording(self.defaults, "fixture") as trace:
            trace.event("status", message="Δ\n\x1b[31m")
            trace.code = 0
        return trace.path

    def interrupted(self, identity, schema):
        path = self.root/("session-%s.debug.jsonl" % identity)
        header = diagnostics._line(dict(event="open", seq=1, id=identity, schema=schema))
        path.write_bytes(header+b'{"seq":')
        path.chmod(0o600)
        return path

    def test_older_recovery_leaves_a_newer_session_and_its_encoder_alone(self):
        current = diagnostics.SCHEMA
        newer = self.interrupted("d"*32, current)
        stage = self.root/(".%s.%x.part" % (newer.name, newer.stat().st_ino))
        stage.write_bytes(b"newer encoder")
        stage.chmod(0o600)
        saved = newer.read_bytes()
        older = self.interrupted("c"*32, current-1)
        with patch.object(diagnostics,"SCHEMA",current-1), \
                patch.object(diagnostics,"_READABLE_SCHEMAS",tuple(range(1,current))):
            for attempt in range(2):
                fresh = self.run_once()
                self.assertEqual(entries(fresh)[-1]["code"], 0)
                self.assertEqual(newer.read_bytes(), saved)
                with self.subTest(attempt=attempt):
                    self.assertEqual(self.errors.getvalue(), "")
            self.assertFalse(older.exists())
            recovered, = self.root.glob(older.name+".*")
            self.assertEqual(entries(recovered)[-1]["event"], "interrupted")
            with newer.open("rb") as raw, self.assertRaisesRegex(ValueError,"unknown diagnostic schema"):
                list(diagnostics._blocks(raw,"d"*32))
            self.assertTrue(stage.exists())
            self.assertEqual(stage.read_bytes(), b"newer encoder")
        self.run_once()
        self.assertFalse(newer.exists())
        self.assertFalse(stage.exists())
        sealed, = self.root.glob(newer.name+".*")
        opening, torn = entries(sealed)
        self.assertEqual(opening["schema"], current)
        self.assertEqual((torn["event"],bytes.fromhex(torn["partial_hex"])), ("interrupted",b'{"seq":'))

    def test_invalid_schema_still_reports_damaged_input(self):
        raw = self.interrupted("b"*32, False)
        before = raw.read_bytes()
        self.run_once()
        self.assertIn("unknown diagnostic schema", self.errors.getvalue())
        self.assertEqual(raw.read_bytes(), before)

    def test_multiple_frames_and_absent_codec(self):
        for absent in (True, False):
            codec = archive.preferred()
            with patch.object(archive, "Zstd", side_effect=OSError if absent else None,
                              return_value=codec):
                with diagnostics.recording(self.defaults, "fixture") as log:
                    for i in range(140):
                        log.event("review", sample="0123456789"*1000, frame=i)
                    source = log.path
                    prefix = source.read_bytes()
                    self.assertEqual(log.number, 141)
                self.assertFalse(source.exists())
                self.assertEqual(log.path.suffix, ".gz" if absent else codec.suffix)
                data = decoded(log.path)
                self.assertEqual(data[:len(prefix)], prefix)
                rows = entries(log.path)
                self.assertEqual(rows[-1]["prefix_sha256"], sha256(prefix).hexdigest())
                self.assertEqual([r["seq"] for r in rows], list(range(1,143)))
                self.assertEqual(rows[-1]["dropped"], 0)
        self.assertEqual(self.errors.getvalue(), "")

    def test_no_sync_per_event_and_no_artificial_loss(self):
        with patch.object(os, "fdatasync", wraps=os.fdatasync) as sync:
            with diagnostics.recording(self.defaults, "small") as log:
                for i in range(100):
                    log.event("review", frame=i)
                log.event("large", body="a"*20000)
                self.assertEqual(sync.call_count, 1)
                log.last_sync -= diagnostics.SYNC_SECONDS
                log.event("clock")
                self.assertEqual(sync.call_count, 2)
            self.assertEqual(sync.call_count, 3)
        self.assertEqual(entries(log.path)[-1]["dropped"], 0)
        self.assertEqual(len(entries(log.path)[-3]["body"]), 20000)
        self.assertFalse(self.errors.getvalue())

    def test_corrupt_encoder_short_space_and_denied_publish_leave_sealed_input(self):
        for fault in ("corruption", "full", "link", "sync"):
            with self.subTest(fault=fault), patch.object(archive, "preferred", return_value=archive.Gzip()):
                if fault == "corruption":
                    failure = patch.object(archive.Gzip, "compress", return_value=archive.gzip.compress(b"wrong"))
                elif fault == "full":
                    failure = patch.object(archive.Gzip, "compress", side_effect=OSError("full"))
                elif fault == "link":
                    failure = patch.object(os, "link", side_effect=PermissionError("denied"))
                else:
                    failure = patch.object(os, "fsync", side_effect=[None, OSError("sync")])
                with failure:
                    source = self.run_once()
                self.assertTrue(source.is_file())
                self.assertEqual(source.suffix, ".jsonl")
                prefix = source.read_bytes()
                self.assertEqual(json.loads(prefix.splitlines()[-1])["data"]["event"], "close")
                self.assertFalse(list(self.root.glob("*.part")))
                self.run_once()
                self.assertFalse(source.exists())
                self.assertEqual(decoded(Path(str(source)+".gz")), prefix)

    def test_existing_conflict_is_never_replaced_and_matching_publication_is_idempotent(self):
        with diagnostics.recording(self.defaults, "fixture") as log:
            existing = Path(str(log.path)+".gz")
            existing.write_bytes(b"unrelated")
            existing.chmod(0o600)
        self.assertEqual(existing.read_bytes(), b"unrelated")
        self.assertTrue(log.path.exists())
        self.assertIn("Archive incomplete", self.errors.getvalue())
        existing.write_bytes(archive.gzip.compress(log.path.read_bytes()))
        inode, before = existing.stat().st_ino, existing.read_bytes()
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda _: self.run_once(), range(2)))
        self.assertFalse(log.path.exists())
        self.assertEqual((existing.stat().st_ino, existing.read_bytes()), (inode, before))

    def test_live_writer_symlinks_and_other_users_files_are_ignored(self):
        with diagnostics.recording(self.defaults, "fixture") as log:
            alias = self.root/("session-" + "f"*32 + ".debug.jsonl")
            alias.symlink_to(log.path)
            other = self.root/("session-" + "a"*32 + ".debug.jsonl")
            other.write_bytes(b"other")
            other.chmod(0o644)
            before = log.path.read_bytes()
            self.run_once()
            self.assertEqual(log.path.read_bytes(), before)
            self.assertTrue(alias.is_symlink())
            self.assertEqual(other.read_bytes(), b"other")
        self.assertFalse(self.errors.getvalue())

    def test_process_death_during_append_encode_and_publication(self):
        source = Path(__file__).resolve().parents[2]/"source"
        client = """import os, signal, sys
sys.path.insert(0, sys.argv[1])
from disktest import diagnostics, archive
from disktest.preferences import Preferences
def die(*args, **kwargs):
    os.kill(os.getpid(), signal.SIGKILL)
phase = sys.argv[3]
if phase == "idle":
    diagnostics.time.monotonic = lambda: 0
with diagnostics.recording(Preferences(debug_directory=sys.argv[2]), "drop") as trace:
    trace.event("checkpoint", ticket=41)
    if phase == "idle":
        for n in range(1,2*diagnostics.ACTIVITY_BATCH+6):
            trace.activity(dict(ordinal=n, idle=True, ticket=42), ["quiet"])
        die()
    if phase == "torn":
        trace.raw.write(b'{"seq":')
        die()
    if phase == "encoder":
        archive.Gzip.compress = die
        archive.preferred = archive.Gzip
    if phase == "link":
        link = os.link
        def stop(*args, **kwargs):
            link(*args, **kwargs)
            die()
        os.link = stop
"""
        for phase in ("torn", "encoder", "link", "idle"):
            with self.subTest(phase=phase):
                outcome = subprocess.run([sys.executable, "-IBS", "-c", client, source, self.root, phase],
                                         capture_output=True, timeout=15)
                self.assertEqual(outcome.returncode, -signal.SIGKILL, outcome.stderr)
                raw, = self.root.glob("*.debug.jsonl")
                before = raw.read_bytes()
                self.run_once()
                self.assertFalse(raw.exists(), self.errors.getvalue())
                self.assertFalse(list(self.root.glob("*.part")))
                result, = self.root.glob(raw.name + ".*")
                rows = entries(result)
                self.assertEqual(rows[1]["ticket"], 41)
                if phase == "idle":
                    # A crash cannot attest the four still buffered calls.
                    self.assertTrue(decoded(result).startswith(before))
                    self.assertEqual(rows[-1]["event"],"interrupted")
                    pending = list(diagnostics.expand_activity(rows))
                    self.assertEqual([w["ordinal"] for w,_,_ in pending],
                                     list(range(1,2*diagnostics.ACTIVITY_BATCH+2)))
                    self.assertTrue(all(log==["quiet"] and wire is None for _,log,wire in pending))
                elif phase == "torn":
                    self.assertEqual(rows[-1]["event"], "interrupted")
                    self.assertEqual(bytes.fromhex(rows[-1]["partial_hex"]), b'{"seq":')
                    self.assertTrue(decoded(result).startswith(before.rsplit(b"\n", 1)[0]))
                else:
                    self.assertEqual(decoded(result), before)
        self.assertEqual(self.errors.getvalue(), "")

    def test_exception_survives_and_corrupt_intermediate_input_is_not_deleted(self):
        with self.assertRaisesRegex(RuntimeError, "provider"):
            with diagnostics.recording(self.defaults, "fixture") as log:
                raise RuntimeError("provider")
        rows = entries(log.path)
        self.assertEqual(rows[-2]["kind"], "RuntimeError")
        self.assertIsNone(rows[-1]["code"])
        with diagnostics.recording(self.defaults, "fixture") as damaged:
            damaged.event("before")
            path = damaged.path
            path.write_bytes(path.read_bytes().replace(b"before", b"after!"))
        self.assertTrue(path.exists())
        self.assertIn("damaged diagnostic", self.errors.getvalue())

    def test_own_digest_protects_close_even_without_a_json_reparse(self):
        with patch.object(diagnostics, "_blocks", side_effect=AssertionError("unexpected reparse")):
            fresh = self.run_once()
            self.assertIn(fresh.suffix, (".gz", ".zst"))
        with diagnostics.recording(self.defaults, "fixture") as log:
            raw = log.path
            moved = raw.with_suffix(".old")
            raw.rename(moved)
            raw.write_bytes(b"unrelated")
            raw.chmod(0o600)
        self.assertIn("path changed", self.errors.getvalue())
        self.run_once()
        self.assertEqual(raw.read_bytes(), b"unrelated")
        self.assertEqual(json.loads(moved.read_bytes().splitlines()[-1])["data"]["event"], "close")
