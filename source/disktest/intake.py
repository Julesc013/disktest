"""Typed intake for the offline session. Prompts are view-independent IDs."""
from dataclasses import replace

from .operator_io import LEVELS

from .model import Health, Order, Target, observed_label, reference, valid_text
from .policy import plan, _read
from .session import Session


class Intake:
    def __init__(self, rules, *, allow_writes, scratch=False, discard=False,
                 long_step="auto", extended_self_test=False, tail_sample=False, short_self_test=False,
                 journal=None, session_id=None, binding=None, simulation=False, output=None, transfer_blocks=None):
        self.transfer_blocks = transfer_blocks
        self.output = output
        self.preview_witness = None
        self.journal, self.session_id, self.binding = journal, session_id, binding
        self.simulation = simulation is True
        self.prompt = "picker"
        self._rules = rules
        self._requested = (allow_writes, scratch, discard, long_step, extended_self_test, tail_sample, short_self_test)
        self.preview = None
        self.session = None
        self.layout = None

    @property
    def optional_reference(self):
        return _read(self._rules)[0].get("allow_missing_order", False)

    @property
    def suggested_brand(self):
        return observed_label(self.target.brand)

    def answer(self, value, *, layout=None):
        if layout is not None and (self.prompt != "inspect" or not isinstance(value, Health)):
            raise ValueError("layout belongs to the inspection response")
        if self.prompt == "picker" and isinstance(value, Target):
            self.target = value
            self.prompt = "inspect"
        elif self.prompt == "inspect" and isinstance(value, Health):
            self.initial = value
            self.layout = layout
            self.prompt = "quality-order"
        elif self.prompt == "quality-order" and isinstance(value, str):
            self.number = None if value == "" and self.optional_reference else reference(value)
            self.prompt = "order-brand"
        elif self.prompt == "order-brand" and (value is None or isinstance(value, str)):
            # None omits the order brand. Empty input accepts the observed suggestion.
            maker = "" if value is None else self.suggested_brand if value == "" else value.strip()
            if not valid_text(maker, empty=value is None):
                raise ValueError("enter a brand")
            order = Order(self.number, maker, *self._requested, observed_brand=value == "")
            self.preview = plan(self.target, order, self._rules, layout=self.layout)
            self.prompt = "transfer" if self.preview.transfer else "recording"
        elif self.prompt == "recording" and value in LEVELS:
            if self.output and self.output.level != value:
                raise ValueError("operator file level differs from choice")
            self.level = value
            self._prepare(self.preview)
            self.prompt = "log-header-and-preview"
        elif self.prompt == "log-header-and-preview" and value == "approve":
            self.start(self.preview)
        else:
            raise ValueError("unexpected response for " + self.prompt)

    def available_workloads(self, offered):
        """Ask the same resolver about changes to just the principal workload."""
        if self.prompt not in ("transfer", "recording") or self.session is not None:
            raise PermissionError("workload selection requires the inspected order")
        return tuple(mode for mode in offered if not plan(
            self.target, replace(self.preview.order, long_step=mode), self._rules, layout=self.layout).transfer)

    def select_alternative(self, mode, offered):
        if self.prompt != "transfer" or mode not in self.available_workloads(offered):
            raise PermissionError("alternative is unavailable for this order")
        self.preview = plan(self.target, replace(self.preview.order, long_step=mode),
                            self._rules, layout=self.layout)
        self.prompt = "recording"

    def _prepare(self, proposed):
        if self.journal is not None and self.binding is not None:
            self.binding.check(self.target)
            self.journal.check_ready(self.preview_witness)
            header = self.binding.preview(self.session_id, proposed, self.initial)
            self.journal.check_capacity(proposed.procedure.evidence_records(
                self.target.blocks, proposed.surface, self.transfer_blocks), preview=header)
            self.preview_witness = self.journal.preview(header)
            if self.output is not None:
                self.output.emit(header, self.preview_witness.sequence)
        self.preview = proposed

    def propose(self, **changes):
        """Resolve a draft against the inspected target without issuing a preview."""
        if self.prompt != "log-header-and-preview" or self.session is not None:
            raise PermissionError("edits require a pending preview")
        if not changes or set(changes) - {"long_step", "scratch", "discard", "extended_self_test", "tail_sample", "short_self_test"}:
            raise ValueError("only workload choices can change in the preview")
        order = replace(self.preview.order, **changes)
        if order == self.preview.order:
            return self.preview
        proposed = plan(self.target, order, self._rules, layout=self.layout)
        if proposed.transfer:
            raise PermissionError(proposed.transfer)
        return proposed

    def edit(self, **changes):
        proposed = self.propose(**changes)
        if proposed is not self.preview:
            self._prepare(proposed)
        return proposed

    def start(self, preview):
        if self.prompt != "log-header-and-preview" or preview is not self.preview or self.session is not None:
            raise PermissionError("Start requires the latest pending preview")
        if not self.simulation:
            if self.journal is None or self.binding is None or self.preview_witness is None:
                raise PermissionError("need private evidence and a held target binding")
            self.journal.check_ready(self.preview_witness)
            self.binding.check(self.target)
        session = Session(preview, inspection=self.initial, journal=self.journal,
                          session_id=self.session_id, binding=self.binding, output=self.output,
                          transfer_blocks=self.transfer_blocks)
        session.approve(preview)
        self.session = session
        self.prompt = "running"
