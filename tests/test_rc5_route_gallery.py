"""Route capture verifier checks semantic boundaries, not only artifact hashes."""
import json
import unittest
from verify_route_gallery_rc5 import verify_observation


class RouteObservationTests(unittest.TestCase):
    def test_machine_document_requires_single_document_and_no_target_access(self):
        valid = {"report_type": "host_capability_inventory", "target_accessed": False,
                 "operation_authorization": False}
        raw = json.dumps(valid).encode()
        self.assertEqual(verify_observation("doctor-json", 0, raw, b"diagnostic"), raw)
        for changed in (dict(valid, target_accessed=True), dict(valid, operation_authorization=True)):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                verify_observation("doctor-json", 0, json.dumps(changed).encode(), b"")
        with self.assertRaises(ValueError):
            verify_observation("doctor-json", 0, raw+raw, b"")

    def test_guard_refusal_must_use_declared_exit_and_stream(self):
        raw = b"DiskTest source is incomplete: extract the entire source bundle."
        self.assertEqual(verify_observation("source-incomplete", 125, b"", raw), raw)
        for status, out, err in ((0,b"",raw),(125,b"polluted",raw),(125,raw,b"")):
            with self.subTest(status=status,out=out), self.assertRaises(ValueError):
                verify_observation("source-incomplete",status,out,err)

    def test_inspect_must_not_start_workload(self):
        raw = b"SIMULATION\nNo qualification workload was started\n"
        verify_observation("inspect",0,raw,b"")
        with self.assertRaises(ValueError):
            verify_observation("inspect",0,raw+b"Stage 1/3",b"")
