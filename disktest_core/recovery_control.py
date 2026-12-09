"""Bounded recovery dispatch, budgets and operator decisions."""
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
    """One invocation's optional recovery choices and additional-command budget.

    A route is bound to its original failed logical attempt and target epoch.
    Required containment/current-state observations use an explicit safety
    context; a failed safety query's optional replacement creates its own route
    and is charged normally. Merely calling a retry 'investigation' does not
    exempt it. Reservations are released only for a refusal before dispatch.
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
            raise runtime_errors.CheckError("Recovery requires auto/ask/stop and 0 through 5 additional attempts")
        self.config = config
        self.shared_limit = min(16, 8 * config.retries)

    @property
    def remaining(self):
        return max(0, self.shared_limit - self.used)

    @remaining.setter
    def remaining(self, value):
        if type(value) is not int or not 0 <= value <= self.remaining:
            raise runtime_errors.CheckError("Recovery allowance cannot be increased by resetting a counter")
        self.used = self.shared_limit - value

    def event(self, route, state, **details):
        record = {"route_id": route.identifier, "route": route.kind,
                  "target_epoch": route.target_epoch, "original_command": route.original_command,
                  "state": state, "time": evidence_ledger.EvidenceLedger.timestamp(),
                  "route_attempts": route.attempts, "route_limit": route.limit,
                  "shared_used": self.used, "shared_limit": self.shared_limit}
        record.update(copy.deepcopy(details))
        self.events.append(record)
        self.ui.event('recovery.transition', record, 'debug')
        return record

    def route(self, kind, original=None, target_epoch="", reason="", cap=None):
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
            declared = dispatch.RECOVERY_ROUTES[kind]
            limit = min(self.config.retries, declared if declared is not None else self.config.retries,
                        cap if cap is not None else self.config.retries)
            route = dispatch.RecoveryRoute("R%03d" % (len(self.routes) + 1), kind, str(target_epoch), command, reason, limit)
            seconds = {"optional-syntax": 90.0, "smart-query": 90.0, "inventory-syntax": 30.0,
                       "kernel-syntax": 45.0, "diagnostic-range": 120.0,
                       "investigation": 225.0, "setup-investigation": 225.0}.get(kind)
            if seconds is not None:
                route.deadline_monotonic = time.monotonic() + seconds
            self.routes[key] = route
            self.event(route, "proposed", reason=reason)
        return self.routes[key]

    def available(self, route):
        if not any(item is route for item in self.routes.values()):
            raise runtime_errors.CheckError("Recovery route belongs to another invocation")
        if self.config.recovery == "stop":
            return "Optional recovery is disabled by --recovery stop"
        if route.attempts >= route.limit or self.remaining <= 0:
            return "Optional recovery allowance is exhausted"
        if route.deadline_monotonic is not None and time.monotonic() >= route.deadline_monotonic:
            return "Optional recovery time allowance is exhausted"
        state = vars(self.runner)
        if state.get("active") is not None or state.get("blocked_reason"):
            return "Native activity or supervision is unresolved"
        if self.ui.output_failed or self.ui.log_failed:
            return "Evidence output is unavailable"
        if route.decision is False:
            return "Optional recovery was declined"
        return ""

    def authorize(self, route):
        refusal = self.available(route)
        if refusal:
            self.event(route, "not-admitted", reason=refusal)
            raise dispatch.RecoveryDenied(refusal)
        if route.decision is None:
            if self.config.recovery == "ask":
                if vars(self.runner).get("interactive") is not True:
                    route.decision = False
                    self.event(route, "not-admitted", reason="Ask requires an explicit interactive recovery decision")
                    raise dispatch.RecoveryDenied("Optional recovery needs an interactive choice with --recovery ask")
                self.ui.text(route.reason or "A bounded read-only alternative is available.", role="recovery")
                try:
                    prompt = "Wait for cooling before this step" if route.kind == "cooling" else "Attempt this bounded recovery"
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

    def dispatch(self, route, argv, callback, before_launch=None):
        if route.kind in ("surface-resume", "surface-retest"):
            target = getattr(self.runner, "target_context", None)
            original = getattr(self.runner, "_terminal_sources", {}).get(route.original_command)
            if (before_launch is None or target is None or original is None or
                    not any(item is route for item in self.routes.values()) or target.epoch != route.target_epoch):
                raise runtime_errors.CheckError("Surface recovery requires its original owned target and a fresh effect gate")
            record = self.runner.terminal_observation(original, target)
            if record["actor_state"] != "terminated" or record["cleanup_causes"] or original.skipped:
                raise runtime_errors.CheckError("Surface recovery requires a settled unskipped original worker")
            allowed = (surface_recovery.retryable(original, target.logical, self.runner)
                        and surface_recovery.allowed_resume(original.argv, argv, target)
                        if route.kind == "surface-resume" else
                        not original.interrupted and not original.timed_out and not original.truncated
                        and original.returncode != 0 and "path-or-media" in command_contracts.command_failure_causes(original)
                        and surface_recovery.allowed_zero_retest(original, argv, target))
            if not allowed:
                raise runtime_errors.CheckError("Surface recovery would expand or change the reviewed native effect")
        else:
            validate_recovery_command(argv)
        refusal = self.available(route)
        if refusal:
            self.event(route, "not-admitted", reason=refusal)
            raise dispatch.RecoveryDenied(refusal)
        if before_launch is not None:
            try:
                with self.safety():
                    before_launch()
            except BaseException as exc:
                self.event(route, "not-admitted", reason=str(exc))
                raise
        self.authorize(route)
        arguments = tuple(argv)
        # Repeating an exact query can be a bounded readiness/range observation.
        # Syntax alternatives, however, cannot cycle through the same argv.
        if route.kind in ("optional-syntax", "read-engine", "smart-query", "inventory-syntax", "kernel-syntax") and arguments in route.attempted_argv:
            self.event(route, "not-admitted", reason="Equivalent adapter cycle", argv=list(argv))
            raise dispatch.RecoveryDenied("This compatibility command was already attempted for the same failure")
        route.attempts += 1
        self.used += 1
        route.attempted_argv.append(arguments)
        self.event(route, "reserved", argv=list(argv))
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

    def run(self, route, argv, before_launch=None, **kwargs):
        kwargs["timeout"] = self.timeout(route, kwargs.get("timeout", 0))
        return self.dispatch(route, argv, lambda: self.runner.run(argv, **kwargs), before_launch)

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
