"""Question-scoped recovery, repeat policy and owned dispatch."""
import contextlib
import copy
import dataclasses
import os
import time
from pathlib import Path

from . import command_contracts
from . import dispatch
from . import evidence_ledger
from . import models
from . import runtime_errors
from . import surface_recovery


def validate_recovery_command(argv):
    """Recovery contexts cannot dispatch a mutation, firmware start or unknown adapter."""
    effect = command_contracts.command_effect(argv)
    name = Path(argv[0]).name
    allowed = {"smartctl", "lsblk", "journalctl", "dmesg", "nvme", "dd", "fio",
               "sg_inq", "sg_readcap", "sg_logs", "sg_requests", "hdparm", "lspci", "lsusb"}
    if effect != "observe" or name not in allowed:
        raise runtime_errors.CheckError("Optional recovery admits only the code-owned read-only diagnostic adapters")
    if (name == "nvme" and any(arg in ("flush", "device-self-test") for arg in argv[1:]) or
            name == "smartctl" and any(arg in ("-t", "--test") or arg.startswith(("--test=", "-t=")) for arg in argv[1:]) or
            name == "hdparm" and argv[1:2] != ["-I"]):
        raise runtime_errors.CheckError("Optional recovery cannot start firmware activity or perform a cache/state change")


class RecoveryController:
    """One invocation's distinct evidence routes and explicit repeat policy.

    A route is bound to its original failed logical attempt and target epoch.
    Required containment/current-state observations use an explicit safety
    context; a failed safety query's optional replacement creates its own route
    and is admitted normally. A new useful query does not consume a quota
    belonging to an unrelated query. Exact repeats must have a reason or be
    part of an already bounded state wait. Reservations are released only
    for a refusal before dispatch; ownership and effect checks stay mandatory.
    """
    def __init__(self, config, runner, ui=None):
        self.runner, self.ui = runner, ui or runner.ui
        self.identifier = os.urandom(8).hex()
        self.used = 0
        self.events = []
        self.routes = {}
        self.origins = []
        self.active_route = None
        self.dispatch_depth = 0
        self.dispatch_route = None
        self.dispatch_sequence = 0
        self.dispatch_receipts = {}
        self.configure(config)

    def configure(self, config):
        if config.recovery not in ("auto", "ask", "stop") or type(config.retries) is not int or not 0 <= config.retries <= 5:
            raise runtime_errors.CheckError("Recovery requires auto/ask/stop and 0 through 5 repeat attempts")
        self.config = config

    def event(self, route, state, **details):
        record = {"route_id": route.identifier, "route": route.kind,
                  "target_epoch": route.target_epoch, "original_command": route.original_command,
                  "state": state, "time": evidence_ledger.EvidenceLedger.timestamp(),
                  "route_attempts": route.attempts, "repeat_limit": route.repeat_limit,
                  "invocation_dispatches": self.used}
        record.update(copy.deepcopy(details))
        self.events.append(record)
        self.ui.event('recovery.transition', record, 'debug')
        return record

    def route(self, kind, original=None, target_epoch="", reason=""):
        if self.active_route is not None:
            return self.active_route
        inherited = getattr(original, "recovery_route_id", "")
        if inherited:
            receipt = getattr(original, "dispatch_receipt", None)
            if (getattr(original, "recovery_owner_id", "") != self.identifier
                    or not isinstance(receipt, dispatch.DispatchReceipt)
                    or self.dispatch_receipts.get(receipt.reservation_id) != receipt
                    or receipt.route_id != inherited or receipt.owner_id != self.identifier):
                raise runtime_errors.CheckError("Recovery evidence belongs to another invocation")
            route = next((item for item in self.routes.values() if item.identifier == inherited), None)
            if route is not None:
                return route
        provenance = getattr(original, "provenance", None)
        target = getattr(provenance, "target_context", None)
        if target is not None:
            target_epoch = target.epoch
        command = getattr(provenance, "command_id", "")
        if not command and original is not None:
            index = next((index for index, source in enumerate(self.origins) if source is original), None)
            if index is None:
                index = len(self.origins)
                self.origins.append(original)
            command = "unrecorded-result-%03d" % (index + 1)
        command = command or "state:" + kind
        key = (command, str(target_epoch))
        if key not in self.routes:
            if kind not in dispatch.RECOVERY_ROUTES:
                raise runtime_errors.CheckError("Unknown recovery route: " + str(kind))
            route = dispatch.RecoveryRoute("R%03d" % (len(self.routes) + 1), kind, str(target_epoch), command, reason, self.config.retries)
            seconds = dispatch.RECOVERY_ROUTES[kind]
            if kind == "cooling":
                seconds = self.config.cooldown_seconds
            elif kind == "existing-firmware-wait":
                seconds = self.config.selftest_timeout or 7 * 86400.0
            if seconds is not None:
                route.deadline_monotonic = time.monotonic() + seconds
            self.routes[key] = route
            self.event(route, "proposed", reason=reason)
        return self.routes[key]

    def eligibility(self, route):
        if not any(item is route for item in self.routes.values()):
            raise runtime_errors.CheckError("Recovery route belongs to another invocation")
        if self.config.recovery == "stop":
            return dispatch.Eligibility("disabled", "Optional recovery is disabled by --recovery stop")
        if route.kind in dispatch.REPEATED_ROUTES and route.attempts >= route.repeat_limit:
            return dispatch.Eligibility("repeat-limit", "Repeated command allowance for this interrupted/failed operation is exhausted")
        if route.deadline_monotonic is not None and time.monotonic() >= route.deadline_monotonic:
            return dispatch.Eligibility("deadline", "The deadline for this diagnostic question has expired")
        state = vars(self.runner)
        if state.get("active") is not None or state.get("blocked_reason"):
            return dispatch.Eligibility("unsettled", "Native activity or supervision is unresolved")
        if self.ui.output_failed or self.ui.log_failed:
            return dispatch.Eligibility("evidence-output", "Evidence output is unavailable")
        if route.decision is False:
            return dispatch.Eligibility("declined", "Optional recovery was declined")
        return dispatch.Eligibility()

    def require_eligible(self, route):
        decision = self.eligibility(route)
        if not decision.allowed:
            self.event(route, "not-admitted", reason=decision.reason, reason_code=decision.reason_code)
            raise dispatch.RecoveryDenied(decision.reason)

    def authorize(self, route):
        self.require_eligible(route)
        if route.decision is None:
            if self.config.recovery == "ask":
                if vars(self.runner).get("interactive") is not True:
                    route.decision = False
                    self.event(route, "not-admitted", reason="Ask requires an explicit interactive recovery decision")
                    raise dispatch.RecoveryDenied("Optional recovery needs an interactive choice with --recovery ask")
                self.ui.text(route.reason or "A bounded read-only alternative is available.", role="recovery")
                try:
                    prompt = "Wait for cooling before this step" if route.kind == "cooling" else "Try this recovery route"
                    accepted = self.ui.question(prompt, "no", ("yes", "no"),
                                                quit_on_no=route.kind == "cooling") == "yes"
                except runtime_errors.Back:
                    accepted = False
                except runtime_errors.OperatorQuit:
                    route.decision = False
                    self.event(route, "declined", mode="ask", reason="Operator confirmed quit")
                    raise
                route.decision = accepted
                self.event(route, "accepted" if accepted else "declined", mode="ask")
                if not accepted:
                    if route.kind == "cooling":
                        raise runtime_errors.OperatorQuit("Operator confirmed quit while the temperature remained above the stop threshold")
                    raise dispatch.RecoveryDenied("Optional recovery was declined; original evidence retained")
                # Time, custody or output health may change while asking.
                self.require_eligible(route)
            else:
                route.decision = True
                self.event(route, "accepted", mode="auto")

    @contextlib.contextmanager
    def context(self, route):
        self.authorize(route)
        previous, self.active_route = self.active_route, route
        try:
            yield route
        finally:
            self.active_route = previous

    @contextlib.contextmanager
    def safety(self):
        previous, self.active_route = self.active_route, None
        try:
            yield
        finally:
            self.active_route = previous

    def _check_live_gate(self, route, check):
        try:
            with self.safety():
                check()
        except BaseException as exc:
            self.event(route, "not-admitted", reason=str(exc))
            raise

    def unstarted_read_observations(self, route, target, original):
        """No diagnostic was admitted. A limit grants no recovery authority."""
        return (self.config.recovery == "auto" and route.decision is None
                and route.kind == "fault-observation" and route.target_epoch == target.epoch
                and route.original_command == original.provenance.command_id
                and self.routes.get((route.original_command, target.epoch)) is route
                and not route.attempts and not route.attempted_argv
                and not any(r.route_id == route.identifier for r in self.dispatch_receipts.values()))

    def settled_read_observations(self, route, target, sources):
        """Match each charged question with its own admitted terminal receipt."""
        if (route.decision is not True or route.kind != "fault-observation"
                or route.target_epoch != target.epoch or not route.attempts
                or self.routes.get((route.original_command, target.epoch)) is not route):
            return False
        rows = [(key, r) for key, r in self.dispatch_receipts.items()
                if r.route_id == route.identifier]
        ids = [r.command_id for _, r in rows]
        if (len(set(ids)) != len(rows) or len(rows) != route.attempts
                or ids != sources[-len(rows):] or [r.argv for _, r in rows] != route.attempted_argv):
            return False
        for key, row in rows:
            if (row.reservation_id != key or row.entered is not True or row.settled is not True
                    or row.owner_id != self.identifier or row.invocation_id != self.runner.invocation_id
                    or row.simulated is not self.runner.simulated
                    or not row.simulated and not (row.spawn_attempted is True and row.launched is True)):
                return False
            record = self.runner.terminal_observation(row.command_id, target)
            if (tuple(record["argv"]) != row.argv or record["actor_state"] != "terminated"
                    or not record["complete"] or record["cleanup_causes"] or record["stop_kind"]):
                return False
        return True

    def dispatch(self, route, argv, callback, before_launch=None, repeat_reason=""):
        if route.kind == "surface-resume":
            target = getattr(self.runner, "target_context", None)
            original = getattr(self.runner, "_terminal_sources", {}).get(route.original_command)
            if (before_launch is None or target is None or original is None or
                    not any(item is route for item in self.routes.values()) or target.epoch != route.target_epoch):
                raise runtime_errors.CheckError("Surface recovery requires its original owned target and a fresh effect gate")
            record = self.runner.terminal_observation(original, target)
            if record["actor_state"] != "terminated" or record["cleanup_causes"] or original.skipped:
                raise runtime_errors.CheckError("Surface recovery requires a settled unskipped original worker")
            allowed = (surface_recovery.retryable(original, target.logical, self.runner)
                        and surface_recovery.allowed_resume(original.argv, argv, target))
            if not allowed:
                raise runtime_errors.CheckError("Surface recovery would expand or change the reviewed native effect")
        elif route.kind == "fault-observation":
            target = getattr(self.runner, "target_context", None)
            original = getattr(self.runner, "_terminal_sources", {}).get(route.original_command)
            if (before_launch is None or target is None or original is None or target.epoch != route.target_epoch
                    or not surface_recovery.incident_read_eligible(original, target.logical, self.runner)):
                raise runtime_errors.CheckError("Incident observation needs its settled original read and fresh gate")
            self.runner.terminal_observation(original, target)
            requested = surface_recovery.extent(argv, target.logical)
            if (list(argv) != surface_recovery.incident_subread(original.argv, target.logical, requested.offset, requested.length)
                    or route.deadline_monotonic is None or route.attempts >= 64):
                raise runtime_errors.CheckError("Incident read would exceed its owned range or request bound")
        elif route.kind in dispatch.EXACT_REPEATS:
            target = getattr(self.runner, "target_context", None)
            original = getattr(self.runner, "_terminal_sources", {}).get(route.original_command)
            if (before_launch is None or target is None or original is None or target.epoch != route.target_epoch
                    or not command_contracts.exact_repeat_allowed(route.kind, original)
                    or list(argv) != list(original.argv)):
                raise runtime_errors.CheckError("A repeat needs its exact settled original command and a fresh gate")
            self.runner.terminal_observation(original, target)
        else:
            validate_recovery_command(argv)
            if route.kind == "smart-deadline":
                target = self.runner.target_context
                original = self.runner._terminal_sources.get(route.original_command)
                if (target is None or target.epoch != route.target_epoch or before_launch is None
                        or not command_contracts.settled_empty_deadline(original) or original.stderr.strip()
                        or original.argv != list(argv) or original.argv[:2] != ["smartctl", "--json=o"]
                        or original.argv[-1] != target.path):
                    raise runtime_errors.CheckError("Health recovery requires the identical settled read and a fresh target check")
                self.runner.terminal_observation(original, target)
        self.require_eligible(route)
        asking = route.decision is None and self.config.recovery == "ask"
        if before_launch is not None:
            self._check_live_gate(route, before_launch)
        self.authorize(route)
        if asking and before_launch is not None:
            self._check_live_gate(route, before_launch)
            self.require_eligible(route)
        arguments = tuple(argv)
        repeated = route.attempted_argv.count(arguments)
        if repeated:
            receipt = next((item for item in reversed(tuple(self.dispatch_receipts.values()))
                            if item.route_id == route.identifier and item.argv == arguments and item.entered), None)
            if receipt is None or not receipt.settled:
                reason = "Previous identical command has no settled dispatch receipt"
                self.event(route, "not-admitted", reason=reason, argv=list(argv))
                raise dispatch.RecoveryDenied(reason)
        if repeated and route.kind not in dispatch.POLL_ROUTES | dispatch.REPEATED_ROUTES | {"fault-observation"}:
            # Syntax alternatives cannot cycle. Only an explicitly justified
            # bounded diagnostic confirmation may repeat an identical query.
            reason = ("This command was already tried for the same diagnostic question"
                      if route.kind != "diagnostic-range" or not repeat_reason else
                      "Repeat limit reached for this exact diagnostic command"
                      if repeated > route.repeat_limit else "")
            if reason:
                self.event(route, "not-admitted", reason=reason, argv=list(argv))
                raise dispatch.RecoveryDenied(reason)
        if repeated and route.kind == "fault-observation" and not repeat_reason:
            raise dispatch.RecoveryDenied("Repeated incident observation needs a documented reason")
        route.attempts += 1
        self.used += 1
        route.attempted_argv.append(arguments)
        self.event(route, "reserved", argv=list(argv), repeat=bool(repeated),
                   repeat_reason=repeat_reason if repeated else "")
        self.dispatch_sequence += 1
        reservation = dispatch.DispatchReservation("D%06d" % self.dispatch_sequence,
            self.identifier, route.identifier, getattr(self.runner, "invocation_id", ""), arguments)
        self.dispatch_depth += 1
        previous_dispatch, self.dispatch_route = self.dispatch_route, route
        previous_reservation = getattr(self.runner, "dispatch_reservation", None)
        self.runner.dispatch_reservation = reservation

        def attach(result):
            if isinstance(result, models.CommandResult):
                # A returned/exception-attached terminal result proves an
                # attempted dispatch even for an explicitly synthetic fixture.
                reservation.entered = True
                reservation.settled = result.actor_state == "terminated"
                reservation.command_id = getattr(result.provenance, "command_id", "")
                result.recovery_route_id = route.identifier
                result.recovery_owner_id = self.identifier
                result.dispatch_receipt = reservation.receipt()
                self.dispatch_receipts[reservation.reservation_id] = result.dispatch_receipt

        try:
            result = callback()
        except BaseException as exc:
            terminal = getattr(exc, "command_result", None)
            attach(terminal)
            if not reservation.entered:
                route.attempts -= 1
                self.used -= 1
                route.attempted_argv.pop()
                self.event(route, "reservation-released", argv=list(argv), reason=str(exc),
                           dispatch=dataclasses.asdict(reservation.receipt()))
            else:
                self.event(route, "attempted", argv=list(argv), reason=str(exc),
                           dispatch=dataclasses.asdict(reservation.receipt()))
            raise
        finally:
            self.dispatch_receipts[reservation.reservation_id] = reservation.receipt()
            self.runner.dispatch_reservation = previous_reservation
            self.dispatch_depth -= 1
            self.dispatch_route = previous_dispatch
        attach(result)
        self.event(route, "attempted", argv=list(argv), status=getattr(result, "returncode", None),
                   command_id=getattr(getattr(result, "provenance", None), "command_id", ""),
                   dispatch=dataclasses.asdict(reservation.receipt()))
        return result

    def run(self, route, argv, before_launch=None, repeat_reason="", **kwargs):
        kwargs["timeout"] = self.timeout(route, kwargs.get("timeout", 0))
        return self.dispatch(route, argv, lambda: self.runner.run(argv, **kwargs), before_launch, repeat_reason)

    @staticmethod
    def timeout(route, requested):
        if route.deadline_monotonic is None:
            return requested
        remaining = max(0.001, route.deadline_monotonic - time.monotonic())
        return min(float(requested), remaining) if requested else remaining


def recovery_controller(runner, config=None):
    controller = vars(runner).get("recovery_controller")
    if not isinstance(controller, RecoveryController):
        controller = RecoveryController(config or models.Config(), runner)
        runner.recovery_controller = controller
    elif config is not None:
        controller.configure(config)
    return controller
