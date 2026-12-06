"""Software evidence linked to the physical qualification checklist.

This is traceability data, not an executable device procedure or a physical
result. Each physical case still requires its own observations and approval.
"""


CHECKS = {
    "identity": {
        "software_scope": "Reject contradictory or replaced identities before further work.",
        "tests": (
            "test_identity_051.TranslatedModelIdentityTests.test_serial_conflict_stays_held_even_with_equal_wwn_and_operator_expectation",
            "test_enterprise_071.LiveTargetObservationTests.test_hotplug_replacement_with_same_device_number_is_blocked_by_diskseq",
        ),
        "physical_boundary": "A physical label, actual path and independent native identity must be compared on the selected unit.",
    },
    "permissions": {
        "software_scope": "Bind material scope to review; reject changed approvals and unconfirmed exceptions.",
        "tests": (
            "test_qualification_083.WorkshopSafetyMatrix.test_material_setting_changes_reject_approved_work_before_mutation",
            "test_admission_08.BoundedExceptionTests.test_two_confirmations_are_required_and_default_no_is_safe",
        ),
        "physical_boundary": "The software cannot authenticate a work order, customer erasure authority or company exception approver.",
    },
    "configuration_before": {
        "software_scope": "Keep data geometry, protection metadata and security observations distinct; reject contradictory bounds.",
        "tests": (
            "test_admission_08.InternalFallbackTests.test_geometry_ioctl_replacement_and_malformed_capacity_are_rejected",
            "test_protection_06.ProtectionObservationTests.test_captured_type2_4kn_has_eight_separate_metadata_bytes",
            "test_preservation_08.SecurityPreservationTests.test_locked_enabled_and_frozen_states_remain_distinct",
        ),
        "physical_boundary": "Actual firmware, namespace geometry, PI settings and exposed security state require native observations from this unit.",
    },
    "native_evidence": {
        "software_scope": "Reject missing, truncated, interrupted and unsuccessful completion evidence rather than awarding coverage.",
        "tests": (
            "test_qualification_083.WorkshopSafetyMatrix.test_unreliable_completion_cannot_credit_full_coverage",
            "test_logging_07.IsolatedLog07.test_native_enospc_response_blocks_later_writes",
        ),
        "physical_boundary": "Synthetic protocol fixtures are not this drive's native reports; its exact tool/controller responses must be retained.",
    },
    "coverage": {
        "software_scope": "Count unique exact ranges and preserve requirements after omissions or lost dependencies.",
        "tests": (
            "test_evidence_07.RangeProperties.test_random_interval_union_matches_independent_byte_bitmap",
            "test_qualification_083.WorkshopSafetyMatrix.test_each_omitted_required_stage_remains_an_acceptance_gap",
            "test_qualification_083.WorkshopSafetyMatrix.test_single_tool_loss_cannot_erase_original_requirements",
        ),
        "physical_boundary": "Actual device byte counts, aligned tails and completion on the deployed transport require a real run.",
    },
    "persistence": {
        "software_scope": "Accepted writes are distinct from durable writes; a failed barrier cannot create durable coverage.",
        "tests": (
            "test_evidence_07.EvidenceEndToEnd.test_flush_failure_keeps_accepted_bytes_but_never_durable_full_write",
            "test_runner_07.InterruptPTYTests.test_native_dd_regular_file_pause_resume_and_persistence",
        ),
        "physical_boundary": "Regular-file synchronization cannot prove a controller or drive cache honors its hardware durability contract or survives power loss.",
    },
    "configuration_after": {
        "software_scope": "Revalidate known security/PI configuration and prohibit setters, formats and reset alternatives.",
        "tests": (
            "test_preservation_08.SecurityPreservationTests.test_every_fresh_smart_response_checks_security_and_pi",
            "test_preservation_08.CommandPreservationTests.test_format_security_and_controller_commands_never_reach_spawn",
            "test_qualification_083.WorkshopSafetyMatrix.test_policy_and_expectation_changes_invalidate_existing_review",
        ),
        "physical_boundary": "Before/after native observations from the same unit are required; hidden keys and unreported device configuration remain unknown.",
    },
    "diagnostics": {
        "software_scope": "Retain relevant faults and required gaps; distinguish drive/path faults and reject unknown finding states.",
        "tests": (
            "test_diagnostics_08.Kernel08.test_actual_target_fault_holds_connection_not_claims_media_failure",
            "test_diagnostics_08.ScopedAssessment08.test_closure_never_hides_different_notice_or_missing_required_coverage",
            "test_diagnostics_08.ScopedAssessment08.test_unknown_finding_state_cannot_be_pass",
        ),
        "physical_boundary": "The actual drive/cable/HBA fault and its resolution need real observations; an injected fault validates the decision logic only.",
    },
    "final_state": {
        "software_scope": "Require explicit signature observations and separate read, write, comparison and preserved-content claims.",
        "tests": (
            "test_core_hardening.StrictEvidenceTests.test_cleanup_requires_explicit_empty_signature_list",
            "test_evidence_07.EvidenceEndToEnd.test_hdd_completes_one_full_write_without_claiming_readback",
        ),
        "physical_boundary": "Actual final contents and metadata must be observed; missing recognized signatures do not prove secure sanitization.",
    },
    "destination_acceptance": {
        "software_scope": "Keep local technical completion separate from intended-system obligations and prohibited effects.",
        "tests": (
            "test_admission_08.ScopedAdmissionTests.test_server_destination_records_acceptance_without_disabling_local_work",
            "test_qualification_083.WorkshopSafetyMatrix.test_restricted_families_cannot_select_forbidden_effects",
        ),
        "physical_boundary": "A destination array/server and the authorized company reviewer must establish their own acceptance criteria and signoff.",
    },
}


CASES = {
    "ata_hdd": {
        "tests": ("test_evidence_07.EvidenceEndToEnd.test_hdd_completes_one_full_write_without_claiming_readback",),
        "boundary": "ATA/SATA fixtures and regular files do not qualify a PATA adapter, HBA, physical sectors or cache implementation.",
    },
    "ata_ssd": {
        "tests": ("test_qualification_083.WorkshopSafetyMatrix.test_unreliable_completion_cannot_credit_full_coverage",
                  "test_field_08.Field08Tests.test_five_raw_captures_reach_useful_plan_in_closed_linux_fixture"),
        "boundary": "SATA-behind-SAS translation, flash behavior and actual durability/discard capability require the intended HBA and drive.",
    },
    "scsi_hdd_ssd": {
        "tests": ("test_qualification_083.WorkshopSafetyMatrix.test_single_tool_loss_cannot_erase_original_requirements",
                  "test_field_08.Field08Tests.test_all_22_conditional_plans_keep_oem_and_geometry_constraints"),
        "boundary": "Native SAS sense/log variants, transport handling and device synchronization must be observed on the real model and firmware.",
    },
    "nvme": {
        "tests": ("test_evidence_07.EvidenceEndToEnd.test_ssd_completes_full_read_and_only_bounded_sample_writes",
                  "test_enterprise_071.CumulativeOwnershipTests.test_nvme_namespaces_share_controller_ownership"),
        "boundary": "Actual controller/NSID binding, async engine performance, namespace sharing and firmware responses remain bench-specific.",
    },
    "usb_bridge": {
        "tests": ("test_qualification_083.WorkshopSafetyMatrix.test_diagnostic_routes_never_dispatch_active_commands",),
        "boundary": "The built-in USB fixture deliberately lacks passthrough. It proves safe restriction, not working telemetry on every bridge.",
    },
    "hpe_workshop_default": {
        "tests": ("test_evidence_07.EvidenceEndToEnd.test_hpe_qualifies_with_its_own_permitted_coverage",
                  "test_admission_08.BoundedExceptionTests.test_hpe_layout_exception_permits_samples_without_requiring_full_zero",
                  "test_unified_085.UnifiedWorkshop085.test_hpe_selected_or_required_full_zero_uses_ordinary_coverage",
                  "test_unified_085.UnifiedWorkshop085.test_explicit_full_read_remains_alongside_required_hpe_zero_and_comparison",
                  "test_unified_085.UnifiedWorkshop085.test_hpe_disabled_required_zero_keeps_read_and_missing_write_evidence",
                  "test_rc5_selection.SelectionRC5Tests.test_hpe_read_operation_cannot_gain_a_payload_write_at_execution_boundary",
                  "test_unified_085.UnifiedWorkshop085.test_hpe_ssd_has_common_samples_read_and_explicit_discard"),
        "boundary": "Ordinary HPE disks use the common procedure: samples, temporary metadata and full read by default; selected or required HDD zeroing uses ordinary approval and exact persisted coverage, with independent full comparison when required. A missing required write is never credited by a read. Eligible SSD discard remains separately approved. Physical completion and intended-system acceptance require the bench.",
    },
    "specialist": {
        "tests": ("test_evidence_07.EvidenceEndToEnd.test_native_8k_and_520_receive_diagnostics_without_any_mutating_commands",
                  "test_qualification_083.WorkshopSafetyMatrix.test_diagnostic_routes_never_dispatch_active_commands",
                  "test_unified_085.UnifiedWorkshop085.test_3par_execution_reads_but_keeps_forbidden_requested_work_missing",
                  "test_unified_085.UnifiedWorkshop085.test_3par_evidence_cannot_be_overridden_by_an_ordinary_hp_label",
                  "test_unified_085.UnifiedWorkshop085.test_3par_does_not_offer_the_ordinary_inactive_layout_exception",
                  "test_specialist_read_090.SpecialistReadTests.test_each_observed_specialist_completes_exact_read_without_qualification",
                  "test_specialist_read_090.SpecialistReadTests.test_site_hard_route_or_inventory_cap_still_prevents_local_reads",
                  "test_specialist_read_090.SpecialistReadTests.test_transfer_requirement_independently_prevents_false_pass",
                  "test_admission_08.BoundedExceptionTests.test_no_sun_or_emc_exception_and_no_unsafe_geometry_exception"),
        "boundary": "Qualified EMC/Sun/3PAR Linux endpoints collect diagnostics and exact full logical reads without host writes, firmware-test starts, discard or detach. Unavailable formats remain diagnostics-only. Specialist system acceptance and reviewed generic reclassification are not established by local read completion.",
    },
    "geometry": {
        "tests": ("test_evidence_07.EvidenceEndToEnd.test_conventional_and_protected_geometries_execute_without_format_conversion",
                  "test_plan_07.GeometryContractTests.test_large_logical_requires_kernel_geometry_observation"),
        "boundary": "A synthetic exposed geometry does not prove the real Linux/bridge/backend combination supports that logical or physical sector size.",
    },
    "pi2": {
        "tests": ("test_protection_06.ProtectionObservationTests.test_captured_type2_4kn_has_eight_separate_metadata_bytes",
                  "test_preservation_08.SecurityPreservationTests.test_every_fresh_smart_response_checks_security_and_pi"),
        "boundary": "Preserving observed PI settings is tested. Generation, transport and verification of real end-to-end PI tags are not implemented or certified.",
    },
    "ata_security": {
        "tests": ("test_preservation_08.SecurityPreservationTests.test_captured_ata_security_is_preserved_as_observation",
                  "test_preservation_08.SecurityPreservationTests.test_locked_enabled_and_frozen_states_remain_distinct"),
        "boundary": "Exposed ATA security fields are preserved; hidden TCG/Opal keys, locking ranges and cryptographic state are not inferred.",
    },
    "locked_encrypted": {
        "tests": ("test_admission_execution_08.ReadOnlyExecutionTests.test_encrypted_and_inactive_member_reads_complete_without_write_permission",
                  "test_admission_08.ScopedAdmissionTests.test_encrypted_layout_is_never_a_generic_waiver"),
        "boundary": "Fixtures prove preservation restrictions. This release does not unlock, decrypt, rekey, reset or certify all encryption protocols.",
    },
    "unsupported_format": {
        "tests": ("test_evidence_07.EvidenceEndToEnd.test_native_8k_and_520_receive_diagnostics_without_any_mutating_commands",),
        "boundary": "Unexposed 520/528 or sg-only formats receive diagnostics/handoff; no active native surface-read, conversion or low-level-format backend exists.",
    },
    "inactive_layout": {
        "tests": ("test_admission_08.BoundedExceptionTests.test_valid_waiver_allows_only_original_effects_and_is_auditable",
                  "test_admission_08.BoundedExceptionTests.test_exception_cannot_bypass_current_active_use_or_identity_conflict"),
        "boundary": "The exception validates local scope and confirmations. The operator/company must establish real inactive membership and authority.",
    },
    "active_use": {
        "tests": ("test_enterprise_071.LiveTargetObservationTests.test_target_mount_is_detected_in_any_process_namespace",
                  "test_enterprise_071.LiveTargetObservationTests.test_active_swap_on_target_or_child_is_blocked",
                  "test_enterprise_071.SupervisedObservationIntegrationTests.test_late_target_mount_stops_worker_before_releasing_any_claim"),
        "boundary": "Local observations are not a distributed reservation and cannot exclude another host or a noncooperating privileged program.",
    },
    "fault_investigation": {
        "tests": ("test_evidence_07.EvidenceEndToEnd.test_correlated_new_media_fault_is_distinguished_from_crc_path_fault",
                  "test_diagnostics_08.ScopedAssessment08.test_safe_read_capability_rejection_allows_independent_final_health"),
        "boundary": "Injected and recorded fault classes test the classifier; unknown vendor/firmware/path failures require retained native evidence and review.",
    },
    "parallel": {
        "tests": ("test_enterprise_071.CumulativeOwnershipTests.test_distinct_devices_on_shared_host_can_run_concurrently",
                  "test_enterprise_071.CumulativeOwnershipTests.test_aliases_with_normalized_wwn_contend_despite_distinct_device_numbers",
                  "test_enterprise_071.CumulativeOwnershipTests.test_real_child_retains_all_claims_until_exit_after_controller_close"),
        "boundary": "Local lease/process tests do not measure shared HBA queue, power, bandwidth or cooling limits; no global resource scheduler is supplied.",
    },
    "interrupt": {
        "tests": ("test_runner_07.InterruptPTYTests.test_resume_keeps_same_pid_progress_and_ownership",
                  "test_runner_07.InterruptPTYTests.test_firmware_boundary_explicitly_does_not_claim_pause",
                  "test_runner_07.InterruptPTYTests.test_kernel_blocked_observation_never_claims_paused"),
        "boundary": "Real process/PTY tests do not guarantee firmware stops or a kernel D-state task exits; outstanding ownership must remain contained.",
    },
    "hotplug": {
        "tests": ("test_enterprise_071.LiveTargetObservationTests.test_hotplug_replacement_with_same_device_number_is_blocked_by_diskseq",
                  "test_runner_07.InterruptPTYTests.test_resume_identity_failure_cancels_instead_of_resume"),
        "boundary": "Synthetic replacement verifies rejection. Electrical/connector hotplug safety and actual controller removal behavior need approved hardware.",
    },
    "terminal_logging": {
        "tests": ("test_display_071.SemanticPTYTests.test_resize_recovers_styling_without_clearing_previous_output",
                  "test_display_071.SemanticDisplayTests.test_native_text_is_not_recolored_or_interpreted",
                  "test_logging_07.IsolatedLog07.test_native_enospc_response_blocks_later_writes"),
        "boundary": "Actual PTYs and isolated filesystem faults test the software. Operator readability, the workshop terminal and chosen audit destination still need review.",
    },
}
