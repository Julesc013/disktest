"""Negative controls on disposable guest receipts. Never start a guest here."""
from copy import deepcopy
from pathlib import Path
import sys
from unittest import TestCase, main

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tools"))


class Receipt(TestCase):
    def test_system_upgrade_checks_the_installed_version_at_every_boundary(self):
        from unittest.mock import patch
        import json
        from guest import installed
        sys.path.insert(0, str(ROOT/"source"))
        from disktest.version import VERSION

        old = "0.9.0-rc.19"
        sequence = (old,old,VERSION,VERSION,old,VERSION,VERSION,VERSION)
        def exercise(replies):
            observed = iter(replies)
            def invoke(*args):
                if args[-1]=="--version":
                    return "disktest "+next(observed)
                if "status" in args:
                    return json.dumps(dict(scope="system",products=[dict(version=VERSION)]))
                if "upgrade" in args:
                    return json.dumps(dict(status="preview",writes_performed=False))
                if args[-1]=="--json":
                    return json.dumps(dict(status="committed",verified=True,transaction="example",
                                           selected_products=[dict(storage_scope="system")]))
                if args[-1]=="--apply":
                    return "Status: unchanged sudo "+installed.ENTRY+" --demo"
                return installed.ENTRY+"\ndisktest "+VERSION
            with patch.object(installed,"manage") as manage, patch.object(installed,"invoke",invoke), \
                    patch.object(installed,"recover_entry"), patch("builtins.print"), patch.object(Path,"exists",return_value=False):
                installed.system_upgrade()
            self.assertEqual(manage.call_args_list[0].kwargs["installer"],"/bench/rc19/install.py")
            self.assertIsNone(next(observed,None))

        exercise(sequence)
        for index,wanted in enumerate(sequence):
            wrong = VERSION if wanted==old else old
            with self.subTest(index=index), self.assertRaises(AssertionError):
                exercise(sequence[:index]+(wrong,)+sequence[index+1:])

    def test_reopen_the_console_and_recalculate_each_boot_at_assembly(self):
        import json
        from hashlib import sha256
        from tempfile import TemporaryDirectory
        import guest_receipt as guest

        source, run, name = "b"*40,"402","transport"
        stream = bytearray()
        for mode in guest.schedule(ROOT,name):
            data = (mode+"\n"+(guest.LIFECYCLE+"\n" if mode=="sas" else "")+"DISKTEST GUEST PASS\n").encode()
            stream.extend(("DISKTEST BEGIN "+mode+"\n").encode()+data)
            stream.extend(("DISKTEST END "+mode+"\nsummary\nDISKTEST VERIFIED "+mode+" "+sha256(data).hexdigest()+"\n").encode())
        raw = bytes(stream)
        expected = guest.collect(ROOT,source,run,name,raw)
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            lane = base/("guest-"+name)
            lane.mkdir()
            console = lane/"console"
            metadata = lane/(name+".json")
            console.write_bytes(raw)
            metadata.write_text(json.dumps(expected))
            self.assertEqual(guest.replay(ROOT,base,source,run,name),expected)
            for altered in (raw+b"appended",raw.replace(b"peer\nDISKTEST GUEST",b"PEER\nDISKTEST GUEST"),
                            raw.replace(b"DISKTEST END sas",b"DISKTEST END peer")):
                console.write_bytes(altered)
                with self.assertRaises(ValueError):
                    guest.replay(ROOT,base,source,run,name)
            with self.assertRaises(ValueError):
                guest.collect(ROOT,source,run,name,raw.replace(b"GUEST PASS",b"GUEST FAIL",1))
            console.write_bytes(raw)
            wrong = deepcopy(expected)
            wrong["boots"][0][1] = "d"*64
            metadata.write_text(json.dumps(wrong))
            with self.assertRaises(ValueError):
                guest.replay(ROOT,base,source,run,name)
            metadata.write_text(json.dumps(expected))
            (lane/"extra").touch()
            with self.assertRaises(ValueError):
                guest.replay(ROOT,base,source,run,name)

    def test_complete_boot_sequence_and_admin_lifecycle(self):
        from guest_receipt import BATCHES, header, check, validate, schedule, LIFECYCLE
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
                record = dict(header(source,identity,batch),
                              log_sha256=sha256(b"".join(tokens)).hexdigest(),
                              boots=[line.decode().split()[2:] for line in tokens if line!=LIFECYCLE.encode()])
                check(ROOT,source,identity,batch,record)
                return record
            rows[batch] = make(tokens)
            for wrong in (tokens[:-1],tokens[::-1],tokens+tokens[:1],tokens+[b"DISKTEST VERIFIED broken"]):
                with self.assertRaises(ValueError):
                    make(wrong)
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
