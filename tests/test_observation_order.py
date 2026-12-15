"""A12-14. Recheck post ordering without copying every old command payload."""
import unittest
from unittest.mock import patch

from disktest import completion_checks, observation_store, runtime_errors


class OrderEvidence(unittest.TestCase):
    def test_immutable_projection_matches_export_even_after_late_command(self):
        rows = [
            {"command_id": "before", "argv": ["dd"]},
            {"command_id": "health", "argv": ["smartctl", "-x"]},
            {"command_id": "passive", "argv": ["blockdev", "--getss"]},
            {"command_id": "later", "argv": ["sg_start"]},
        ]
        observations = observation_store.ObservationSnapshots({row["command_id"]: row for row in rows})
        for row in rows:
            observations._append_identifier(row["command_id"])
        detached = list(observations)
        detached[-1]["argv"][0] = "ignored"
        for removed in (True, False):
            expected = completion_checks.final_observation_order(rows, "health", detached=removed)
            self.assertEqual(expected, (2, 1 if removed else 4))
            with patch("copy.deepcopy", side_effect=AssertionError("Full observation copied")):
                self.assertEqual(completion_checks.final_observation_order(
                    observations, "health", detached=removed), expected)
        self.assertEqual(list(observations), rows)
        observations._append_identifier("health")
        with self.assertRaisesRegex(runtime_errors.CheckError, "Duplicate"):
            completion_checks.final_observation_order(observations, "health")
        with self.assertRaisesRegex(runtime_errors.CheckError, "absent"):
            completion_checks.final_observation_order(observations, "missing")

    def test_all_admitted_smart_start_forms_invalidate_earlier_health(self):
        from disktest import command_contracts, history_effects, recovery_control
        for options in (["-t", "short"], ["--test", "long"], ["--test=short"], ["-t=long"]):
            with self.subTest(options=options):
                argv = ["smartctl"] + options + ["/dev/sdz"]
                command_contracts.validate_command_contract(argv)
                rows = [{"command_id": "health", "argv": ["smartctl", "-x"]},
                        {"command_id": "start", "argv": argv}]
                self.assertEqual(completion_checks.final_observation_order(rows, "health"), (1, 2))
                self.assertEqual(history_effects._effect(argv), "firmware")
                self.assertIn("firmware", command_contracts.command_transcript_policy(argv)[1])
                with self.assertRaises(runtime_errors.CheckError):
                    recovery_control.validate_recovery_command(argv)
