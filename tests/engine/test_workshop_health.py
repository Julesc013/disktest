"""W14-03 / B05. Public fixtures with invented values for observed log shapes."""
from dataclasses import replace
from pathlib import Path
import unittest
from unittest.mock import Mock

from disktest import health
from disktest.assessment import assess
from disktest.model import Completion
from .bench import Bench
from .test_health import response


def scsi(pending=0, verify=0):
    return {"device": {"protocol": "SCSI"}, "smart_status": {"passed": True},
            "scsi_grown_defect_list": 0, "scsi_pending_defects": {"count": pending},
            "scsi_error_counter_log": {op: {"total_uncorrected_errors": count}
                                       for op, count in (("read", 0), ("write", 0), ("verify", verify))}}


def ata(used, valid=True):
    row = {"offset": 8, "name": "Percentage Used Endurance Indicator",
           "value": used, "flags": {"valid": valid, "normalized": False}}
    return {"device": {"protocol": "ATA"}, "smart_status": {"passed": True},
            "ata_device_statistics": {"pages": [{"number": 7, "table": [row]}]},
            "ata_pending_defects_log": {"count": 0},
            "ata_smart_attributes": {"table": [{"id": key, "raw": {"value": 0}}
                                               for key in (5, 198, 233)]}}


class WorkshopHealth(unittest.TestCase):
    def setUp(self):
        station = Bench()
        station.image = Path("sdexample")
        self.disk = replace(station.resolve("fictional"), medium="SSD", transport="ata")

    def parse(self, data, phase="initial"):
        return health.parse_health(self.disk, response(data, 4), phase, 0, 0)

    def grade(self, first, last):
        return assess(verified=True, requested=10, confirmed=10,
                      observations=[self.parse(first), self.parse(last, "final")]).grade

    def test_pending_is_not_clean_on_either_family(self):
        for page, key in ((scsi(), "scsi_pending_defects"), (ata(3), "ata_pending_defects_log")):
            with self.subTest(key=key):
                self.assertEqual(self.grade(page, page), "PASS")
                problem = {**page, key: {"count": 2}}
                self.assertIsNone(self.grade(page, problem))

    def test_verify_counter_is_compared_like_read_and_write(self):
        self.assertEqual(self.grade(scsi(verify=1), scsi(verify=1)), "PASS")
        self.assertEqual(self.grade(scsi(), scsi(verify=1)), "FAIL")
        self.assertIsNone(self.grade(scsi(verify=1), scsi()))

    def test_standard_ata_endurance_is_not_a_vendor_specific_attribute(self):
        self.assertEqual(self.parse(ata(0)).fields.get("percentage_used"), 0)
        self.assertEqual(self.grade(ata(99), ata(100)), "FAIL")
        for invalid in (ata(100, False), ata(True), ata(-1), ata(256)):
            self.assertIn("percentage_used", self.parse(invalid).gaps)
            self.assertFalse(self.parse(invalid).adverse_evidence)

    def test_normalized_ata_statistic_cannot_supply_a_raw_percent(self):
        # W14-03 / B05. A reported zero on a different scale must remain unknown.
        for used in (0, 100):
            with self.subTest(used=used):
                raw = ata(used)
                normalized = ata(used)
                row = normalized["ata_device_statistics"]["pages"][0]["table"][0]
                row["flags"].update(normalized=True, value=224)
                self.assertEqual(self.parse(raw).fields["percentage_used"], used)
                snapshot = self.parse(normalized)
                self.assertNotIn("percentage_used", snapshot.fields)
                self.assertIn("percentage_used", snapshot.gaps)
                self.assertFalse(snapshot.adverse_evidence)
                result = assess(verified=True, requested=10, confirmed=10,
                                observations=[snapshot, self.parse(normalized, "final")])
                self.assertEqual(result.grade, "PASS")
                self.assertTrue(any("missing critical values: percentage_used" in text
                                    for text in result.reasons))
                self.assertEqual(self.grade(raw, raw), "FAIL" if used == 100 else "PASS")

    def test_conflicting_pending_counts_never_grant_a_pass(self):
        data = ata(8)
        data["ata_smart_attributes"]["table"].append({"id": 197, "raw": {"value": 2}})
        self.assertTrue(self.parse(data).conflicts)
        self.assertIsNone(self.grade(data, data))

    def test_targeted_ata_query_only_when_the_generic_page_has_gaps(self):
        full = ata(65)
        partial = {k: v for k, v in full.items() if k != "ata_device_statistics"}
        for start, count in ((full, 1), (partial, 2)):
            commands = Mock(end=False)
            commands.run.side_effect = [response(start), response(full)]
            snapshot = health.observe(self.disk, "initial", 0, commands)
            self.assertEqual(commands.run.call_count, count)
            self.assertEqual(snapshot.fields["percentage_used"], 65)
            self.assertFalse(snapshot.gaps)
            if count == 2:
                self.assertEqual(commands.run.call_args.args[0][0], "smartctl")
                self.assertEqual(commands.run.call_args.args[0][-1], "sdexample")

    def test_json_access_problem_survives_an_empty_health_page(self):
        data = {"smartctl": {"messages": [
            {"severity": "error", "string": "fictional transport rejected the request"},
            {"severity": "info", "string": "unrelated detail"}]}}
        commands = Mock(end=False)
        commands.run.side_effect = [response(data, 2),
                                    response({}, 2), response({}, 2)]
        snapshot = health.observe(self.disk, "initial", 0, commands)
        text = " ".join(call.args[0] for call in commands.log.say.call_args_list)
        self.assertIn("fictional transport rejected the request", text)
        self.assertNotIn("unrelated detail", text)
        self.assertFalse(snapshot.fields)
        self.assertFalse(snapshot.adverse_evidence)

    def test_read_log_error_retains_available_values_and_real_failing_status(self):
        # B05. An optional READ LOG error can coexist with usable SMART data.
        data = ata(22)
        data["smartctl"] = {"messages": [{"severity": "error",
                                          "string": "READ LOG failed with Input/output error"}]}
        for code in (4, 4 | 8):
            with self.subTest(code=code):
                commands = Mock(end=False)
                commands.run.return_value = response(data, code)
                snapshot = health.observe(self.disk, "initial", 0, commands)
                self.assertEqual(snapshot.fields["percentage_used"], 22)
                self.assertEqual(snapshot.status_bits, code)
                self.assertEqual(bool(snapshot.adverse_evidence), bool(code & 8))
                self.assertTrue(any("READ LOG failed" in call.args[0]
                                    for call in commands.log.say.call_args_list))

    def test_a_fallback_must_not_hide_smart_warning_bits(self):
        partial = {"device": {"protocol": "ATA"}, "smart_status": {"passed": True}}
        commands = Mock(end=False)
        commands.run.side_effect = [response(partial, 0), response(ata(3), 64)]
        snapshot = health.observe(self.disk, "initial", 0, commands)
        self.assertEqual(snapshot.status_bits, 64)

    def test_generic_scsi_is_followed_by_one_targeted_ssd_or_defects_query(self):
        # smartctl -a does not include SCSI defects or SSD endurance logs.
        generic = scsi()
        del generic["scsi_pending_defects"]
        for medium in ("HDD", "SSD"):
            commands = Mock(end=False)
            extra = {"device": {"protocol": "SCSI"}, "scsi_pending_defects": {"count": 1}}
            if medium == "SSD":
                extra["scsi_percentage_used_endurance_indicator"] = 100
            commands.run.side_effect = [response(generic), response(extra)]
            disk = replace(self.disk, medium=medium, transport="sas")
            reading = health.observe(disk, "initial", 0, commands)
            self.assertEqual(commands.run.call_count, 2)
            argv = commands.run.call_args.args[0]
            self.assertEqual(argv[0], "smartctl")
            self.assertIn("defects", argv)
            self.assertEqual("ssd" in argv, medium == "SSD")
            self.assertEqual(reading.fields.get("pending"), 1)
            self.assertEqual(bool(reading.adverse_evidence), medium == "SSD")

    def test_unsupported_extra_scsi_page_keeps_existing_counters(self):
        generic = scsi(verify=7)
        del generic["scsi_pending_defects"]
        cmd = Mock(end=False)
        cmd.run.side_effect = [response(generic), response({}, 2)]
        disk = replace(self.disk, medium="HDD", transport="sas")
        result = health.observe(disk, "initial", 0, cmd)
        self.assertEqual(cmd.run.call_count, 2)
        self.assertEqual(result.fields["verify_uncorrected"], 7)
        self.assertNotIn("pending", result.fields)
        self.assertIn("pending defects", result.optional)

    def test_threshold_comparison_is_independent_of_page_boundaries(self):
        for split in (True, False):
            for spare, expected in ((1, "FAIL"), (10, "PASS")):
                values = {"critical_warning": 0, "media_errors": 0, "percentage_used": 3,
                          "available_spare": spare}
                if not split:
                    values["available_spare_threshold"] = 10
                commands = Mock(end=False)
                page = {"device": {"protocol": "NVMe"}, "nvme_smart_health_information_log": values}
                commands.run.side_effect = [response(page), Completion(
                    ("nvme", "smart-log"), 0, '{"spare_thresh":10}', "")]
                data = health.observe(replace(self.disk, transport="nvme"), "initial", 0, commands)
                result = assess(verified=True, requested=10, confirmed=10,
                                observations=[data, replace(data, phase="final")])
                self.assertEqual(result.grade, expected, (split, spare))

    def test_scsi_supplement_retains_counter_without_protocol_header(self):
        base = scsi()
        del base["scsi_pending_defects"]
        cmd = Mock(end=False)
        cmd.run.side_effect = [response(base), response({"scsi_pending_defects": {"count": 2},
                                   "scsi_percentage_used_endurance_indicator": 100})]
        snapshot = health.observe(replace(self.disk, transport="sas"), "initial", 0, cmd)
        self.assertEqual(snapshot.fields.get("pending"), 2)
        self.assertTrue(snapshot.adverse_evidence)

    def test_out_of_range_byte_fields_never_manufacture_a_drive_failure(self):
        for field, value in (("available_spare_threshold", 101), ("available_spare", 101),
                             ("percentage_used", 256), ("critical_warning", 257)):
            result = self.parse({"nvme_smart_health_information_log": {field: value}})
            self.assertNotIn(field, result.fields)
            self.assertFalse(result.adverse_evidence)
        self.assertFalse(self.parse({"device": {"protocol": "SCSI"},
                                     "scsi_percentage_used_endurance_indicator": 256}).adverse_evidence)
        self.assertTrue(self.parse({"nvme_smart_health_information_log": {
            "percentage_used": 0, "percent_used": 100}}).conflicts)

    def test_sg_logs_requires_complete_decimal_fields_and_finds_conflicts(self):
        def parse(text):
            reply = Completion(("sg_logs", "--page=3"), 0, "Total uncorrected errors = " + text, "")
            return health.parse_health(self.disk, reply, "initial", 1, 1)
        self.assertEqual(parse("0").fields["read_uncorrected"], 0)
        for raw in ("0x10", "3.98", "1oops", "-1"):
            self.assertFalse(parse(raw).fields)
        self.assertTrue(parse("0\nTotal uncorrected errors = 14").conflicts)

    def test_conflicting_duplicates_never_depend_on_their_order(self):
        for reverse in (True, False):
            data = ata(100 if reverse else 0)
            table = data["ata_device_statistics"]["pages"][0]["table"]
            table.append({**table[0], "value": 0 if reverse else 100})
            self.assertIsNone(self.grade(ata(0), data))
            data = ata(3)
            data["ata_smart_attributes"]["table"] = [
                {"id": 198, "raw": {"value": n}} for n in ((0, 2) if reverse else (2, 0))]
            self.assertIsNone(self.grade(ata(0), data))
            data["smart_status"]["passed"] = False
            self.assertEqual(self.grade(ata(0), data), "FAIL")

    def test_specific_scsi_fields_trigger_fallback_without_protocol_header(self):
        base = scsi()
        del base["device"], base["scsi_pending_defects"]
        cmd = Mock(end=False)
        cmd.run.side_effect = [response(base), response(scsi(pending=2))]
        disk = replace(self.disk, medium="HDD", transport="sas")
        snapshot = health.observe(disk, "final", 1, cmd)
        self.assertEqual(snapshot.fields.get("pending"), 2)

    def test_same_phase_conflict_removes_either_counter_before_grading(self):
        disk = replace(self.disk, transport="nvme")
        for first, second in ((3, 100), (100, 3)):
            cmd = Mock(end=False)
            cmd.run.side_effect = [
                response({"nvme_smart_health_information_log": {"percentage_used": first}}),
                Completion(("nvme", "smart-log"), 0, '{"percent_used":%d}' % second, "")]
            data = health.observe(disk, "initial", 0, cmd)
            self.assertIn("Conflicting percentage_used", data.conflicts)
            self.assertNotIn("percentage_used", data.fields)
            self.assertFalse(data.adverse_evidence)
            self.assertIsNone(assess(verified=True, requested=10, confirmed=10,
                              observations=[data, replace(data, phase="final")]).grade)

    def test_mmc_text_requires_one_consistent_in_range_byte_per_field(self):
        disk = replace(self.disk, transport="mmc", path=Path("mmcblk1"))
        for prefix in ("EXT_CSD_", ""):
            def report(*values):
                lines = [f"Pre EOL information [{prefix}PRE_EOL_INFO]: {v}" for v in values]
                lines.extend(f"Device lifetime [{prefix}DEVICE_LIFE_TIME_EST_TYP_{key}]: 0x01"
                             for key in ("A", "B"))
                cmd = Mock(end=False)
                cmd.run.side_effect = [response({}, 2), Completion(("mmc", "extcsd", "read"),
                                              0, "\n".join(lines), "")]
                return health.observe(disk, "final", 2, cmd)

            self.assertTrue(report("0x03").adverse_evidence)
            self.assertEqual(report("0x01", "0x01").fields["pre_eol"], 1)
            for pair in (("0x01", "0x03"), ("0x03", "0x01")):
                data = report(*pair)
                self.assertIn("Conflicting pre_eol", data.conflicts)
                self.assertNotIn("pre_eol", data.fields)
                self.assertFalse(data.adverse_evidence)
            for malformed in ("0x03oops", "0x13", "0x003", "0x00", "0x03.4"):
                data = report(malformed)
                self.assertIn("pre_eol", data.gaps)
                self.assertFalse(data.adverse_evidence)

    def test_repeated_json_key_never_makes_the_last_value_decisive(self):
        for first, second in ((99, 100), (100, 99), (99, 99)):
            raw = ('{"nvme_smart_health_information_log":{"critical_warning":0,'
                   '"media_errors":0,"available_spare":88,"available_spare_threshold":10,'
                   '"percentage_used":%d,"percentage_used":%d}}' % (first, second))
            reply = Completion(("smartctl", "-a", "-j"), 0, raw, "")
            page = health.parse_health(self.disk, reply, "final", 1, 1)
            if first == second:
                self.assertFalse(page.conflicts)
                self.assertEqual(page.fields["percentage_used"], 99)
            else:
                self.assertTrue(page.conflicts)
                self.assertNotIn("percentage_used", page.fields)
                self.assertFalse(page.adverse_evidence)
                self.assertEqual(page.fields.get("available_spare"), 88)
                self.assertIsNone(assess(verified=True, requested=10, confirmed=10,
                                  observations=[replace(page, phase="initial"), page]).grade)
        raw = '{"serial_number":"ONE","serial_number":"TWO","smart_status":{"passed":true}}'
        reply = Completion(("smartctl", "-i", "-j"), 0, raw, "")
        page = health.parse_health(replace(self.disk, serial=None), reply, "initial", 0, 0)
        self.assertIn("health identity mismatch", page.gaps)

    def test_containers_with_similar_values_of_different_types_are_not_identical(self):
        from itertools import permutations
        disk = replace(self.disk, medium="HDD", transport="sas")
        for a, b in (("false", "0"), ("true", "1"), ("false", "0.0")):
            for left, right in permutations((a, b)):
                raw = ('{"smart_status":{"passed":%s},"smart_status":{"passed":%s},'
                       '"scsi_grown_defect_list":0,"scsi_error_counter_log":{'
                       '"read":{"total_uncorrected_errors":0},"write":{"total_uncorrected_errors":0}}}'
                       % (left, right))
                page = health.parse_health(disk, Completion(("smartctl",), 0, raw, ""), "initial", 0, 0)
                self.assertTrue(page.conflicts, (left, right))
                self.assertNotIn("passed", page.fields)
                self.assertIsNone(assess(verified=True, requested=10, confirmed=10,
                                  observations=[page, replace(page, phase="final")]).grade)
                adverse = health.parse_health(disk, Completion(("smartctl",), 8, raw, ""), "initial", 0, 0)
                self.assertTrue(adverse.adverse_evidence)
        for tail, expect in (("false", True), ("0", False)):
            raw = ('{"ata_smart_attributes":{"table":[{"id":197,"raw":{"value":false}}]},'
                   '"ata_smart_attributes":{"table":[{"id":197,"raw":{"value":%s}}]}}' % tail)
            page = health.parse_health(disk, Completion(("smartctl",), 0, raw, ""), "final", 1, 1)
            self.assertEqual(not page.conflicts, expect)

    def test_duplicate_alias_and_canonical_name_exclude_the_same_counter(self):
        disk = replace(self.disk, transport="nvme")
        for field, alias, value in (("percentage_used", "percent_used", 100),
                                    ("available_spare", "avail_spare", 1),
                                    ("available_spare_threshold", "spare_thresh", 10)):
            for key in (field, alias):
                cmd = Mock(end=False)
                original = {"nvme_smart_health_information_log": {field: value}}
                raw = '{"%s":%d,"%s":%d}' % (key, value, key, value - 1)
                cmd.run.side_effect = [response(original), Completion(("nvme",), 0, raw, "")]
                page = health.observe(disk, "final", 1, cmd)
                self.assertIn("Conflicting " + field, page.conflicts)
                self.assertNotIn(field, page.fields)
                self.assertFalse(page.adverse_evidence)
