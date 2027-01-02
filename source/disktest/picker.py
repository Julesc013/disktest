"""One read-only inventory. Only the selected reference enters normal intake."""
from dataclasses import dataclass, replace
from pathlib import Path
import re

from . import device, terminal
from .model import Device, TargetRequest, Unsafe
from .output import magnitude, size

LINKS = ("SAS HBA", "SCSI", "ATA", "NVMe", "FC", "iSCSI", "MMC", "USB")


@dataclass(frozen=True)
class Row:
    name: str
    disk: Device | None
    link: str = "Unknown"
    controller: str = ""
    place: tuple = ("", None)
    mounts: str = ""
    restriction: str = ""
    context: str = ""
    number: int | None = None

    @property
    def hidden(self):
        return bool(self.restriction) or self.link not in LINKS


def attachment(disk):
    path = (disk.controller or "").lower()
    bus = (disk.transport or "").lower()
    if "/usb" in path or bus == "usb":
        return "USB"
    if "/rport-" in path or bus in ("fc", "fibre"):
        return "FC"
    if re.search(r"/session\d+", path) or bus == "iscsi":
        return "iSCSI"
    if "/virtual/" in path:
        return "Virtual"
    host = re.search(r"/(host[0-9]+)/", path)
    if ("/end_device-" in path or "/sas" in path or bus == "sas" or
            (host and (device.SYS.parent.parent / "class/sas_host" / host[1]).exists())):
        return "SAS HBA"
    if "/nvme" in path or bus == "nvme":
        return "NVMe"
    if "/mmc" in path or bus == "mmc":
        return "MMC"
    if re.search(r"/(ata|ide)\d+", path):
        return "ATA"
    if "/target" in path or bus == "scsi":
        return "SCSI"
    return "ATA" if bus in ("ata", "sata", "pata", "ide") else "Unknown"


def location(disk):
    """Report an exposed slot or direct PHY. No inference of cable or bay order."""
    hardware = Path(disk.controller) / "device"
    slots = {device.optional(p/"slot") for p in hardware.glob("enclosure_device:*")}
    if len(slots) == 1:
        slot = slots.pop()
        if slot and slot.isdecimal():
            return "Slot", int(slot)
    for base in Path(disk.controller).parents:
        if base.name.startswith("end_device-"):
            transport = base/"sas_device"/base.name
            bay = device.optional(transport/"bay_identifier")
            if bay and bay.isdecimal() and int(bay) < 255:
                return "Bay", int(bay)
            if "/expander-" not in str(base):
                phys = list(base.parent.glob("phy-*"))
                if len(phys) == 1:
                    value = device.optional(phys[0]/"phy_identifier")
                    if value and value.isdecimal():
                        return "PHY", int(value)
            break
    return "", None


def row(disk, *, restriction="", place=None, mounts="", context=""):
    link = attachment(disk)
    if place is None:
        place = location(disk) if link == "SAS HBA" and disk.controller else ("", None)
    controller = (disk.controller or "").split("/host", 1)[0] if link == "SAS HBA" else ""
    return Row(disk.path.name, disk, link, controller, place, mounts, restriction, context)


def natural(value):
    return tuple(int(t) if t.isdigit() else t for t in re.split(r"(\d+)", value))


def arrange(rows):
    """Number ordinary drives first. Uncertain and protected observations have no number."""
    rows = list(rows)
    positions = {}
    for item in rows:
        if item.place[1] is not None:
            positions.setdefault(item.controller, []).append(item.place)
    def order(item):
        places = positions.get(item.controller, ())
        comparable = len({label for label, _ in places}) == 1 and places.count(item.place) == 1
        position = item.place[1] if comparable else None
        group = LINKS.index(item.link) if item.link in LINKS else len(LINKS)
        return (bool(item.restriction), item.hidden, group, natural(item.controller),
                position is None, position, natural(item.name))
    return [replace(item, number=None if item.restriction else n)
            for n, item in enumerate(sorted(rows, key=order), 1)]


def snapshot(block=Path("/sys/class/block")):
    """Read shared facts once. Leave SMART, writer enumeration and approval to intake."""
    issues = []
    lines = (device.PROC/"self/mountinfo").read_text(errors="surrogateescape").splitlines()
    mounts = device.parse_mounts(lines)
    indirect = device.indirect_mounts(lines, mounts)
    if not any(m.path == Path("/") for m in mounts):
        issues.append("Root mount unknown")
    swap = device.active_swaps(issues)
    try:
        boot = device.active_boot_guids()
    except (OSError, ValueError) as exc:
        issues.append(f"Boot identity unknown — {exc}")
        boot = set()
    items = []
    for entry in block.iterdir():
        try:
            if (entry / "partition").exists():
                continue
            disk = device.resolve(entry.name)
            graph = device.related(disk.dev_id)
            problems = issues.copy()
            boot_ids = device.protected_boot_ids(graph, problems, boot)
            problems.extend(device.indirect_use(indirect, graph, boot_ids))
            system = device.protect(graph, mounts, boot_ids)
            paths = ", ".join(str(m.path) for m in mounts if m.dev_id in graph)
            reason = ("System" if system else "Active swap" if swap & graph.keys() else
                      problems[0] if problems else "Missing disk sequence" if disk.generation is None else "")
            members = [device.node(i).name for i in graph if i != disk.dev_id]
            items.append(row(disk, restriction=reason, mounts=paths, context=" ".join(sorted(members))))
        except (OSError, ValueError, KeyError, Unsafe) as exc:
            items.append(Row(entry.name, None, restriction=str(exc)))
    # Two aliases never earn two test numbers. Retain the actual observed paths.
    for i, item in enumerate(items):
        if not item.disk or not item.disk.stable_id:
            continue
        aliases = [r.name for r in items if r.disk and r.name != item.name and
                   device.same_wwid(r.disk.stable_id, item.disk.stable_id)]
        if aliases:
            items[i] = replace(item, restriction=item.restriction or "Multiple paths",
                               context=" ".join([item.context, *aliases]).strip())
    return arrange(items)


def request(item, inspect):
    return TargetRequest(item.name, inspect or bool(item.restriction), item.disk)


def frame(panel, rows, focus, hidden, token, notice):
    width = panel.width
    count = len(rows)
    room = panel.height - 5
    start = min(max(0, count-room), max(0, focus-room//2))
    suffix = f"   {start+1}–{start+room} of {count}" if count > room else ""
    lines = [(f"Select drive   {count} shown   {hidden} hidden{suffix}", "title")]
    space = max(0, width - 57)

    def columns(mark, number, name, link, amount, model, state):
        detail = ""
        if space >= 8:
            detail = "  " + terminal.fit(model, space-2)
            detail += " " * max(0, space-terminal.cells(detail))
        return f"{mark}{number:>3}  {name:<12} {link:<7} {amount:>10}{detail}  {state}"

    lines.append((columns(" ", "#", "Device", "Link", "Capacity", "Model / slot", "Use"), "dim"))
    for i, item in enumerate(rows[start:start+room], start):
        disk = item.disk
        amount = magnitude(disk.capacity_bytes) if disk else "?"
        label, slot = item.place
        place = f"{label} {slot}  " if slot is not None else ""
        model = place + ((disk.model or "-") if disk else "")
        state = ("Inspect " + item.restriction) if item.restriction else item.mounts or "Unmounted"
        tone = "focus" if i == focus else "dim" if item.restriction else "warn" if item.mounts else ""
        lines.append((columns(">" if i == focus else " ", item.number or "-", item.name,
                              item.link, amount, model, state), tone))
    detail = "Refresh" if count else "No drives shown. H reveals hidden devices. Type a name."
    if focus >= 0:
        item = rows[focus]
        disk = item.disk
        detail = "  ".join(filter(None, (item.name, item.restriction, item.mounts,
                                         size(disk.capacity_bytes) if disk else "",
                                         (disk.serial or disk.stable_id) if disk else "", item.context)))
    lines.extend([(notice or detail, "warn" if notice else "action"),
                  ("↑↓ Move   H Hidden   R Refresh   Q Quit   # or name", ""),
                  ("Device > " + token, "title")])
    return lines


def select(panel, items, inspect):
    token = notice = ""
    reveal = False
    focus = -1
    while True:
        rows = [r for r in items if reveal or not r.hidden]
        panel.paint(frame(panel, rows, focus, len(items)-len(rows), token, notice))
        key = panel.key()
        notice = ""
        if key == "escape" or (not token and key.lower() == "q"):
            raise Unsafe("Selection cancelled")
        if key in ("paste", "unknown"):
            token = ""
            notice = "Enter one selection at a time."
        elif key in ("up", "down", "left", "right"):
            if token:
                continue
            if key == "left":
                focus = -1
            elif key == "right":
                focus = len(rows)-1
            elif key == "down":
                focus = focus+1 if focus+1 < len(rows) else -1
            else:
                focus = focus-1 if focus >= 0 else len(rows)-1
        elif key == "backspace":
            token = token[:-1]
        elif not token and key.lower() == "h":
            reveal = not reveal
            focus = next((i for i, r in enumerate(items) if r.hidden), -1) if reveal else -1
        elif not token and (key.lower() == "r" or (key == "enter" and focus < 0)):
            items = snapshot()
            focus = -1
        elif key == "enter":
            if token.isdecimal():
                focus = next((i for i, r in enumerate(rows) if r.number == int(token)), -1)
                if focus < 0:
                    notice, token = "No such visible number.", ""
                    continue
            elif token:
                match = next((r for r in items if token in (r.name, "/dev/" + r.name)), None)
                return replace(request(match, inspect), reference=token) if match else TargetRequest(token, inspect)
            panel.paint(frame(panel, rows, focus, len(items)-len(rows), rows[focus].name, ""))
            return request(rows[focus], inspect)
        elif len(key) == 1 and not key.isspace():
            if len(token) >= 255:
                raise Unsafe("Device name too long")
            token += key


def choose(log, inspect):
    if terminal.available(log):
        try:
            items = snapshot()
            with terminal.Panel(log) as panel:
                return select(panel, items, inspect)
        except (terminal.Resize, OSError, ValueError) as exc:
            log.say(f"Switching to direct entry — {str(exc) or 'terminal resized'}", "warn")
    return TargetRequest(log.ask("Device > "), inspect)
