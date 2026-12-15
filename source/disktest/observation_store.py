"""Ordered, detached observation projections without retained duplicate records."""
import copy
from collections.abc import Sequence


class ObservationSnapshots(Sequence):
    """A read-only sequence of independently detached, on-demand snapshots.

    The command supervisor owns the canonical records. A report or a caller can
    mutate any returned dict without altering that evidence. The projection only
    retains one ordered identifier per command, never another complete history.
    """
    def __init__(self, records):
        self._records = records
        self._identifiers = []

    def _append_identifier(self, identifier):
        if identifier not in self._records:
            raise ValueError("Observation snapshot requires an owned record")
        self._identifiers.append(identifier)

    def __len__(self):
        return len(self._identifiers)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [copy.deepcopy(self._records[key]) for key in self._identifiers[index]]
        return copy.deepcopy(self._records[self._identifiers[index]])

    def __iter__(self):
        for key in self._identifiers:
            yield copy.deepcopy(self._records[key])

    def command_order(self):
        """Stream immutable ordering facts, retaining duplicates and input order."""
        for key in self._identifiers:
            row = self._records[key]
            yield row.get("command_id"), tuple(row.get("argv") or ())

    def __deepcopy__(self, memo):
        # Qualification reporting intentionally materializes an independent list
        # only when the report is requested.
        return [copy.deepcopy(self._records[key], memo) for key in self._identifiers]
