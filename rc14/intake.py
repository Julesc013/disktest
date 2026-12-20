"""Typed intake for the offline session. Prompts are view-independent IDs."""
import re

from .model import Health, Order, Target
from .policy import plan
from .session import Session


class Intake:
    def __init__(self, rules, *, allow_writes, scratch=False, discard=False,
                 long_step="auto", extended_self_test=False,
                 journal=None, session_id=None, binding=None, simulation=False):
        self.journal, self.session_id, self.binding = journal, session_id, binding
        self.simulation = simulation is True
        self.prompt = "picker"
        self._rules = rules
        self._requested = (allow_writes, scratch, discard, long_step, extended_self_test)
        self.preview = None
        self.session = None
        self.layout = None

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
        elif self.prompt == "quality-order" and isinstance(value, str) and re.fullmatch(
                r"QO[0-9]{6}", value):
            self.number = value
            self.prompt = "order-brand"
        elif self.prompt == "order-brand" and isinstance(value, str) and value.strip():
            order = Order(self.number, value, *self._requested)
            self.preview = plan(self.target, order, self._rules, layout=self.layout)
            self.prompt = "transfer" if self.preview.transfer else "recording"
        elif self.prompt == "recording" and value in ("none", "concise", "normal", "verbose", "debug"):
            self.level = value
            self.prompt = "log-header-and-preview"
        elif self.prompt == "log-header-and-preview" and value == "approve":
            if not self.simulation:
                if self.journal is None or self.binding is None:
                    raise PermissionError("need private evidence and a held target binding")
                self.journal.check_ready()
                self.binding.check(self.target)
            session = Session(self.preview, inspection=self.initial, journal=self.journal,
                              session_id=self.session_id, binding=self.binding)
            session.approve(self.preview)
            self.session = session
            self.prompt = "running"
        else:
            raise ValueError("unexpected response for " + self.prompt)
