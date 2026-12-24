"""Offline transfer records must agree with their independently priced geometry."""
from copy import deepcopy
import unittest

from tools import transfer_controls as checks

MIB = 1 << 20
GIB = 1 << 30


class TransferReceipts(unittest.TestCase):
    def test_all_six_station_windows_match_the_independent_release_matrix(self):
        from dataclasses import replace
        from disktest.workshop import _rules
        from .measure_capacity import CASES, HDD, measure

        self.assertEqual({size for size,_,_ in CASES},set(checks.CASES))
        for size,unit,rate in CASES:
            with self.subTest(size=size):
                target = replace(HDD,blocks=size//unit,logical=unit,physical=unit)
                _,interval = _rules(target)
                self.assertEqual((unit,rate,interval//GIB),checks.CASES[size])
                self.assertEqual(interval%GIB,0)

        # 36 decimal TB reaches the preferred ceiling. Reject even an internally
        # consistent receipt describing the superseded 1 GiB policy.
        size = 36*10**12
        for mode in ("read","write","verify"):
            row = measure(size,4096,200*10**6,mode)
            self.assertEqual(checks.capacity(row),(size,mode))
            self.assertEqual(row["interval_bytes"],32*GIB)
            self.assertTrue(all(n==1048 for n in row["checkpoints"].values()))
            old_count = -(-size//GIB)
            old_records = old_count*{"read":1,"write":3,"verify":4}[mode]
            old = dict(row,interval_bytes=GIB,calls_per_full_interval=1 if mode=="write" else 16,
                       checkpoints=dict.fromkeys(row["checkpoints"],old_count),
                       journal_estimate=checks.FIXED[mode]+checks.RECORD*old_records)
            for bad in (old,dict(row,principal_bytes=row["principal_bytes"]-4096),
                        dict(row,checkpoints=dict.fromkeys(row["checkpoints"],1047))):
                with self.subTest(mode=mode), self.assertRaises(ValueError):
                    checks.capacity(bad)

    def test_single_block_above_64_pib_cannot_be_rounded_off(self):
        from .measure_capacity import measure
        size = (64<<50)+4096
        row = dict(capacity_bytes=size, interval_bytes=513*GIB, logical=4096,
                   workload="verify", result="PASS", principal_bytes=2*size,
                   calls_per_full_interval=8208, checkpoints=dict(pattern=130817,readback=130817),
                   journal_estimate=546319840, simulated_bytes_per_second=10**10, simulated_seconds=14411529,
                   elapsed_s=5.5,cpu_s=4.0)
        for good in (row,measure(24*10**6,512,10**6,"read")):
            checks.capacity(good)
        for edit in (dict(result="FAIL"),dict(principal_bytes=2*size-8192),dict(interval_bytes=512*GIB),
                     dict(checkpoints=dict(pattern=130817)),dict(logical=512),dict(journal_estimate=1),
                     dict(calls_per_full_interval=513),dict(simulated_seconds=0),dict(cpu_s=-1),
                     dict(elapsed_s=float("inf"))):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                checks.capacity(dict(row,**edit))

    def test_no_borrowed_leg_or_single_thread_claim_can_substitute_for_byte_counts(self):
        leg = dict(method="pattern", calls=4, pwritev=4, data_bytes=64*MIB, max_call=16*MIB,
                   cpu_s=0.25,wall_s=0.32,longest_s=0.2,require_idle=4,check_dispatch=4,_inventory=10,
                   verify=5,fsync=2,off_target_flush=2)
        row = dict(mib=64, request_mib=16, workload="verify", rep=1, extra_tasks=0, threads=1,
                   principal_bytes=64*MIB, order_s=1.2,peak_kib=65536,sas_commands=47,pulses=6,
                   tickets=[leg,dict(leg,method="readback",preadv=4,pwritev=0,
                                     verify=1,fsync=1,off_target_flush=1)])
        checks.requests(row)
        for key,value in (("calls",3),("data_bytes",64*MIB-4096),("method","pattern"),
                          ("max_call",64*MIB),("preadv",True),("pwritev",1),
                          ("_inventory",0),("check_dispatch",0),("require_idle",3),("verify",False),
                          ("wall_s",float("nan")),("longest_s",0.5),("off_target_flush",0),
                          ("target_flush",False),("target_flush",0.0)):
            wrong = deepcopy(row)
            wrong["tickets"][1][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                checks.requests(wrong)
        for edit in (dict(threads=True),dict(threads=2),dict(tickets=[leg]),dict(principal_bytes=0),
                     dict(order_s=-100),dict(order_s=0.6),dict(sas_commands=0),dict(peak_kib=-1)):
            with self.assertRaises(ValueError):
                checks.requests(dict(row,**edit))

    def test_a_repeated_correction_must_not_hide_a_missing_tail(self):
        length = 1088*MIB+4096
        good = dict(length=length,window=GIB,failure=GIB,principal=[[0,GIB],[GIB,length-GIB]],
                    corrections=[[GIB,64*MIB],[1088*MIB,4096]],comparison_bytes=length,
                    corrective_syncs=2,corrective_read_bytes=length-GIB,independent_check_bytes=length,
                    verified=True,grade="PASS")
        checks.repair(good)
        for edit in (dict(corrections=[[GIB,64*MIB],[GIB,4096]]),dict(verified=1),
                     dict(comparison_bytes=length-4096),dict(failure=False),dict(grade=None)):
            with self.assertRaises(ValueError):
                checks.repair(dict(good,**edit))

    def test_each_repair_needs_separate_integer_evidence_for_all_three_checks(self):
        tail = 64*MIB+4096
        length = GIB+tail
        for offset,corrections,read_bytes in (
                (None,[],0),
                (0,[[i*64*MIB,64*MIB] for i in range(16)],GIB),
                (GIB,[[GIB,64*MIB],[1088*MIB,4096]],tail)):
            old = dict(length=length,window=GIB,failure=offset,principal=[[0,GIB],[GIB,tail]],
                       corrections=corrections,comparison_bytes=length if offset==GIB else 0,
                       verified=True,grade="PASS")
            proof = dict(corrective_syncs=len(corrections),corrective_read_bytes=read_bytes,
                         independent_check_bytes=length)
            good = dict(old,**proof)
            self.assertEqual(checks.repair(good),offset)
            with self.subTest(offset=offset,legacy=True),self.assertRaises(ValueError):
                checks.repair(old)
            for name,value in proof.items():
                for replacement in (None,value+1,float(value),False):
                    altered = good.copy()
                    if replacement is None:
                        del altered[name]
                    else:
                        altered[name] = replacement
                    with self.subTest(offset=offset,name=name,replacement=replacement),self.assertRaises(ValueError):
                        checks.repair(altered)

    def test_reject_short_sparse_read_and_false_tool_timings(self):
        size = 48*10**9
        row = dict(capacity=size,unit=1024,read=size,requests=716,last=17162240,grade="PASS",
                   samples=[[0,1024],[size-1024,1024]],verified=True,allocated_bytes=24576,
                   seconds=40,cpu_seconds=31,peak_kib=100000)
        checks.sparse(row)
        for edit in (dict(requests=715),dict(last=64*MIB),dict(read=size-1024),
                     dict(samples=row["samples"][:1]),dict(verified=1),dict(cpu_seconds=True)):
            with self.subTest(edit=edit),self.assertRaises(ValueError):
                checks.sparse(dict(row,**edit))
        from .measure_streams import arguments
        stream = dict(tool="dd",size=64*MIB,block=8*MIB,commands=[
            dict(argv=["dd"]+arguments("dd",mode,64*MIB,8*MIB),result=0,expect_error=None,
                 seconds=0.1,output_sha256="a"*64) for mode in ("write","read")])
        checks.stream(stream)
        for bad in (float("nan"),float("inf"),-1,True,None):
            stream["commands"][0]["seconds"] = bad
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                checks.stream(stream)
