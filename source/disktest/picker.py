"""Drive-first selection over one supplied Linux inventory. No path is opened."""
from dataclasses import dataclass, replace
from typing import Tuple

from .console import safe_text
from .progress import amount
from .model import Target
from .topology import DeviceNumber, Scope, admissions


@dataclass(frozen=True)
class Drive:
    target: Target
    device: DeviceNumber
    path: str
    transport: str
    controller: str
    model: str
    serial: str
    namespace: str
    identification_bytes: int = 0


@dataclass(frozen=True)
class Row:
    drive: Drive
    paths: Tuple[str, ...]
    scope: Scope

    def describe(self):
        d, t = self.drive, self.drive.target
        return safe_text("%s  %s/%s  %s  %s  %d B PI%d  %s  %s" %
                         (d.path, d.transport, d.controller, t.media.upper(), amount(t.logical*t.blocks,"B"),
                          t.logical, t.pi, d.model, d.serial), True)


@dataclass(frozen=True)
class Inventory:
    rows: Tuple[Row, ...]
    excluded: Tuple[Tuple[str, str], ...]

    def lines(self):
        for index, row in enumerate(self.rows, 1):
            yield "%d  %s" % (index, row.describe())


def _key(row):
    d = row.drive
    bus, driver = d.transport.upper(), d.controller.lower()
    # The host driver describes attachment. A SATA device behind a SAS
    # controller belongs with the other devices on the same controller.
    if bus=="USB" or driver in ("usb","uas","usb-storage"):
        rank = 4
    elif bus=="SAS" or "sas" in driver or driver in ("isci","smartpqi","hpsa","pm80xx"):
        rank = 0
    elif bus in ("ATA","SATA","SCSI","IDE","PATA"):
        rank = 1
    elif bus=="NVME":
        rank = 2
    else:
        rank = 3
    return rank, d.controller, d.target.identity, d.namespace, d.path


class Picker:
    current = None

    def refresh(self, topology, drives):
        self.current = None
        groups, paths = {}, set()
        for d in drives:
            if (type(d) is not Drive or type(d.target) is not Target
                    or any(type(s) is not str or not s.strip() for s in
                           (d.path, d.namespace, d.transport, d.controller, d.model, d.serial))
                    or d.path in paths or not d.path.startswith("/dev/")
                    or any(p in ("", ".", "..") for p in d.path.split("/")[2:])
                    or not d.path.isprintable()):
                raise ValueError("ambiguous selection path or missing identity")
            paths.add(d.path)
            groups.setdefault(d.device, []).append(d)
        rows, excluded = [], []
        try:
            lookup = admissions(topology)
        except PermissionError as exc:
            self.current = Inventory((), tuple(sorted((path,str(exc)) for path in paths)))
            return self.current
        for device, group in groups.items():
            group.sort(key=lambda d: (d.path.count("/"), d.path))
            d, *aliases = group
            try:
                scope = lookup(device)
                if (scope.identity != d.target.identity or type(d.target.instance) is not int
                        or scope.instance != d.target.instance or d.target.exclusive is not True):
                    raise PermissionError("inventory does not match an exclusively available object")
                if any(replace(alias, path=d.path) != d or not d.target.matches(alias.target)
                       for alias in aliases):
                    raise PermissionError("aliases disagree on the selected object")
                rows.append(Row(d, tuple(sorted(a.path for a in group)), scope))
            except PermissionError as exc:
                excluded.extend((a.path, str(exc)) for a in group)
        self.current = Inventory(tuple(sorted(rows, key=_key)), tuple(sorted(excluded)))
        return self.current

    def select(self, snapshot, value):
        if snapshot is None or snapshot is not self.current:
            raise PermissionError("inventory changed, select from the current view")
        if type(value) is int and 1 <= value <= len(snapshot.rows):
            return snapshot.rows[value-1]
        if type(value) is str:
            for row in snapshot.rows:
                if value in row.paths:
                    return row
        raise PermissionError("absent, hidden or ambiguous selection")


def drive_choices(snapshot, unavailable):
    """Resolve text against this display only. No path normalisation or opens."""
    exact, prefixes = {}, {}
    for index, row in enumerate(snapshot.rows, 1):
        for path in row.paths:
            exact[path[5:].lower()] = index
    for name in unavailable:
        exact[name[5:].lower()] = name
    for name, target in exact.items():
        for n in range(1,len(name)):
            prefix = name[:n]
            if prefixes.setdefault(prefix, target) != target:
                prefixes[prefix] = None
    prefixes.update(exact)
    choices = {str(i):i for i in range(1,len(snapshot.rows)+1)}
    for spelling, result in prefixes.items():
        for lead in ("", "/dev/", "dev/", "dev "):
            choices[lead+spelling] = result
    return choices
