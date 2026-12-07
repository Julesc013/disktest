"""Structured SCSI capacity controls: generated text and synthetic runner only."""
import copy
import io
import unittest
from unittest import mock

from disktest_core import command_builders, execution_flow, models, runtime_errors
from disktest_core import scsi_capacity, simulation, terminal_ui


def response(length=512, blocks=128, enabled=0, code=0, exponent=3, old=False):
    last = blocks - 1
    return "\n".join(("Read Capacity results:",
        "Protection: prot_en=%d, p_type=%d%s" % (enabled, code,
            "" if old else ", p_i_exponent=0" + (" [type %d protection]" % (code + 1) if enabled else "")),
        "Last %s=%d (0x%x), Number of logical blocks=%d" %
            ("logical block address" if old else "LBA", last, last, blocks),
        "Logical block length=%d bytes" % length,
        "Logical blocks per physical block%s=%d%s" %
            ("" if old else " exponent", exponent,
             " (log base 2) [actual=%d]" % (2**exponent) if old else
             " [so physical block length=%d bytes]" % (length * 2**exponent) if exponent else ""),
        "Lowest aligned %s=0" % ("logical block address" if old else "LBA"),
        "Hence:", "Device size: %d bytes, 0 MiB, 0 GB" % (blocks * length), ""))


def result(text, **options):
    values = dict(argv=["sg_readcap", "--long", "--readonly", "/dev/NOT-OPENED"],
                  returncode=0, stdout=text, actor_state="terminated")
    values.update(options)
    return models.CommandResult(**values)


class Capacity16Tests(unittest.TestCase):
    def test_legacy_and_modern_formats_preserve_exact_data_and_pi(self):
        for old in (False, True):
            for enabled, code, expected in ((0, 0, 0), (1, 0, 1), (1, 1, 2), (1, 2, 3)):
                with self.subTest(old=old, enabled=enabled, code=code):
                    observed = scsi_capacity.parse(result(response(enabled=enabled, code=code, old=old)))
                    self.assertEqual((observed.blocks, observed.logical_bytes, observed.physical_bytes),
                                     (128, 512, 4096))
                    self.assertEqual(observed.data_bytes, 65536)
                    self.assertEqual(observed.protection_type, expected)
                    self.assertEqual(observed.protection_enabled, bool(enabled))
                    self.assertEqual(observed.protection_interval_exponent, None if old else 0)

    def test_reject_incomplete_and_wrong_command_evidence(self):
        for options in ({"returncode": 1}, {"timed_out": True}, {"truncated": True},
                {"skipped": True}, {"interrupted": True}, {"actor_state": "unobserved"},
                {"stderr": "warning: retained output not trusted"},
                {"argv": ["sg_readcap", "--readonly", "/dev/NOT-OPENED"]}):
            with self.subTest(options=options), self.assertRaises(runtime_errors.CheckError):
                scsi_capacity.parse(result(response(), **options))

    def test_exact_arithmetic_duplicate_and_protection_contradictions_hold(self):
        raw = response(enabled=1)
        for text in (raw.replace("Number of logical blocks=128", "Number of logical blocks=127"),
                raw.replace("(0x7f)", "(0x7e)"),
                raw.replace("length=512 bytes", "length=0 bytes"),
                raw.replace("type 1 protection", "type 2 protection"),
                raw.replace("[so physical block length=4096 bytes]", "[so physical block length=8192 bytes]"),
                raw.replace("Device size: 65536 bytes", "Device size: 65535 bytes"),
                raw + "Logical block length=bad\n",
                response(length=4096, blocks=2**63)):
            with self.subTest(text=text), self.assertRaises(scsi_capacity.CapacityConflict):
                scsi_capacity.parse(result(text))

    def test_zero_exposure_and_unusual_native_length_remain_distinct(self):
        device = models.Device("/dev/NOT-OPENED", logical=520, physical=520, size=520*128,
            block_geometry={"size": 0, "logical": 512, "physical": 512},
            native_capacity={"size": 520*128, "logical": 520})
        original = copy.deepcopy(device)
        observations = scsi_capacity.compare(device, scsi_capacity.parse(result(response(length=520, exponent=0))))
        self.assertTrue(any("0 B" in note for note in observations["notes"]))
        self.assertTrue(observations["conflicts"])
        self.assertEqual(device, original)
        self.assertEqual(observations["capacity"]["data_bytes"], 520 * 128)

    def test_optional_success_with_conflicting_geometry_holds_active_scope(self):
        ui = terminal_ui.UI("never", io.StringIO())
        runner = simulation.SimRunner("sas-hdd", ui)
        device = runner.device
        device.block_geometry = {"size": device.size, "logical": device.logical, "physical": device.physical}
        config = models.Config()
        plan = execution_flow.Execution(device, config, runner, simulation.SimProbe(runner), ui)
        argv = next(a for a in command_builders.diagnostic_commands(device) if a[0] == "sg_readcap")
        observed = result(response(), argv=argv)
        if observed.stdout == "":
            self.fail("fixture has no capacity data")
        with mock.patch.object(runner, "run", return_value=observed), \
                self.assertRaises(runtime_errors.ReviewRequired):
            plan.optional(argv)
        self.assertTrue(plan.outcome.limitations)
        self.assertEqual(runner.payload_mutations, 0)


if __name__ == "__main__":
    unittest.main()
