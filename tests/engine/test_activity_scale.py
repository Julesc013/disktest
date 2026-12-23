"""W14-05/06 · A21/A28. Preserve every elapsed command time without copying pages."""
from dataclasses import replace
from hashlib import sha256
import json
from tempfile import TemporaryDirectory
from unittest import TestCase

from disktest.diagnostics import recording
from disktest.preferences import Preferences
from disktest.sas_capture import encode_reply
from disktest.simulation.direct_fixture import reply
from .test_diagnostics import entries
from .test_linux_station import QUIET, history, page, port


def batch(ordinal, *, payload=None, ticket=3, idle=True, corrupt=False):
    def encode(name, data, shift):
        return encode_reply(replace(reply(name,data),duration_ms=(ordinal*shift)%7))
    replies = (encode("request-sense",QUIET,2),encode("ports",page(port()),3))
    digest = sha256(json.dumps(replies,separators=(",",":")).encode("ascii")).hexdigest()
    witness = dict(ordinal=ordinal,ticket=ticket,scope="private",idle=idle,
                   evidence="a"*64 if corrupt else digest)
    log = encode("diagnostics",history() if payload is None else payload,1)
    return witness,log,replies


def record(inputs):
    with TemporaryDirectory() as home:
        with recording(Preferences(debug_directory=home),"idle") as trace:
            for witness,log,wire in inputs:
                trace.activity(witness,log,station=wire)
        return entries(trace.path)


class IdleDurations(TestCase):
    def test_time_only_changes_do_not_duplicate_three_native_pages(self):
        inputs = [batch(n) for n in range(1,513)]
        rows = record(inputs)
        self.assertLess(sum(e["event"]=="activity" for e in rows),10)
        self.assertLess(len(json.dumps(rows)),len(json.dumps(inputs))//8)
        from disktest.diagnostics import expand_activity
        self.assertEqual(list(expand_activity(rows)),json.loads(json.dumps(inputs)))

    def test_never_fold_content_or_ordinal_changes_busy_or_invalid_witnesses(self):
        inputs = [batch(1),batch(2,payload=b"changed"),batch(3,ticket=7),
                  batch(5),batch(6,corrupt=True),batch(7,idle=False),batch(8)]
        rows = record(inputs)
        self.assertEqual(len([e for e in rows if e["event"]=="activity"]),len(inputs))
