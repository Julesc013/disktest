"""Static test namespace for historical capture comparisons and subprocess snippets.

Current regression assertions and mocks use the actual owning modules.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
from disktest.operation_catalog import ACTIVE_OPERATIONS
from disktest.runtime_errors import Back
from disktest.control_state import CONTROL_MAILBOX
from disktest.runtime_errors import Cancelled
from disktest.runtime_errors import CheckError
from disktest.models import Child
from disktest.models import CommandResult
from disktest.models import Config
from disktest.models import Device
from disktest.journal import EvidenceLog
from disktest.execution_flow import Execution
from disktest.constants import GIB
from disktest.constants import MIB
from disktest.command_contracts import NATIVE_PROCESS_MODELS
from disktest.result_model import Outcome
from disktest.ownership_locks import Ownership
from disktest.settings import PARAMETERS
from disktest.command_builders import PLAN_BINDING_NOTE
from disktest.command_builders import PLAN_SCRATCH_TARGET
from disktest.linux_discovery import Probe
from disktest.saved_settings import RecoveryJournal
from disktest.command_runner import Runner
from disktest.settings import SETTING_SPECS
from disktest.runtime_errors import SessionStopped
from disktest.simulation import SimProbe
from disktest.simulation import SimRunner
from disktest.runtime_errors import TargetStateStop
from disktest.runtime_errors import TerminationRequested
from disktest.terminal_ui import UI
from disktest.terminal_ui import UIAction
from disktest.version import VERSION
from disktest.admission import admission_findings
from disktest.plan_model import build_plan
from disktest.plan_model import command_plan
from disktest.command_contracts import command_process_model
from disktest.plan_model import derive_policy
from disktest.command_builders import detach_path
from disktest.execution_flow import execute
from disktest.command_builders import fio_commands
from disktest.command_builders import flush_commands
import json
from disktest.engine import main
from disktest.disk_health import nvme_selftest_capability
import os
from disktest.process_supervision import owned_group_states
from disktest.plan_model import plan_requirements
from disktest.command_builders import read_command
from disktest.command_builders import selftest_command
from disktest.simulation import simulated_device
from disktest.plan_model import step_command_rows
import subprocess
from disktest.process_supervision import supervised_io
from disktest.command_builders import zero_command
