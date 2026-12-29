"""Compare metadata, acquisition and output pinning on disposable station trees.

Run from the checkout being measured. Separate processes use independent mock
stations so their CPU and filesystem traffic compete without sharing a lease.
Each synthetic peer exposes the same set of regular files under its own fd path.
The per-thread scans still have to stat every entry. No raw devices are opened.
"""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import errno
import json
import resource
from time import monotonic
from unittest.mock import Mock, patch

from tests.engine.test_station_recovery import private_station, service, ROOT, workshop
from tests.engine.test_sas_link import HBA
from disktest import linux_owner, linux_station, sas_order, sas_wire
from disktest.simulation.host_fixture import task


def populate(root, tasks, descriptors):
    body = ROOT + "".join("%d 1 0:6 / /x%d rw - tmpfs tmpfs rw\n" % (i+101, i)
                          for i in range(188-len(ROOT.splitlines())))
    for index in range(tasks):
        peer = task(root/"proc", 1000+index, root/"ns")
        (peer/"mountinfo").write_text(body)
        if not index:
            shared = peer/"fd"
            for number in range(descriptors):
                (shared/str(number)).touch()
        else:
            (peer/"fd").rmdir()
            (peer/"fd").symlink_to(shared)


def measure(size):
    tasks, descriptors = size
    with private_station() as (_, root, image, opens), ExitStack() as patches:
        host = workshop.Workshop(root/"records", dedicated=True)
        settings = root/"leases/initiators"
        settings.write_text("naa."+HBA+"\n")
        settings.chmod(0o600)
        service(root)
        populate(root, tasks, descriptors)
        counts = Counter()
        read = sas_wire._observe

        def command(owner, name, *args, **kwargs):
            counts["queries"] += 1
            if name == "diagnostic-support":
                raise OSError(errno.EOPNOTSUPP, "optional")
            return read(owner, name, *args, **kwargs)

        def track(module, name):
            original = getattr(module, name)
            def observed(*args, **kwargs):
                counts[name] += 1
                return original(*args, **kwargs)
            patches.enter_context(patch.object(module, name, observed))

        patches.enter_context(patch.object(linux_station, "_protect_devices", return_value=Mock()))
        patches.enter_context(patch.object(sas_wire, "_observe", command))
        track(linux_owner._Custody, "_view")
        track(linux_owner, "_visible")
        # Discovery imports the function directly.
        track(workshop.discovery, "_visible")
        track(linux_owner.os, "scandir")
        start = monotonic()
        stage = "selection"
        result = dict(tasks=tasks, descriptors=descriptors, counts=counts)
        try:
            row, station = host.select(host.refresh(), 1)
            selected = monotonic()
            result.update(selection_s=round(selected-start, 4), selection_counts=dict(counts))
            stage = "acquisition"
            with sas_order.acquire_native(row, root/"leases", host.records, station=station) as order:
                if order.initial is None:
                    raise AssertionError("missing initial health")
                order.pin_outputs(())
                result.update(acquisition_s=round(monotonic()-selected, 4))
        except PermissionError as exc:
            if "consistent task observation" not in str(exc):
                raise
            result.update(expired=stage)
        result.update(seconds=round(monotonic()-start, 4),
                      peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        if any(image.read_bytes()):
            raise AssertionError("inspection changed the image")
        return result


def main():
    for clients in (1, 8):
        for size in ((0, 0), (512, 128), (1024, 256)):
            with ProcessPoolExecutor(max_workers=clients) as pool:
                results = list(pool.map(measure, [size]*clients))
            print(json.dumps(dict(clients=clients, trials=results)), flush=True)


if __name__ == "__main__":
    main()
