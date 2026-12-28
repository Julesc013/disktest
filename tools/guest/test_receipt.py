"""Negative controls on disposable guest receipts. Never start a guest here."""
from copy import deepcopy
from pathlib import Path
import sys
from unittest import TestCase, main

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tools"))


class Receipt(TestCase):
    def test_complete_boot_sequence_and_admin_lifecycle(self):
        from guest_receipt import BATCHES, collect, validate, schedule, LIFECYCLE
        from hashlib import sha256
        from subprocess import check_output
        source, identity = check_output(["git","rev-parse","HEAD"],cwd=ROOT).decode().strip(), "122"
        rows = {}
        for batch in BATCHES:
            tokens = [("DISKTEST VERIFIED %s %s" % (mode,sha256(mode.encode()).hexdigest())).encode()
                      for mode in schedule(ROOT,batch)]
            if batch=="transport":
                tokens.insert(-1,LIFECYCLE.encode())
            def make(tokens):
                return collect(ROOT,source,identity,batch,b"\n".join(tokens)+b"\n")
            rows[batch] = make(tokens)
            for wrong in (tokens[:-1],tokens[::-1],tokens+tokens[:1],tokens+[b"DISKTEST VERIFIED broken"]):
                with self.assertRaises(ValueError):
                    make(wrong)
            if batch=="transport":
                with self.assertRaises(ValueError):
                    make([line for line in tokens if line!=LIFECYCLE.encode()])
        validate(ROOT,source,identity,rows)
        for branch, field, value in (("orders","commit","f"*40),("recovery","run","123"),
                ("transport","predecessor","f"*40),("recovery","boots",[]),
                ("transport","admin",False),("orders","scope","physical"),
                ("transport","log_sha256",""),("orders","schema",True)):
            damaged = deepcopy(rows)
            damaged[branch][field] = value
            with self.assertRaises(ValueError):
                validate(ROOT,source,identity,damaged)


if __name__=="__main__":
    main()
