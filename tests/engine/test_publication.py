"""Checkout-only verification of guest evidence and candidate release inputs."""
from pathlib import Path
import contextlib
import hashlib
import io
import sys
from tempfile import TemporaryDirectory
import unittest


class Publication(unittest.TestCase):
    def test_publication_cannot_accept_missing_duplicate_or_short_sas_receipts(self):
        root = Path(__file__).resolve().parents[2]
        sys.path.insert(0, str(root / "tools"))
        self.addCleanup(sys.path.pop, 0)
        import direct_publish as delivery
        from publish_historical import PublicationError
        with TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            base = Path(tmp)
            delivery.build(base)
            keys = [hashlib.sha256(p.read_bytes()).hexdigest() + "  /delivery/" + p.name
                    for p in base.iterdir()]
            keys.extend(delivery.WITNESSES)
            keys.extend(["Independent verification passed for sda 512 zero",
                         "Independent verification passed for sdb 4096 read"])
            sas = [f"Verified full SAS order sd{letter} {size * 1048576}"
                   for letter, size in zip("cdefghij", [132] + [128] * 7)]
            delivery.prepare(base / "correct", "\n".join(keys + sas))
            bad = [sas[:-1], sas[:-1] + [sas[1]], sas[:-1] + ["Verified full SAS order sdj 512"]]
            for i, records in enumerate(bad):
                with self.subTest(case=i), self.assertRaises(PublicationError):
                    delivery.prepare(base / f"bad-{i}", "\n".join(keys + records))
