"""Drive-first native intake. An exact device name can nominate but never approve."""
import json
import os
from pathlib import Path
from time import monotonic_ns
from pkgutil import get_data

from . import discovery, linux_owner, sas_order, workflow
from .echo import field
from .evidence import _open_directory
from .preferences import private
from .terminal import say, ask, terminal_output
from .evidence import reservation_bytes
from .linux_station import Bench, LinuxLease, attachment
from .model import LayoutObservation, LayoutState, Order
from .geometry import MAX_OFFSET, MAX_REQUEST_BYTES
from .picker import Picker
from .policy import _unique, plan

_TEMPLATE = get_data(__name__.rpartition(".")[0], "workshop.json")
_WORKLOADS = ("auto","write","read","verify")


LEASES = Path("/run/disktest")
HOST_RECORDS = Path("/var/lib/disktest/jobs")


def _checkpoint(target, sizing):
    """Group durable receipts without resizing individual calls or retry allowances."""
    required = {"base_bytes","windows_per_pass"}
    if type(sizing) is not dict or set(sizing) not in (required,required|{"preferred"}):
        raise ValueError("invalid settlement definition")
    base, goal = sizing["base_bytes"], sizing["windows_per_pass"]
    if (type(base) is not int or not 0 < base <= MAX_REQUEST_BYTES or base % target.logical
            or type(goal) is not int or not 0 < goal <= MAX_OFFSET):
        raise ValueError("invalid settlement sizes")
    capacity = target.blocks * target.logical

    def interval(windows):
        return (1 + (capacity-1)//(base*windows))*base

    checkpoint = interval(goal)
    if "preferred" in sizing:
        preferred = sizing["preferred"]
        if type(preferred) is not dict or set(preferred) != {"windows_per_pass","max_bytes"}:
            raise ValueError("invalid settlement preference")
        windows, maximum = preferred["windows_per_pass"], preferred["max_bytes"]
        if (type(windows) is not int or not 0 < windows <= MAX_OFFSET
                or type(maximum) is not int or not 0 < maximum <= MAX_OFFSET or maximum % base):
            raise ValueError("invalid settlement preference sizes")
        checkpoint = max(checkpoint,min(maximum,interval(windows)))
    # Rounding a single interval to whole base units can cross off_t.
    return capacity if checkpoint > MAX_OFFSET else checkpoint


def _rules(target):
    """Resolve units before the ordinary policy validator and approval digest."""
    rules = json.loads(_TEMPLATE,object_pairs_hook=_unique)
    sizing = rules.pop("settlement")
    checkpoint = _checkpoint(target,sizing)
    base = sizing["base_bytes"]
    for settings in rules["profiles"].values():
        settings["checkpoint_bytes"] = checkpoint
        if settings.get("zero_request_bytes") == "base":
            settings["zero_request_bytes"] = base
        if settings["principal_write_bytes"] == "one-pass":
            settings["principal_write_bytes"] = target.blocks*target.logical
        if settings["sample_bytes"] == "two-blocks":
            settings["sample_bytes"] = 2*target.logical
    return json.dumps(rules,sort_keys=True,separators=(",",":")), checkpoint


def _station(row, profile, link, *, dedicated=False, bench=None):
    target = row.drive.target
    rules, checkpoint = _rules(target)
    # Acquire only the smallest offered journal, including both samples.
    # Intake reserves the chosen plan against the real layout before it
    # can publish any preview. Every edit and approval rechecks that promise.
    layout = LayoutObservation(target,LayoutState.BLANK)
    counts = []
    for mode in profile.workloads:
        proposed = plan(target,Order(None,target.brand,True,long_step=mode,tail_sample=True),
                        rules,layout=layout)
        # The provisional order has neither the operator's brand nor the
        # received layout. Price only. It can neither authorise a method
        # nor reject another mode that can satisfy the real order.
        counts.append(proposed.procedure.evidence_records(
            target.blocks,proposed.surface,checkpoint//target.logical))
    lease = LinuxLease(link, dedicated=dedicated, bench=bench)
    if dedicated and row.drive.transport=="SAS":
        def confirm_cable(expected,active):
            say("  "+row.drive.path+"  "+row.drive.model+"  "+row.drive.serial,
                "  Adapter "+expected[1]+"   Live port "+active[1],
                "  Continue only if this disk has one cable to this dedicated HBA",
                "  and no other host or writer. This does not start the test.",role="warning")
            return workflow.confirmation("Single connection",hint="Type YES to confirm | Enter cancels")=="yes"
        lease.confirm_cable = confirm_cable
    return sas_order.Station(profile,rules,checkpoint,reservation_bytes(min(counts)),lease)


class Workshop:
    """A refresh replaces all the old numbers, including on failure."""
    def __init__(self, records, *, dedicated=False):
        self.dedicated = dedicated
        self.picker = Picker()
        self.records = records
        self.names = {}
        self._reset()

    def _reset(self):
        self.picker.current = None
        self.routes = {}
        self.benches = {}
        self.adapters = {}

    def refresh(self):
        self._reset()
        from .inventory import drive_names
        root = sas_order.SYSFS
        # A failed metadata read must not carry the last list into a new scan.
        self.names = {}
        self.scan_stage = "inventory"
        self.names = drive_names(root)
        self.scan_stage = "admission"
        revision = json.loads(_TEMPLATE, object_pairs_hook=_unique)["revision"]

        def profiles(node, number):
            link = attachment(root,number)
            if self.dedicated:
                self.adapters[number] = (node.name, link)
                self.benches[number] = Bench.admit(LEASES,link)
            profile = discovery.Profile.observed(root,node,policy=revision,io_pi=link.io_pi,
                                                  workloads=_WORKLOADS,
                                                  transport=link.transport,peer=link.peer,
                                                  single_port=self.dedicated)
            if profile.media == "ssd":
                from dataclasses import replace
                from .sas_spare import supported
                if not self.dedicated or profile.transport != "SAS":
                    raise PermissionError("no independent SAS SSD spare measurement")
                # Passive indication only. Prove the page, independent counts
                # and live health on the held path before offering a plan.
                try:
                    with (node/"device"/"vpd_pg0").open("rb") as pages:
                        supported(pages.read(256))
                except (ValueError,OSError) as exc:
                    raise PermissionError("no supported SAS SSD spare telemetry") from exc
                profile = replace(profile,workloads=("auto","read"))
            self.routes[number] = profile,link
            return (profile,)

        try:
            return discovery.scan(self.picker, self.records, profiles, proc=sas_order.PROC,
                                  sysfs=root, reset=self._reset)
        finally:
            if self.picker.current is None:
                self._reset()

    def select(self, snapshot, number):
        row = self.picker.select(snapshot,number)
        profile, link = self.routes[row.drive.device]
        if attachment(sas_order.SYSFS,row.drive.device) != link:
            raise PermissionError("connection changed after discovery")
        bench = self.benches.get(row.drive.device)
        if self.dedicated:
            bench.check(link)
        return row, _station(row,profile,link,dedicated=self.dedicated,bench=bench)


def _require_host():
    linux_owner.require_host(sas_order.PROC)


def _setup(host, trace):
    """Designate only explicitly confirmed local ports for this boot. Never replace site policy."""
    import secrets
    if not host.dedicated or not host.adapters or os.path.lexists(LEASES/"initiators"):
        return
    choices = sorted({link.peer[1] for _,link in host.adapters.values()})
    say("", "  Station setup for this boot", role="heading")
    say("  Confirm only dedicated local adapters with no other initiator or outside writer.",
        "  This saves station settings only. No drive is selected or tested.", role="warning")
    for index, address in enumerate(choices,1):
        paths = sorted("/dev/"+name for name,link in host.adapters.values() if link.peer[1]==address)
        say(field("Adapter %d" % index, address+"   "+", ".join(paths), "value"))
    reply = workflow.confirmation("Confirm adapters", hint="numbers separated by spaces | Enter cancels")
    selected = reply.split()
    indexes = {str(i): address for i,address in enumerate(choices,1)}
    if not selected:
        return
    if len(selected)!=len(set(selected)) or any(key not in indexes for key in selected):
        say("  Invalid adapter selection. Nothing saved.", role="warning")
        return
    approved = {indexes[key] for key in selected}
    data = "".join(address+"\n" for address in sorted(approved)).encode("ascii")
    if len(data)>4096:
        raise ValueError("Too many adapters for one station")
    for number,(_,link) in host.adapters.items():
        if link.peer[1] in approved and attachment(sas_order.SYSFS, number)!=link:
            raise PermissionError("Adapter changed during setup. Refresh and check again.")
    folder = _open_directory(private(LEASES))
    temporary = ".station-"+secrets.token_hex(16)
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=folder)
        try:
            with os.fdopen(fd,"wb") as out:
                os.fchmod(out.fileno(),0o600)
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
            os.link(temporary, "initiators", src_dir_fd=folder, dst_dir_fd=folder, follow_symlinks=False)
        finally:
            os.unlink(temporary, dir_fd=folder)
    finally:
        os.close(folder)
    trace.event("station-setup", adapters=sorted(approved))
    say("  Station settings saved for this boot. Checking drives again.")


def _pick(host, trace, *, display="normal", message="", requested=None):
    """Display what Linux sees. Only a new, admitted snapshot can select."""
    from . import menu
    from .console import capable, safe_text, wrapped
    from .picker import Inventory, drive_choices
    from .progress import amount
    import sys

    previous, columns = [], None
    rich = capable(sys.stdout) and sys.stdin.isatty()

    def finish():
        nonlocal previous
        if previous:
            # The last panel may be the only printable operator record.
            print(flush=True)
            previous = []

    attempt = 0
    while True:
        attempt += 1
        started = monotonic_ns()
        failure = ""
        try:
            snapshot = host.refresh()
        except (OSError, ValueError) as exc:
            failure = str(exc) or "Station information unavailable"
            snapshot = Inventory((),())
        else:
            workflow.record_drives(snapshot, trace)
        names = host.names if isinstance(getattr(host,"names",None),dict) else {}
        if failure:
            trace.event("scan-failed", reason=failure, attempt=attempt,
                        stage=getattr(host, "scan_stage", "admission"),
                        scan_ms=(monotonic_ns() - started) // 1_000_000, names=sorted(names))
        available = {path for row in snapshot.rows for path in row.paths}
        unavailable = {path:("Scan incomplete" if failure else "No supported direct test path")
                       for path in names if path not in available}
        unavailable.update(snapshot.excluded)
        if not failure:
            trace.event("scan-complete", attempt=attempt, scan_ms=(monotonic_ns()-started)//1_000_000,
                        names=sorted(names), eligible=sorted(available), unavailable=sorted(unavailable))
        setup = (not failure and host.dedicated and bool(host.adapters)
                 and not os.path.lexists(LEASES/"initiators"))
        from .drive_list import build
        entries = build(host,snapshot,unavailable,sas_order.SYSFS,sas_order.PROC,bool(failure))
        detail = False
        normal = sum(not item.protected for item in entries)
        shortcuts = drive_choices(snapshot,unavailable)
        lookup = {item.path:i for i,item in enumerate(entries,1)}
        choices = {word:(lookup[snapshot.rows[target-1].drive.path] if type(target) is int
                         else lookup.get(target)) for word,target in shortcuts.items() if not word.isdecimal()}
        choices.update({k:k for k in ("exit","e","refresh","r","hidden","h")})
        if setup:
            choices["setup"] = "setup"

        def lines(focus,width,height):
            width = max(1,width)
            visible = entries[:count]
            header = ["  Drive selection" if snapshot.rows else "  No drives available for testing"]
            if visible and not snapshot.rows and not failure:
                header = ["  Drive selection   /   No drives available for testing yet"]
            if failure:
                header += list(wrapped("Station check incomplete. %d detected. Selection disabled."%len(names),width,False))
                header += list(wrapped(failure,width,False))
            elif setup:
                header += list(wrapped("Choose a Setup disk or type setup to confirm the dedicated initiators for this boot.",width,False))
            if detail:
                header.append("  Unavailable drives included. System disks are protected.")
                for reason in sorted({r.reason for r in entries if r.status=="Busy"})[:1]:
                    header.extend(wrapped(reason,width,False))
            if visible:
                header.append("")
                header.append("   #  Device        State     Link   Capacity / model / reason" if width>=55
                              else "   #  Device        State")
            footer = ["", "  %d ready   %d hidden   H %s   R refresh   Exit" %
                      (len(snapshot.rows),len(entries)-count,"hide" if detail else "show all")]
            if count:
                footer.append("  Number or name   Arrows + Enter")
            else:
                footer.append("  Enter to refresh | Exit")
            footer += list(wrapped(message,width,False)) or [""]
            space = max(1,height-len(header)-len(footer)-3)
            start = max(0,min(focus,len(visible)-space))
            if len(visible)>space:
                footer.insert(0,"  Rows %d-%d of %d"%(start+1,start+space,len(visible)))
            page = []
            def add(text,role=""):
                text = safe_text(text)[:width]
                if rich and role:
                    from .console import colour
                    text = colour(sys.stdout,role,text)
                page.append(text)
            for pos,line in enumerate(header):
                add(line,("warning" if failure else "heading") if not pos else "field")
            for i,item in enumerate(visible[start:start+space],start):
                description = item.description
                if item.mounts:
                    description = " ".join(item.mounts)+"  "+description
                elif item.reason and not description:
                    description = item.reason
                text = ("%s%2d  %-13s %-9s %-6s %s" %
                        ("> " if focus==i else "  ",i+1,item.path,item.status,item.bus,description))
                add(text,"choice" if focus==i else ("success" if item.index else "warning"))
            for line in footer:
                add(line,"field" if not message else "warning")
            return page

        while True:
            count = len(entries) if detail else normal
            active = dict(choices)
            active.update({str(i):i for i in range(1,count+1)})
            if requested:
                reply,requested = (requested if requested in names or requested in available else "invalid"),None
            elif rich:
                reply,previous,columns = menu.drive_panel(lines,active,count,previous=previous,columns=columns)
            else:
                say(*lines(0,4096,1<<20))
                reply = ask("Select drive",hint="Enter for "+("1" if count else "Refresh")).strip().lower()
                reply = reply or ("1" if count else "refresh")
            message = ""
            if reply in ("exit","e"):
                finish()
                return None
            if reply in ("refresh","r"):
                if display=="verbose":
                    finish()
                break
            if reply in ("hidden","h"):
                detail = not detail
                continue
            choice = active.get(reply)
            item = entries[choice-1] if type(choice) is int else None
            if setup and (reply=="setup" or (item and item.status=="Setup")):
                finish()
                try:
                    _setup(host, trace)
                    if item and os.path.lexists(LEASES/"initiators"):
                        requested = item.path
                except (OSError,ValueError) as exc:
                    message = "Setup failed. "+str(exc)
                break
            if failure:
                reason, message = "scan-incomplete", "Resolve the station check, then Refresh."
            elif reply not in active:
                reason, message = "not-listed", "Choose a listed name or number."
            elif choice is None:
                reason, message = "ambiguous", "Ambiguous name. Enter more of the device name."
            elif item and not item.index:
                reason = "excluded"
                detail = detail or item.protected
                message = "%s  %s  %s  %s"%(item.path,item.status," ".join(item.mounts),item.reason)
                if host.dedicated and item.device:
                    from .drive_list import inspect_disk
                    finish()
                    try:
                        inspect_disk(item,trace)
                    except (OSError,ValueError,KeyboardInterrupt) as exc:
                        message = "Diagnostic stopped. "+(str(exc) or "Cancelled")
                        trace.event("diagnostic-stopped",reason=message)
                    else:
                        message = ""
                    break
            else:
                try:
                    selected = host.select(snapshot,item.index)
                except (OSError,ValueError) as exc:
                    message = "Selection changed. "+str(exc)
                    trace.event("selection-refused",reason=str(exc))
                    break
                finish()
                return selected
            trace.event("picker-refused",attempt=attempt,reason=reason)


class _InspectionRefused(PermissionError):
    """Pre-approval refusal. Return only after the entire attempt closes."""


def supervised(*, dedicated=False, requested=None):
    """Separate the ordinary operator files from the system device owner. Open no devices before starting the file child."""
    from .operator_files import operator
    workflow.require_terminal()
    _require_host()
    message = ""
    while True:
        # The operator process, diagnostics, evidence and report share one
        # identity. A retry must reopen all four, never just the directory.
        with operator() as (defaults,trace,files), terminal_output():
            try:
                trace.code = foreground(defaults,trace,files=files,dedicated=dedicated,message=message,requested=requested)
                return trace.code
            except _InspectionRefused as exc:
                requested = None
                trace.code = 3
                message = str(exc)


def foreground(defaults, trace, *, files=None, dedicated=False, message="", requested=None):
    """Internal provider boundary. No scripted answers or caller-supplied device authority."""
    workflow.require_terminal()
    _require_host()
    if (dedicated or os.geteuid() == 0) and files is None:
        raise PermissionError("device owner requires the ordinary operator file process")
    directory = private(HOST_RECORDS if files else defaults.directory("state"))
    if dedicated:
        from .version import VERSION
        if not message:
            say("  DiskTest "+VERSION, "",role="heading")
        trace.event("station", scope="dedicated-direct")
    from contextlib import ExitStack
    from .disposable import BindingChanged
    host = Workshop(directory,dedicated=dedicated)
    try:
        selection = _pick(host, trace, display=defaults.display, message=message, requested=requested)
    except KeyboardInterrupt:
        trace.event("cancelled", stage="picker", cause="interrupt")
        return 130
    if selection is None:
        trace.event("cancelled",stage="picker")
        return 3 if message else 0
    row, station = selection

    mode = defaults.long_step
    if not (dedicated and row.drive.transport == "SAS" and mode == "smart"):
        mode = workflow.offered_workload(mode,station.profile.workloads,trace)
    if mode == "exit":
        return 0
    leases = private(LEASES)
    folder = _open_directory(directory)
    try:
        os.mkdir(trace.identity,0o700,dir_fd=folder)
        records = Path(directory)/trace.identity
        os.fsync(folder)
    finally:
        os.close(folder)
    trace.event("selected",drive=vars(row.drive.target),evidence=str(records))
    say(field("Selected",row.describe(),"strong"),field("Private evidence",records,"note"))
    if station.profile.io_pi:
        path_mode = station.exclusion.expected.protection_mode
        trace.event("host-protection", mode=path_mode, pi=station.profile.io_pi)
        say(field("Protection path", "Linux "+path_mode))
    say(field("Inspecting", "Checking ownership, firmware and layout before approval", "note"))
    started = monotonic_ns()
    with ExitStack() as held:
        try:
            provider = held.enter_context(sas_order.acquire_native(row,leases,records,station=station))
            trace.event("acquired", drive=row.drive.path, acquisition_ms=(monotonic_ns()-started)//1_000_000)
            if provider.layout.state is LayoutState.LABELLED:
                say(field("Existing layout", "%s   %d partition(s)   Full replacement required" %
                          (provider.layout.kind.upper(), len(provider.layout.partitions)), "warning"))
            mode = workflow.offered_workload(mode, provider.workloads, trace)
            if mode == "exit":
                return 0
            ui = provider.intake(long_step=mode)
        except (OSError, ValueError, BindingChanged) as exc:
            # No order or approval exists yet. Close all handles before
            # rediscovery. Never retry an effect or reuse partial evidence.
            message = "%s unavailable. %s" % (row.drive.path, exc)
            trace.event("inspection-refused", drive=row.drive.path, reason=str(exc),
                        inspection_ms=(monotonic_ns()-started)//1_000_000)
            raise _InspectionRefused(message) from exc
        return workflow.conduct(provider,ui,trace,defaults,files=files)
