"""Drive-first native intake. No catalogue, scripted consent or device argument."""
import json
from pkgutil import get_data

from . import discovery, sas_order
from .evidence import segments_for
from .linux_station import LinuxLease, attachment
from .model import LayoutObservation, LayoutState, Order
from .picker import Picker
from .policy import _unique, plan

_TEMPLATE = get_data(__name__.rpartition(".")[0], "workshop.json")
_WORKLOADS = ("auto","write","read","verify")


def _rules(target):
    """Resolve units before the ordinary policy validator and approval digest."""
    rules = json.loads(_TEMPLATE,object_pairs_hook=_unique)
    for settings in rules["profiles"].values():
        if settings["principal_write_bytes"] == "one-pass":
            settings["principal_write_bytes"] = target.blocks*target.logical
        if settings["sample_bytes"] == "two-blocks":
            settings["sample_bytes"] = 2*target.logical
    return json.dumps(rules,sort_keys=True,separators=(",",":"))


def _station(row, profile, link):
    target = row.drive.target
    rules = _rules(target)
    checkpoint = sas_order.MAX_CHECKPOINT_BYTES
    # Size the largest offered order, with both samples, using the actual
    # procedure. The layout here is for sizing only. The owner reads the
    # endpoints and creates a fresh plan before any approval is possible.
    layout = LayoutObservation(target,LayoutState.BLANK)
    counts = []
    for mode in profile.workloads:
        proposed = plan(target,Order(None,target.brand,True,long_step=mode,tail_sample=True),
                        rules,layout=layout)
        if proposed.transfer:
            raise PermissionError(proposed.transfer)
        counts.append(proposed.procedure.evidence_records(
            target.blocks,proposed.surface,checkpoint//target.logical))
    return sas_order.Station(profile,rules,checkpoint,segments_for(max(counts)),LinuxLease(link))


class Workshop:
    """A refresh replaces all the old numbers, including on failure."""
    def __init__(self, records):
        self.picker = Picker()
        self.records = records
        self.routes = {}

    def refresh(self):
        self.routes.clear()
        root = sas_order.SYSFS
        revision = json.loads(_TEMPLATE, object_pairs_hook=_unique)["revision"]

        def profiles(node, number):
            profile = discovery.Profile.observed(root,node,policy=revision,io_pi=0,
                                                  workloads=_WORKLOADS)
            if profile.media != "hdd":
                raise PermissionError("no independent SAS SSD spare measurement")
            link = attachment(root,number)
            self.routes[number] = profile,link
            return (profile,)

        return discovery.scan(self.picker,self.records,profiles,proc=sas_order.PROC,sysfs=root)

    def select(self, snapshot, number):
        row = self.picker.select(snapshot,number)
        profile, link = self.routes[row.drive.device]
        if attachment(sas_order.SYSFS,row.drive.device) != link:
            raise PermissionError("connection changed after discovery")
        return row, _station(row,profile,link)
