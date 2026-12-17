"""Qualification files project one assessment; all targets are synthetic."""
import contextlib
import copy
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from disktest import engine
from disktest import execution_flow
from disktest import host
from disktest import log_backing
from disktest import models
from disktest import journal as journal_store
from disktest import process_supervision
from disktest import provenance
from disktest import reporting
from disktest import result_model
from disktest import runtime_errors
from disktest import terminal_ui
from support.paths import ROOT
from support.question_pty import QuestionPTY


class QualificationReports(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='disktest-qualification-')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def run_fixture(self, scenario='nvme-4kn', extra=()):
        # The invocation, including mandatory closure, owns result delivery.
        stream = io.StringIO()
        args = ['--simulate', scenario, '--job-checked', '--allow-destructive', '--yes',
                '--no-log', '--color', 'never', '--output', 'readable'] + list(extra)
        with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(io.StringIO()), \
                mock.patch.object(engine, "_run_main", wraps=engine._run_main) as invocation:
            code = engine._main(args)
        ui = invocation.call_args.args[1]
        return code, ui, getattr(ui, 'completed_execution', None)

    def test_new_private_report_matches_assessment_source_and_exact_coverage(self):
        destination = self.base / "qualification Ω's.json"
        code, ui, execution = self.run_fixture(extra=('--report', str(destination)))
        data = json.loads(destination.read_text())
        self.assertEqual((code, data['assessment']['exit_code']), (0, 0))
        self.assertEqual(data['assessment']['disposition'], result_model.outcome_assessment(execution.outcome).disposition)
        self.assertEqual(data['document_type'], 'disktest-qualification')
        self.assertEqual(data['schema_version'], 2)
        self.assertTrue(data['simulated'])
        self.assertEqual(stat.S_IMODE(destination.stat().st_mode), 0o600)
        self.assertEqual((destination.stat().st_uid, destination.stat().st_gid), (os.geteuid(), os.getegid()))
        source = data['runtime']['source_at_export']
        self.assertEqual(source['runtime_source_hashes']['run.py'], hashlib.sha256((ROOT / 'run.py').read_bytes()).hexdigest())
        self.assertEqual(source['runtime_source_hashes']['source/disktest/engine.py'], hashlib.sha256((ROOT / 'source/disktest/engine.py').read_bytes()).hexdigest())
        self.assertEqual(source['sha256'], source['runtime_tree_sha256'])
        self.assertIs(data['runtime']['source_sha256_unchanged_since_preflight'], True)
        self.assertEqual(data['target']['serial'], execution.device.serial)
        self.assertEqual(data['procedure']['approved_plan_sha256'], execution.base_config.approved_plan_digest)
        counts = data['coverage']['counts']
        self.assertTrue(all(type(value) is int for value in counts.values()))
        self.assertEqual(counts['read_bytes'], execution.device.size)
        self.assertEqual(counts['compared_bytes'], execution.outcome.compared_bytes)
        self.assertEqual(data['coverage']['intervals']['read'], [[0, execution.device.size]])
        self.assertGreater(len(data['observations']), 10)
        self.assertTrue(all(item['kind'] == 'synthetic' for item in data['observations']))
        self.assertEqual(len({item['id'] for item in data['observations']}), len(data['observations']))
        self.assertEqual(data['decision_id'], execution.decision['decision_id'])
        self.assertEqual(data['retention']['native_log']['state'], 'synchronized-and-closed')
        self.assertFalse(data['retention']['earlier_native_detail_unavailable'])
        self.assertFalse(data['retention']['full_native_bodies_embedded'])
        self.assertNotIn('document_type', ui.stream.getvalue())
        self.assertEqual(ui.report_delivery['sha256'], hashlib.sha256(destination.read_bytes()).hexdigest())
        self.assertIsNone(ui.log)
        self.assertTrue(execution.closed_debug.closed_cleanly)

    def test_failed_held_interrupted_transfer_and_pass_agree_with_real_cli(self):
        cases = (('sata-ssd', 0, 'pass'), ('medium-error', 2, 'fail-drive'),
                 ('crc-error', 3, 'error-connection'), ('cancel', 130, 'interrupted'),
                 ('emc-520', 4, 'stop-diagnostics'))
        for scenario, code, disposition in cases:
            with self.subTest(scenario=scenario):
                destination = self.base / (scenario + '.json')
                result = subprocess.run([sys.executable, '-B', str(ROOT / 'run.py'), '--simulate', scenario,
                    '--job-checked', '--allow-destructive', '--yes', '--no-log', '--output', 'readable', '--color', 'never',
                    '--report', str(destination)], text=True, capture_output=True, cwd=self.base, timeout=20)
                self.assertEqual(result.returncode, code, result.stdout[-1500:] + result.stderr)
                data = json.loads(destination.read_text())
                self.assertEqual((data['assessment']['disposition'], data['assessment']['exit_code']), (disposition, code))
                self.assertIn('Why:', result.stdout)
                self.assertIn('Report saved:', result.stdout)
                if code:
                    self.assertFalse(data['assessment']['disposition'] == 'pass')

    def test_default_and_doctor_machine_stream_create_no_qualification_file(self):
        code, ui, _ = self.run_fixture()
        self.assertEqual(code, 0)
        self.assertEqual(list(self.base.iterdir()), [])
        self.assertEqual(ui.report_delivery['status'], 'not-requested')
        path = self.base / 'not-a-doctor-export.json'
        def doctor(_ui, machine=False):
            self.assertTrue(machine)
            print(json.dumps({'document_type': 'existing-doctor-contract'}))
            return 0
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()), \
                mock.patch.object(host, 'doctor_report', side_effect=doctor) as call:
            with self.assertRaises(SystemExit) as rejected:
                engine.main(['--doctor-json', '--report', str(path)])
            self.assertEqual(rejected.exception.code, 2)
            call.assert_not_called()
            status = engine.main(['--doctor-json', '--no-log'])
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(out.getvalue()), {'document_type': 'existing-doctor-contract'})
        self.assertFalse(path.exists())

    def test_plan_only_has_no_exportable_assessment_or_created_file(self):
        path = self.base / 'plan.json'
        code, ui, execution = self.run_fixture(extra=('--plan-only', '--report', str(path)))
        self.assertEqual(code, 0)
        self.assertIsNone(execution)
        self.assertFalse(path.exists())
        self.assertIn('no qualification procedure executed', ' '.join(ui.stream.getvalue().split()))

    def test_preexisting_destination_blocks_before_mutation_and_is_unchanged(self):
        path = self.base / 'keep.json'
        path.write_bytes(b'EXISTING USER RECORD\n')
        code, ui, execution = self.run_fixture(extra=('--report', str(path)))
        self.assertEqual(code, 2)
        self.assertIsNone(execution)
        self.assertEqual(path.read_bytes(), b'EXISTING USER RECORD\n')
        self.assertIn('Report destination already exists', ' '.join(ui.stream.getvalue().split()))
        self.assertNotIn('  $ fio ', ui.stream.getvalue())

    def test_late_collision_keeps_cli_assessment_exit_and_the_existing_bytes(self):
        path = self.base / 'raced.json'
        original = execution_flow.execute
        def execute_then_collide(*args, **kwargs):
            outcome = original(*args, **kwargs)
            path.write_bytes(b'ARRIVED AFTER PREFLIGHT')
            return outcome
        with mock.patch.object(execution_flow, 'execute', side_effect=execute_then_collide):
            code, ui, execution = self.run_fixture(extra=('--report', str(path)))
        self.assertEqual(code, 0)
        self.assertEqual(result_model.outcome_assessment(execution.outcome).disposition, 'pass')
        self.assertEqual(ui.report_delivery['status'], 'failed')
        self.assertEqual(path.read_bytes(), b'ARRIVED AFTER PREFLIGHT')
        self.assertIn('assessed drive result is unchanged', ' '.join(ui.stream.getvalue().split()))

    def test_source_change_is_disclosed_without_reclassifying_the_drive(self):
        _, ui, execution = self.run_fixture()
        path = self.base / 'changed-source.json'
        execution.base_config.report_path = str(path)
        reporting.prepare_report_destination(execution.base_config, execution.device, execution.runner)
        observed = provenance.source_identity()
        changed = dict(observed, sha256='0' * 64)
        with mock.patch.object(provenance, 'source_identity', return_value=changed):
            delivery = reporting.save_qualification_report(execution, str(path))
        self.assertEqual(delivery['status'], 'saved')
        self.assertIs(json.loads(path.read_text())['runtime']['source_sha256_unchanged_since_preflight'], False)
        self.assertIn('source continuity is unverified', ' '.join(ui.stream.getvalue().split()))
        self.assertEqual(result_model.outcome_exit(execution.outcome), 0)

    def test_late_save_cannot_recreate_raw_output_or_query_again(self):
        _, ui, execution = self.run_fixture()
        history = copy.deepcopy(execution.runner.history)
        assessment = result_model.outcome_assessment(execution.outcome)
        path = self.base / 'late.json'
        with mock.patch.object(execution.runner, 'run', side_effect=AssertionError('A save issued a native query')):
            delivery = reporting.save_qualification_report(execution, str(path), late=True)
        self.assertEqual(delivery['status'], 'saved')
        report = json.loads(path.read_text())
        self.assertTrue(report['retention']['late_save'])
        self.assertFalse(report['retention']['earlier_native_detail_unavailable'])
        self.assertFalse(report['retention']['full_native_bodies_embedded'])
        self.assertIsNone(report['runtime']['source_before_execution'])
        self.assertEqual(execution.runner.history, history)
        self.assertIs(result_model.outcome_assessment(execution.outcome), assessment)

    def test_collision_and_symlink_destinations_never_overwrite(self):
        _, _, execution = self.run_fixture()
        existing = self.base / 'existing'
        existing.write_bytes(b'KEEP')
        linked = self.base / 'link.json'
        linked.symlink_to(existing)
        hard = self.base / 'hard.json'
        os.link(existing, hard)
        child = self.base / 'child'
        child.mkdir()
        alias = self.base / 'directory-link'
        alias.symlink_to(child, target_is_directory=True)
        for destination in (existing, linked, hard, alias / 'new.json'):
            with self.subTest(path=str(destination)):
                status = reporting.save_qualification_report(execution, str(destination), late=True)
                self.assertEqual(status['status'], 'failed')
                self.assertEqual(existing.read_bytes(), b'KEEP')
                self.assertFalse((child / 'new.json').exists())
        self.assertEqual(result_model.outcome_exit(execution.outcome), 0)

    def test_target_storage_rejection_precedes_file_creation(self):
        _, _, execution = self.run_fixture()
        path = self.base / 'target-storage.json'
        with mock.patch.object(log_backing, 'log_directory_guard', return_value=False):
            delivery = reporting.save_qualification_report(execution, str(path))
        self.assertEqual(delivery['status'], 'failed')
        self.assertFalse(path.exists())
        self.assertIn('not established separate', delivery['reason'])
        self.assertEqual(result_model.outcome_exit(execution.outcome), 0)

    def test_changed_parent_after_preflight_cannot_receive_the_old_request(self):
        _, _, execution = self.run_fixture()
        directory = self.base / 'parent'
        directory.mkdir()
        path = directory / 'report.json'
        execution.base_config.report_path = str(path)
        reporting.prepare_report_destination(execution.base_config, execution.device, execution.runner)
        directory.rename(self.base / 'old-parent')
        directory.mkdir()
        delivery = reporting.save_qualification_report(execution, str(path))
        self.assertEqual(delivery['status'], 'failed')
        self.assertFalse(path.exists())
        self.assertFalse((self.base / 'old-parent' / 'report.json').exists())
        self.assertIn('changed after preflight', delivery['reason'])

    def test_unknown_worker_custody_prevents_export_without_changing_assessment(self):
        _, _, execution = self.run_fixture()
        execution.runner.active = object()
        path = self.base / 'pending.json'
        before = result_model.outcome_assessment(execution.outcome)
        with mock.patch.object(process_supervision, 'supervised_io', side_effect=AssertionError('Export overlapped a worker')):
            delivery = reporting.save_qualification_report(execution, str(path))
        self.assertEqual(delivery['status'], 'failed')
        self.assertFalse(path.exists())
        self.assertIs(result_model.outcome_assessment(execution.outcome), before)

    def test_partial_write_and_sync_failure_are_delivery_failures_not_drive_failures(self):
        _, ui, execution = self.run_fixture()
        before = result_model.outcome_assessment(execution.outcome)
        original = journal_store.EvidenceLog._write_bytes_direct
        def partial(writer, data):
            original(writer, data[:32])
            raise OSError(errno.ENOSPC, 'synthetic report storage full')
        partial_path = self.base / 'partial.json'
        with mock.patch.object(reporting.QualificationFile, '_write_bytes_direct', partial):
            delivery = reporting.save_qualification_report(execution, str(partial_path))
        self.assertEqual(delivery['status'], 'failed')
        self.assertEqual(partial_path.stat().st_size, 32)
        self.assertIs(result_model.outcome_assessment(execution.outcome), before)
        sync_path = self.base / 'unsynced.json'
        with mock.patch.object(os, 'fsync', side_effect=OSError(errno.EIO, 'synthetic report sync failure')):
            delivery = reporting.save_qualification_report(execution, str(sync_path))
        self.assertEqual(delivery['status'], 'failed')
        self.assertTrue(sync_path.exists())
        self.assertEqual(result_model.outcome_exit(execution.outcome), 0)
        self.assertFalse(ui.log_failed)
        self.assertIn('assessed drive result is unchanged', ' '.join(ui.stream.getvalue().split()))

    def test_projection_uses_stable_assessment_and_rejects_fractional_coverage(self):
        _, _, execution = self.run_fixture()
        assessment = result_model.outcome_assessment(execution.outcome)
        execution.outcome.verdict = 'FAIL — unrelated friendly text change'
        report = reporting.qualification_report(execution, provenance.source_identity())
        self.assertEqual(report['assessment']['disposition'], 'pass')
        self.assertEqual(report['assessment']['exit_code'], 0)
        self.assertIs(result_model.outcome_assessment(execution.outcome), assessment)
        execution.outcome.read_bytes = 1.5
        with self.assertRaisesRegex(runtime_errors.CheckError, 'exact nonnegative integer'):
            reporting.qualification_report(execution, provenance.source_identity())

    def test_committed_export_does_not_consume_live_supplementary_facts(self):
        code, _, execution = self.run_fixture()
        self.assertEqual(code, 0)
        source = provenance.source_identity()
        original = reporting.qualification_report(execution, source)
        execution.outcome.warnings.append("AFTER CLOSE")
        execution.outcome.final_state = "AFTER CLOSE"
        execution.outcome.temperature_events.append({"injected": True})
        execution.runner.observation_events.append({"injected": True})
        first = original["observations"][0]["id"]
        execution.runner._terminal_observations[first]["kind"] = "AFTER CLOSE"
        execution.runner.state = "AFTER CLOSE"
        later = reporting.qualification_report(execution, source, late=True)
        for field in ("causes", "changes", "temperature_events", "observations",
                      "observation_events", "activity"):
            with self.subTest(field=field):
                self.assertTrue(later[field] == original[field], field + " changed after close")
        self.assertEqual(later["decision_id"], original["decision_id"])
        self.assertTrue(later["retention"]["late_save"])

    def test_detached_record_survives_execution_and_export_mutation(self):
        code, ui, execution = self.run_fixture()
        self.assertEqual(code, 0)
        record = execution.qualification_record
        decision = execution.decision["decision_id"]
        source = provenance.source_identity()
        ui.completed_execution = None
        del execution, ui
        first = record.project(source)
        self.assertEqual(first["decision_id"], decision)
        first["assessment"]["disposition"] = "edited"
        first["observations"].clear()
        first["runtime"]["source_at_export"].clear()
        second = record.project(source, late=True)
        self.assertEqual(second["assessment"]["disposition"], "pass")
        self.assertGreater(len(second["observations"]), 10)
        self.assertEqual(second["runtime"]["source_at_export"]["sha256"], source["sha256"])
        self.assertTrue(second["retention"]["late_save"])
        with self.assertRaises(AttributeError):
            record.decision_id = "0" * 64

    def test_record_cannot_be_transplanted_to_another_decision(self):
        _, _, first = self.run_fixture()
        _, _, second = self.run_fixture()
        self.assertNotEqual(first.decision["decision_id"], second.decision["decision_id"])
        from dataclasses import replace
        # Separate identity and content checks. Relabelling the exact same
        # bytes must fail even when their prepared digest still matches.
        for candidate in (first.qualification_record, replace(second.qualification_record,
                          decision_id=first.decision["decision_id"])):
            second.qualification_record = candidate
            with self.assertRaisesRegex(runtime_errors.CheckError, "decision"):
                reporting.qualification_report(second, provenance.source_identity())

    def test_optional_snapshot_limit_never_changes_the_committed_outcome(self):
        destination = self.base / "too-large.json"
        with mock.patch.object(reporting, "QUALIFICATION_MAX_BYTES", 32):
            code, ui, execution = self.run_fixture(extra=("--report", str(destination)))
        self.assertEqual(code, 0)
        self.assertEqual(execution.decision["result"]["verdict"], "PASS")
        self.assertEqual(ui.report_delivery["status"], "failed")
        self.assertIn("document limit", ui.report_delivery["reason"])
        self.assertFalse(destination.exists())
        with self.assertRaisesRegex(runtime_errors.CheckError, "document limit"):
            reporting.qualification_report(execution, provenance.source_identity())

    def test_details_replays_frozen_evidence_without_reassessment_or_second_result(self):
        code, ui, execution = self.run_fixture()
        self.assertEqual(code, 0)
        execution.outcome.warnings.append("INJECTED AFTER CLOSE")
        execution.outcome.final_state = "INJECTED AFTER CLOSE"
        execution.outcome.final_health["temperature"] = 999
        execution.runner.command_seconds = 123456.0
        seconds = execution.outcome.command_seconds
        original = copy.deepcopy(execution.decision)
        offset = len(ui.stream.getvalue())
        with mock.patch.object(ui, "result", wraps=ui.result) as display:
            execution.summary(details=True)
        text = ui.stream.getvalue()[offset:]
        self.assertTrue("Stage results" in text and "Health" in text)
        self.assertIn("Exact current coverage", text)
        self.assertNotIn("Completed work", text)
        self.assertFalse("INJECTED AFTER CLOSE" in text or "999C" in text)
        self.assertEqual(execution.outcome.command_seconds, seconds)
        display.assert_not_called()
        self.assertNotIn(original["decision_id"], text)
        self.assertEqual(execution.decision, original)

    def test_pending_and_damaged_record_cannot_supply_a_report(self):
        from dataclasses import replace
        _, _, execution = self.run_fixture()
        record = execution.qualification_record
        source = provenance.source_identity()
        with self.assertRaisesRegex(runtime_errors.CheckError, "before decision"):
            replace(record, decision_id="").project(source)
        execution.qualification_record = replace(record, contents=b"{}")
        with self.assertRaisesRegex(runtime_errors.CheckError, "changed after decision"):
            reporting.qualification_report(execution, source)

    def test_a_late_edit_to_order_or_final_health_cannot_relabel_a_pass(self):
        _, _, execution = self.run_fixture()
        source = provenance.source_identity()
        with mock.patch.object(execution.base_config, "order_ref", "ANOTHER"):
            with self.assertRaisesRegex(runtime_errors.CheckError, "changed after decision"):
                reporting.qualification_report(execution, source)
        execution.outcome.final_health["temperature"] = 99
        with self.assertRaisesRegex(runtime_errors.CheckError, "changed after decision"):
            reporting.qualification_report(execution, source)

    def test_change_drive_resets_report_destination_and_retained_export_context(self):
        config = models.Config(simulate='sata-hdd', report_path=str(self.base / 'first.json'))
        ui = terminal_ui.UI('never', io.StringIO(), log=journal_store.EvidenceLog())
        runner, probe = engine.new_target_runtime(config, ui)
        old = config._target_session_id
        reporting.prepare_report_destination(config, runner.device, runner)
        ui.completed_execution = object()
        new_runner, _probe = engine.change_target_session(config, ui, runner, probe)
        self.addCleanup(ui.log.close)
        self.assertIsNone(config.report_path)
        self.assertIsNone(config._report_preflight)
        self.assertIsNone(ui.completed_execution)
        self.assertNotEqual(config._target_session_id, old)
        self.assertIsNot(new_runner, runner)
        self.assertFalse((self.base / 'first.json').exists())

    def test_rc8_default_late_save_from_downloads_stays_in_verified_home(self):
        home, downloads = self.base / "verified home", self.base / "Downloads"
        home.mkdir()
        downloads.mkdir()
        statements = ("import os; import disktest.journal_setup as js; "
            "js.log_operator_identity=lambda: {'home':%r,'route':'ordinary-user','uid':os.geteuid(),'gid':os.getegid()}; "
            "os.chdir(%r); print('EXIT',d.main(['--simulate','sata-hdd','--interactive','--no-log','--color','never']),flush=True)"
            % (str(home), str(downloads)))
        process = QuestionPTY(self, statements, width=100)
        self.addCleanup(process.close)
        for token, answer in (('Device:', '1\r'), ('Does this model and serial', 'yes\r'),
                              ('Brand/OEM on the physical', '\r'), ('Are all these work-order', 'yes\r'),
                              ('Start this procedure', 'yes\r')):
            process.wait(token, seconds=20)
            process.send(answer)
        process.wait('Completed run', seconds=60)
        process.send('s\r')
        process.wait('Report destination')
        process.send('\r')
        process.wait('Report saved')
        process.wait('Completed run', count=2)
        process.send('s\r')
        process.wait('Save another report copy')
        process.send('\r')
        process.wait('Completed run', count=3)
        process.send('\r')
        process.wait('EXIT 0')
        reports = list(home.glob("*.qualification.json"))
        self.assertEqual(len(reports), 1)
        self.assertEqual(list(downloads.iterdir()), [])
        self.assertEqual(json.loads(reports[0].read_text())["assessment"]["disposition"], "pass")

    def test_real_keyboard_pty_can_save_retained_result_and_exit_without_new_work(self):
        path = self.base / "late PTY Ω.json"
        statements = 'print("EXIT",d.main(["--simulate","sata-hdd","--interactive","--no-log","--output","readable","--color","never"]),flush=True)'
        process = QuestionPTY(self, statements, width=80)
        self.addCleanup(process.close)
        for token, answer in (('Device:', '1\r'), ('Does this model and serial', 'yes\r'),
                              ('Brand/OEM on the physical', '\r'), ('Are all these work-order', 'yes\r'),
                              ('Start this procedure', 'yes\r')):
            process.wait(token, seconds=20)
            process.send(answer)
        process.wait('Completed run', seconds=60)
        process.send('s\r')
        process.wait('Report destination')
        process.send(str(path) + '\r')
        process.wait('Report saved')
        process.drain(.15)
        process.send('\r')
        process.wait('EXIT 0')
        process.wait('RESTORED True')
        report = json.loads(path.read_text())
        self.assertEqual(report['assessment']['disposition'], 'pass')
        self.assertTrue(report['retention']['late_save'])
        self.assertFalse(report['retention']['earlier_native_detail_unavailable'])
        self.assertEqual(process.text.count('Approved plan SHA256:'), 0)  # debug-only data stays off the readable screen.


if __name__ == '__main__':
    unittest.main()
