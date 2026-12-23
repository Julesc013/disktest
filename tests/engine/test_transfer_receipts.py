"""Offline transfer records must agree with their independently priced geometry."""
from copy import deepcopy
import unittest

from tools import transfer_controls as checks

MIB = 1 << 20
GIB = 1 << 30


class TransferReceipts(unittest.TestCase):
    def test_single_block_above_64_pib_cannot_be_rounded_off(self):
        from .measure_capacity import measure
        size = (64<<50)+4096
        row = dict(capacity_bytes=size, interval_bytes=513*GIB, logical=4096,
                   workload="verify", result="PASS", principal_bytes=2*size,
                   calls_per_full_interval=8208, checkpoints=dict(pattern=130817,readback=130817),
                   journal_estimate=546319840, simulated_bytes_per_second=10**10, simulated_seconds=14411529)
        for good in (row,measure(24*10**6,512,10**6,"read")):
            checks.capacity(good)
        for edit in (dict(result="FAIL"),dict(principal_bytes=2*size-8192),dict(interval_bytes=512*GIB),
                     dict(checkpoints=dict(pattern=130817)),dict(logical=512),dict(journal_estimate=1),
                     dict(calls_per_full_interval=513),dict(simulated_seconds=0)):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                checks.capacity(dict(row,**edit))

    def test_no_borrowed_leg_or_single_thread_claim_can_substitute_for_byte_counts(self):
        leg = dict(method="pattern", calls=4, pwritev=4, data_bytes=64*MIB, max_call=16*MIB)
        row = dict(mib=64, request_mib=16, workload="verify", rep=1, extra_tasks=0, threads=1,
                   principal_bytes=64*MIB, tickets=[leg,dict(leg,method="readback",preadv=4,pwritev=0)])
        checks.requests(row)
        for key,value in (("calls",3),("data_bytes",64*MIB-4096),("method","pattern"),
                          ("max_call",64*MIB),("preadv",True),("pwritev",1)):
            wrong = deepcopy(row)
            wrong["tickets"][1][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                checks.requests(wrong)
        for edit in (dict(threads=True),dict(threads=2),dict(tickets=[leg]),dict(principal_bytes=0)):
            with self.assertRaises(ValueError):
                checks.requests(dict(row,**edit))

    def test_a_repeated_correction_must_not_hide_a_missing_tail(self):
        length = 1088*MIB+4096
        good = dict(length=length,window=GIB,failure=GIB,principal=[[0,GIB],[GIB,length-GIB]],
                    corrections=[[GIB,64*MIB],[1088*MIB,4096]],comparison_bytes=length,
                    verified=True,grade="PASS")
        checks.repair(good)
        for edit in (dict(corrections=[[GIB,64*MIB],[GIB,4096]]),dict(verified=1),
                     dict(comparison_bytes=length-4096),dict(failure=False),dict(grade=None)):
            with self.assertRaises(ValueError):
                checks.repair(dict(good,**edit))
