"""Reviewed options project the actual synthetic plan, never extra authority."""
import copy
import dataclasses
import io
import unittest
from unittest import mock

from disktest import models, operator_review, plan_model, runtime_errors, simulation, terminal_ui


class ReviewOptionFinishingTests(unittest.TestCase):
    @staticmethod
    def stream():
        return terminal_ui.UI("never", io.StringIO())

    @staticmethod
    def coverage(device, config):
        return {r.key: r for r in operator_review.settings_rows(config, device, ReviewOptionFinishingTests.stream())["coverage"]}

    def test_all_inventory_only_options_are_safe_to_visit(self):
        for scenario in ("sed-locked", "emc-520", "usb-limited"):
            with self.subTest(scenario=scenario):
                device = simulation.simulated_device(scenario)
                config = models.Config()
                self.assertEqual(plan_model.derive_policy(device, config).profile, "inventory")
                before = copy.deepcopy(config)
                ui = self.stream()
                # Actual UI question handling, then select disabled coverage,
                # navigate behavior and display, and return without approval.
                with mock.patch("builtins.input", side_effect=["1", "1", "0", "2", "0", "3", "0", "0"]):
                    operator_review.settings_menu(config, device, ui)
                self.assertEqual(config, before)
                output = " ".join(ui.stream.getvalue().split())
                self.assertIn("supported independent observations only", output)
                self.assertIn("No setting changed", output)
                self.assertIn("Run behaviour", output)
                self.assertIn("Display and recording", output)

    def test_preservation_ssd_preferences_never_grant_mutation(self):
        device = simulation.simulated_device("sata-ssd")
        config = models.Config(preserve_data=True)
        before = copy.deepcopy(config)
        rows = self.coverage(device, config)
        for key in ('sample_bytes', 'scratch_bytes', 'discard'):
            with self.subTest(field=key):
                self.assertFalse(rows[key].editable)
        self.assertIn("blocked", rows['discard'].effective.lower())
        ui = self.stream()
        # Blocked preferences may be edited, unlike prohibited/unsupported
        # operations. They remain held, never grant authority, and cannot
        # erase an independent global/site requirement by selecting off.
        with mock.patch('builtins.input', side_effect=['3', 'off', '0', '12', 'on', '0', '0']):
            operator_review.edit_steps(config, device, ui)
        self.assertEqual(config.step_overrides, {'prepare': 'off', 'discard': 'on'})
        self.assertTrue(config.discard)
        self.assertEqual(config.preserve_data, before.preserve_data)
        self.assertFalse(config.allow_destructive or config.approved_plan_digest)
        self.assertIn('A selection cannot bypass that boundary', ' '.join(ui.stream.getvalue().split()))
        self.assertEqual({s.key for s in plan_model.build_plan(device, config)}, {'baseline', 'read', 'post'})
        self.assertEqual({r.key:r.state for r in plan_model.operation_states(device, config)}['discard'], 'BLOCKED')
        self.assertIn('prepare', plan_model.plan_requirements(device, config))

    def test_off_discard_truthfully_reports_eligibility(self):
        supported = simulation.simulated_device('sata-ssd')
        absent = simulation.simulated_device('ssd-no-discard')
        config = models.Config()
        before = copy.deepcopy(config)
        self.assertTrue(self.coverage(supported, config)['discard'].editable)
        row = self.coverage(absent, config)['discard']
        self.assertFalse(row.editable)
        self.assertIn('Linux reports no discard support', row.effective)
        self.assertIn('unsupported', row.effective)
        self.assertEqual(config, before)
        required = dataclasses.replace(config, step_overrides={'read':'off'})
        row = self.coverage(supported, required)['discard']
        self.assertIn('requires read', row.effective)
        self.assertTrue(row.editable)  # A dependency may be restored, unlike a hard prohibition.
        self.assertIn('off', self.coverage(supported, required)['read'].effective)
        self.assertNotIn('discard', {s.key for s in plan_model.build_plan(absent, dataclasses.replace(config, discard=True))})

    def test_selected_unavailable_read_and_preferred_alternative_are_visible(self):
        device = simulation.simulated_device('sata-ssd')
        config = models.Config(read_engine='io_uring', tool_snapshot={'fio': True, 'dd': True, 'lsblk': True, 'smartctl': True},
                               command_backends={'read': 'fio'}, tool_features={'fio_engines': ['psync']})
        row = self.coverage(device, config)['read']
        self.assertIn('required read; fio/psync', row.effective)
        self.assertIn('Preferred io_uring unavailable', row.effective)
        strict = dataclasses.replace(config, read_engine_policy='strict')
        self.assertIn('Strict fio engine unavailable: io_uring', self.coverage(device, strict)['read'].effective)
        self.assertNotIn('read', {s.key for s in plan_model.build_plan(device, strict)})
        self.assertIn('read', plan_model.plan_requirements(device, strict))
        hpe = simulation.simulated_device('hpe-hdd')
        row = self.coverage(hpe, models.Config())['read']
        self.assertFalse(row.editable)
        self.assertIn('Required by this procedure', row.effective)

    def test_operation_details_list_exact_registry_and_dependencies(self):
        device = simulation.simulated_device('sata-ssd')
        config = models.Config(step_overrides={'read': 'off'}, discard=True)
        policy = plan_model.derive_policy(device, config)
        before = copy.deepcopy(config)
        ui = self.stream()
        operator_review.print_operation_details(device, config, policy, ui)
        output = ' '.join(ui.stream.getvalue().split())
        for row in plan_model.operation_states(device, config, policy):
            with self.subTest(operation=row.key):
                self.assertIn(row.key+' | selection '+config.step_overrides.get(row.key, 'auto'), output)
                self.assertIn('effect '+row.effect, output)
        self.assertIn('read | selection off | required | effect read', output)
        self.assertIn('discard | selection auto | required | effect deallocate', output)
        self.assertIn('depends on front, tail, read, teardown', output)
        self.assertIn('requires read', output)
        self.assertIn('conditional', output)
        self.assertEqual(config, before)

    def test_operation_details_keep_the_coverage_summary_without_prior_scrollback(self):
        for case, expected in (("sata-ssd", "Requires verified samples + full read"),
                               ("sata-hdd", "Full zero write"), ("hpe-hdd", "Full logical read"),
                               ("emc-520", None)):
            with self.subTest(case=case):
                device = simulation.simulated_device(case)
                config = models.Config()
                policy = plan_model.derive_policy(device, config)
                steps = plan_model.build_plan(device, config, policy)
                plan = self.stream()
                details = self.stream()
                with mock.patch.object(plan, "field", wraps=plan.field) as original:
                    operator_review.print_plan(device, config, policy, steps, plan)
                with mock.patch.object(details, "field", wraps=details.field) as current, \
                        mock.patch.object(plan_model, "build_plan", side_effect=AssertionError("recompiled")):
                    operator_review.print_operation_details(device, config, policy, details)
                values = [c.args[1] for c in current.call_args_list if c.args[0] == "Coverage"]
                self.assertEqual(values, [c.args[1] for c in original.call_args_list if c.args[0] == "Coverage"])
                if expected is None:
                    self.assertEqual(values, [])
                else:
                    self.assertEqual(len(values), 1)
                    self.assertIn(expected, values[0])

    def test_ineligible_step_edit_is_not_a_new_selection(self):
        device = simulation.simulated_device('sata-ssd')
        config = models.Config(job_check='yes', allow_destructive=True, approved_plan_digest='reviewed')
        before = copy.deepcopy(config)
        ui = self.stream()
        with mock.patch('builtins.input', side_effect=['7','0']):
            operator_review.edit_steps(config, device, ui)
        self.assertEqual(config, before)
        output = ' '.join(ui.stream.getvalue().split())
        self.assertIn('[zero: auto]', output)
        self.assertIn('PROHIBITED', output)
        self.assertIn('A selection cannot bypass that boundary', output)

    def test_actual_keyboard_stale_submissions_do_not_leave_operation_editor(self):
        from support.question_pty import QuestionPTY
        process = QuestionPTY(self, 'from disktest import models, operator_review, simulation\nconfig=models.Config(step_overrides={"read":"auto"},step_parameters={"read":{"read_depth":8}},job_check="yes",allow_destructive=True,approved_plan_digest="reviewed")\noperator_review.edit_steps(config,simulation.simulated_device("sata-ssd"),ui)\nprint("RETURNED",config.step_parameters,config.approved_plan_digest,flush=True)\nprint("REVIEW",ui.question("Start fixture","no",("yes","no")),flush=True)', mode='keyboard', width=80)
        self.addCleanup(process.close)
        process.wait('Step [Back]: ')
        process.send('10\r')
        process.wait('read selection [Auto]: ')
        process.send('auto\r')
        process.wait('Parameter to adjust')
        process.send('read_depth\r')
        process.wait('Read queue depth [8]: ')
        process.send('65\r')
        process.wait('Queue depth must be an integer from 0 through 64')
        process.wait('Read queue depth [8]: ', count=2)
        process.send('back\r')
        process.wait('Step parameter unchanged')
        process.wait('Step [Back]: ', count=2)
        # Queue a menu Back AND a would-be later approval into this single
        # input generation. Neither may act on a later question.
        process.send('0\ryes\r')
        process.wait('Multiple queued submissions discarded')
        self.assertNotIn('RETURNED', process.text)
        self.assertNotIn('REVIEW yes', process.text)
        process.send('0\r')
        process.wait("RETURNED {'read': {'read_depth': 8}} reviewed")
        process.wait('Start fixture [No]: ')
        process.send('no\r')
        process.wait('REVIEW no')
        process.wait('RESTORED True')

    def test_rejected_step_parameter_then_back_does_not_replace_value(self):
        device = simulation.simulated_device('sata-ssd')
        config = models.Config(step_overrides={'read':'auto'}, step_parameters={'read':{'read_depth':8}},
                               job_check='yes', allow_destructive=True, approved_plan_digest='reviewed')
        before = copy.deepcopy(config)
        ui = self.stream()
        with mock.patch('builtins.input', side_effect=['10','auto','read_depth','65','back','0']):
            operator_review.edit_steps(config, device, ui)
        # A same-state explicit selection may update its provenance; the typed
        # parameter rejection and Back preserve both scope and approval.
        self.assertEqual(config.step_parameters, before.step_parameters)
        self.assertEqual(config.approved_plan_digest, before.approved_plan_digest)
        self.assertTrue(config.allow_destructive)
        self.assertIn('Step parameter unchanged', ui.stream.getvalue())
        with mock.patch('builtins.input', side_effect=['10','off','0','0']):
            operator_review.edit_steps(config, device, self.stream())
        self.assertEqual(config.approved_plan_digest, '')
        self.assertFalse(config.allow_destructive)
        self.assertEqual(config.job_check, 'unknown')
        self.assertIn('read', plan_model.plan_requirements(device, config))
        self.assertNotIn('read', {s.key for s in plan_model.build_plan(device, config)})


if __name__ == '__main__':
    unittest.main()
