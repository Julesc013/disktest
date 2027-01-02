"""One read-only inventory. Only the selected reference enters normal intake."""
from collections import Counter
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
import re

from . import device, terminal
from .model import Device, TargetRequest, Unsafe
from .output import TEST_LOG_WIDTH, magnitude, size

ADAPTERS = ("SAS", "SCSI", "FC", "ATA", "NVMe", "iSCSI", "MMC", "USB")
PCI = re.compile(r"[\da-f]{4}:[\da-f]{2}:[\da-f]{2}\.[0-7]", re.I)
NO_PLACE = ("", None)


@dataclass(frozen=True)
class Row:
    name: str
    disk: Device | None
    adapter: str = "Unknown"
    controller: str = ""
    link: str = "—"
    place: tuple = NO_PLACE
    rate: str = "—"
    mounts: str = ""
    restriction: str = ""
    context: str = ""
    number: int | None = None
    port: str = ""

    @property
    def hidden(self):
        return bool(self.mounts or self.restriction) or self.adapter not in ADAPTERS

    @property
    def inspection(self):
        return self.restriction or ("Remote" if self.adapter in device.REMOTE else "")


def pci_slots():
    """Use only unambiguous endpoint addresses supplied by the platform."""
    slots = {}
    try:
        for slot in (device.SYS.parent.parent / "bus/pci/slots").iterdir():
            address = device.optional(slot / "address")
            if address:
                slots[address] = None if address in slots else slot.name
    except OSError:
        return {}
    return slots


def sas_path(root):
    """A drive-side SAS target and a single direct PHY, if exposed."""
    for end in root.parents:
        if end.name.startswith("end_device-"):
            target = end / "sas_device" / end.name
            if "/expander-" not in str(end):
                phys = list(end.parent.glob("phy-*"))
                if len(phys) == 1:
                    return target, phys[0] / "sas_phy" / phys[0].name
            return target, None
    return None, None


def location(root, target, phy):
    slots = {device.optional(p/"slot") for p in (root/"device").glob("enclosure_device:*")}
    if len(slots) == 1:
        slot = slots.pop()
        if slot and slot.isdecimal() and len(slot) < 10:
            return "Slot", int(slot)
    if target:
        bay = device.optional(target/"bay_identifier")
        if bay and bay.isdecimal() and len(bay) <= 3 and int(bay) < 255:
            return "Bay", int(bay)
    if phy:
        value = device.optional(phy/"phy_identifier")
        if value and value.isdecimal() and len(value) <= 3:
            return "PHY", int(value)
    return NO_PLACE


def gigabits(value):
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:Gbps|Gbit(?:/s)?|Gb/s)", value or "", re.I)
    return f"{float(match[1]):g} Gb/s" if match else "—"


def row(disk, *, restriction="", place=None, mounts="", context="", slots=None):
    """Snapshot display facts once. Never query SMART or infer a cable from a disk name."""
    if not disk.capacity_bytes:
        restriction = restriction or "No media"
    adapter = device.attachment(disk)
    root = Path(disk.controller or "")
    pci = next((p for p in root.parents if PCI.fullmatch(p.name)), None)
    host = next((p for p in reversed(root.parts) if re.fullmatch(r"host\d+", p)), "")
    controller = pci.name if pci else host
    bus = (disk.link_hint or disk.transport or "").lower()
    link = {"scsi": "SCSI", "sas": "SCSI", "ata": "ATA", "sata": "SATA",
            "ide": "PATA", "pata": "PATA", "nvme": "NVMe", "mmc": "MMC"}.get(bus, "—")
    if not bus and adapter in ("SCSI", "FC", "iSCSI") and "/target" in str(root):
        link = "SCSI"
    rate = "—"
    port = ""
    classes = device.SYS.parent.parent / "class"
    try:
        if adapter == "SAS":
            target, phy = sas_path(root)
            if place is None:
                place = location(root, target, phy)
            protocols = device.optional(target/"target_port_protocols") if target else None
            flags = set(re.findall("[a-z]+", (protocols or "").lower()))
            if "sata" in flags and "ssp" not in flags:
                link = "SATA"
            elif "ssp" in flags and "sata" not in flags:
                link = "SCSI"
            if phy:
                rate = gigabits(device.optional(phy/"negotiated_linkrate"))
        elif adapter == "ATA":
            port = next((p for p in root.parts if re.fullmatch(r"(ata|ide)\d+", p)), "")
            if port.startswith("ata"):
                rate = gigabits(device.optional(classes/"ata_link"/("link"+port[3:])/"sata_spd"))
                if rate != "—" and link in ("ATA", "SCSI", "—"):
                    link = "SATA"
            elif port.startswith("ide"):
                link = "PATA"
        elif adapter == "NVMe" and pci:
            speed = device.optional(pci/"current_link_speed") or ""
            lanes = device.optional(pci/"current_link_width")
            if (match := re.match(r"([\d.]+) GT/s", speed)) and lanes and lanes.isdecimal():
                rate = f"{match[1]} GT/s x{lanes}"
        elif adapter == "FC" and host:
            rate = gigabits(device.optional(classes/"fc_host"/host/"speed"))
        elif adapter == "USB":
            usb = next((p for p in root.parents if re.fullmatch(r"\d+-[\d.]+", p.name)), None)
            if usb:
                port = usb.name
                speed = device.optional(usb/"speed") or ""
                if re.fullmatch(r"\d+(?:\.\d+)?", speed):
                    rate = f"{float(speed)/1000:g} Gb/s" if float(speed) >= 1000 else speed+" Mb/s"
    except OSError:
        pass  # A disappearing optional attribute cannot remove a disk from the snapshot.
    if pci and slots and (slot := slots.get(controller.split(".")[0])):
        port = port or "PCI " + slot
    return Row(disk.path.name, disk, adapter, controller, link, place or NO_PLACE, rate,
               mounts, restriction, context, port=port or host)


def natural(value):
    return tuple(int(t) if t.isdigit() else t for t in re.split(r"(\d+)", value))


def arrange(rows):
    """Use one ordering for every family. H appends rows without disturbing choices."""
    rows = list(rows)
    positions = Counter((r.controller, r.place) for r in rows if r.place[1] is not None)
    rows = [replace(r, place=NO_PLACE) if positions[r.controller, r.place] > 1 else r for r in rows]

    def order(item):
        group = ADAPTERS.index(item.adapter) if item.adapter in ADAPTERS else len(ADAPTERS)
        label, index = item.place
        return (item.hidden, item.hidden and bool(item.inspection), group, natural(item.controller),
                index is None, label, index, natural(item.name))

    choices = iter(range(1, len(rows)+1))
    return [replace(item, number=None if item.inspection else next(choices))
            for item in sorted(rows, key=order)]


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
    slots = pci_slots()
    items = []
    identities = {}
    for entry in block.iterdir():
        try:
            if device.is_partition(entry):
                continue
            disk = device.resolve(entry.name)
            identities[entry.name] = disk.stable_id
            graph = device.related(disk.dev_id)
            problems = issues.copy()
            boot_ids = device.protected_boot_ids(graph, problems, boot)
            problems.extend(device.indirect_use(indirect, graph, boot_ids))
            system = device.protect(graph, mounts, boot_ids)
            paths = ", ".join(str(m.path) for m in mounts if m.dev_id in graph)
            reason = ("System" if system else "Active swap" if swap & graph.keys() else
                      problems[0] if problems else "Missing disk sequence" if disk.generation is None else "")
            members = [device.node(i).name for i in graph if i != disk.dev_id]
            items.append(row(disk, restriction=reason, mounts=paths, slots=slots,
                             context=" ".join(sorted(members))))
        except (OSError, ValueError, KeyError, Unsafe) as exc:
            if entry.name not in identities:
                _, identities[entry.name] = device.peer_identity(entry)
            items.append(Row(entry.name, None, restriction=str(exc)))
    # Two aliases never earn two test numbers. Retain the actual observed paths.
    for i, item in enumerate(items):
        if not item.disk or not item.disk.stable_id:
            continue
        aliases = [name for name, unit in identities.items() if name != item.name and
                   device.same_wwid(unit, item.disk.stable_id)]
        if aliases:
            items[i] = replace(item, restriction=item.restriction or "Multiple paths",
                               context=" ".join([item.context, *aliases]).strip())
    return arrange(items)


def request(item, inspect):
    return TargetRequest(item.name, inspect or bool(item.inspection), item.disk)


# Display order is independent of the priority used to add columns.
FIELDS = ("Device", "Capacity", "Media", "Sector", "Use", "Model", "Serial", "ID",
          "Host", "Controller", "Place", "Link", "Rate")


def columns(width, digits=2):
    """Only add fields or expand them. A wider screen cannot lose information."""
    widths = {"Device": 9, "Capacity": 8, "Media": 5, "Use": 8, "Host": 5, "Link": 5}
    room = width - (digits + 2) - sum(widths.values()) - len(widths) + 1
    for name, target in (("Capacity", 9), ("Use", 10), ("Media", 6), ("Controller", 10), ("Place", 6),
                         ("Model", 7), ("Use", 11), ("Media", 9), ("Controller", 12),
                         ("Place", 7), ("Rate", 12), ("Model", 12), ("Serial", 11),
                         ("Sector", 6), ("ID", 20), ("Device", 12), ("Use", 18),
                         ("Host", 7), ("Place", 10), ("Model", 28), ("Serial", 22),
                         ("ID", 36), ("Use", 64)):
        if name in widths:
            extra = min(max(room, 0), target - widths[name])
            widths[name] += extra
            room -= extra
        elif room > target:
            widths[name] = target
            room -= target + 1
        else:
            break
    return widths


def table_line(widths, mark, number, values=None, digits=2):
    fields = []
    for label in FIELDS:
        if label not in widths:
            continue
        width = widths[label]
        value = terminal.fit((values[label] or "—") if values else label, width)
        fields.append(value + " " * (width - terminal.cells(value)))
    return f"{mark}{number:<{digits}} " + " ".join(fields).rstrip()


def frame(panel, rows, focus, hidden, token, notice, *, log=False):
    count = len(rows)
    room = panel.height - 5
    start = min(max(0, count-room), max(0, focus-room//2))
    suffix = f"   {start+1}–{start+room} of {count}" if count > room else ""
    lines = [(f"Select drive   {count} shown   {hidden} hidden{suffix}", "title")]
    digits = max(2, len(str(count + hidden)))
    widths = columns(TEST_LOG_WIDTH if log else panel.width, digits)
    lines.append((table_line(widths, " ", "#", digits=digits), "columns"))
    for i, item in enumerate(rows[start:start+room], start):
        disk = item.disk
        label, slot = item.place
        place = f"{label} {slot}" if slot is not None else item.port
        state = item.inspection
        controller = item.controller
        if widths.get("Controller", 12) < 12:
            controller = controller.removeprefix("0000:")
        if item.mounts:
            state = (state + " " + item.mounts).strip()
        medium = disk.medium if disk and item.adapter != "Virtual" else None
        if disk and disk.rpm:
            medium = f"{disk.rpm} rpm"
            if len(medium) > widths["Media"]:
                medium = str(disk.rpm)
        values = {"Device": item.name, "Host": item.adapter, "Controller": controller,
                  "Link": item.link, "Capacity": magnitude(disk.capacity_bytes) if disk else None,
                  "Media": medium, "Place": place, "Rate": item.rate, "Model": disk and disk.model,
                  "Serial": disk and disk.serial, "Sector": disk and str(disk.logical_bytes),
                  "ID": disk and disk.stable_id, "Use": state or "Unmounted"}
        tone = "focus" if i == focus else "dim" if item.inspection else "warn" if item.mounts else ""
        lines.append((table_line(widths, ">" if i == focus else " ", item.number or "-", values, digits), tone))
    detail = "Refresh" if count else "No drives shown. H reveals hidden devices. Type a name."
    if focus >= 0:
        item = rows[focus]
        disk = item.disk
        detail = "  ".join(filter(None, (item.name, item.inspection, item.mounts,
                                         size(disk.capacity_bytes) if disk else "",
                                         (disk.serial or disk.stable_id) if disk else "",
                                         item.controller, item.port, item.context)))
    if log:
        for item in rows[start:start+room]:
            if item.mounts or item.inspection:
                reason = "Inspect only — " + item.inspection if item.inspection else "Mounted"
                lines.append((f"  {item.name}  {reason}  {item.mounts}".rstrip(), ""))
    lines.extend([(notice or detail, "warn" if notice else "action"),
                  ("↑↓ Move   H Hidden   R Refresh   Q Quit   # or name", ""),
                  ("Device > " + token, "title")])
    return lines


def show(panel, rows, focus, hidden, token, notice):
    # Keep only the final snapshot. Reflow those exact observations once on exit.
    render = partial(frame, panel, rows, focus, hidden, token, notice)
    panel.paint(render(), transcript=partial(render, log=True))


def select(panel, items, inspect):
    token = notice = ""
    reveal = False
    focus = -1
    while True:
        rows = [r for r in items if reveal or not r.hidden]
        show(panel, rows, focus, len(items)-len(rows), token, notice)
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
            elif key == "down" and focus < 0 and rows:
                focus = next((i for i, row in enumerate(rows) if row.number), 0)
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
            show(panel, rows, focus, len(items)-len(rows), rows[focus].name, "")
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
