"""Shared stage faults fixtures. Test cases own the expected outcomes."""
import json
from disktest import models, simulation, surface_recovery


class StageFaultRunner(simulation.SimRunner):
    """One explicit settled native result, not a mocked recovery success."""
    mode = "compare"
    fault = "io"
    failed = False

    def _run(self, argv, **kwargs):
        scope = surface_recovery.checked_extent(argv, self.device.logical)
        if scope is not None and scope.mode == self.mode and not self.failed:
            self.failed = True
            self.history.append(list(argv))
            provenance = self.command_started(argv)
            self.dispatch_entered(argv, provenance.command_id)
            short = self.fault == "short"
            status = 0 if short else 1
            if argv[0] == "fio":
                offset = scope.offset
                error = 0 if short else 84 if self.fault == "pattern" else 5
                msg = ("" if short else "fio: verify failed: unexpected pattern at offset %d\n" % offset
                       if self.fault == "pattern" else
                       "fio: io_u error on file %s: Input/output error: %s offset=%s\n" %
                       (scope.endpoint, "write" if scope.mode == "sample" else "read", offset))
                out = json.dumps({"jobs": [{"error": error,
                    "read": {"io_bytes": 0}, "write": {"io_bytes": 512 if scope.mode == "sample" else 0}}]})
                result = models.CommandResult(argv, status, stdout=out, stderr=msg, actor_state="terminated")
            else:
                diagnostic = "" if short else "dd: error writing '%s': Input/output error\n" % scope.endpoint
                result = models.CommandResult(argv, status, stderr=diagnostic+"512 bytes copied, 1 s\n", actor_state="terminated")
            return self.command_finished(result, provenance)
        return super()._run(argv, **kwargs)
