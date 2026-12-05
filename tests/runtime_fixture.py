"""Static test namespace for historical capture comparisons and subprocess snippets.

Current regression assertions and mocks use the actual owning modules.
"""
from disktest_core.operation_catalog import ACTIVE_OPERATIONS
from disktest_core.runtime_errors import Back
from disktest_core.control_state import CONTROL_MAILBOX
from disktest_core.runtime_errors import Cancelled
from disktest_core.runtime_errors import CheckError
from disktest_core.models import Child
from disktest_core.models import CommandResult
from disktest_core.models import Config
from disktest_core.models import Device
from disktest_core.process_supervision import EvidenceLog
from disktest_core.execution_flow import Execution
from disktest_core.constants import GIB
from disktest_core.constants import MIB
from disktest_core.command_contracts import NATIVE_PROCESS_MODELS
from disktest_core.result_model import Outcome
from disktest_core.ownership_locks import Ownership
from disktest_core.settings import PARAMETERS
from disktest_core.command_builders import PLAN_BINDING_NOTE
from disktest_core.command_builders import PLAN_SCRATCH_TARGET
from pathlib import Path
from disktest_core.linux_discovery import Probe
from disktest_core.saved_settings import RecoveryJournal
from disktest_core.command_runner import Runner
from disktest_core.settings import SETTING_SPECS
from disktest_core.runtime_errors import SessionStopped
from disktest_core.simulation import SimProbe
from disktest_core.simulation import SimRunner
from disktest_core.runtime_errors import TargetStateStop
from disktest_core.runtime_errors import TerminationRequested
from disktest_core.terminal_ui import UI
from disktest_core.terminal_ui import UIAction
from disktest_core.version import VERSION
from disktest_core.admission import admission_findings
from disktest_core.plan_model import build_plan
from disktest_core.plan_model import command_plan
from disktest_core.command_contracts import command_process_model
from disktest_core.plan_model import derive_policy
from disktest_core.command_builders import detach_path
from disktest_core.execution_flow import execute
from disktest_core.command_builders import fio_commands
from disktest_core.command_builders import flush_commands
import json
from disktest_core.engine import main
from disktest_core.disk_health import nvme_selftest_capability
import os
from disktest_core.process_supervision import owned_group_states
from disktest_core.plan_model import plan_requirements
from disktest_core.command_builders import read_command
from disktest_core.command_builders import selftest_command
from disktest_core.simulation import simulated_device
from disktest_core.plan_model import step_command_rows
import subprocess
from disktest_core.process_supervision import supervised_io
from disktest_core.command_builders import zero_command
