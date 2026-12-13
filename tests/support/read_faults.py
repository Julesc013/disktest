"""Native-shaped responses for independent synthetic exact-range read tests."""
import json

from disktest import models, simulation


LOCATION = 1536 * 1024 * 1024


def read_span(argv):
    """Independent fixture decoder for supported synthetic data commands."""
    fields = dict(a.lstrip("-").split("=", 1) for a in argv[1:] if "=" in a)
    if argv[0] == "dd" and fields.get("of") == "/dev/null":
        return int(fields.get("skip", 0)), int(fields["count"])
    if argv[0] == "fio" and fields.get("rw") == "read" and fields.get("verify") == "0":
        return int(fields["offset"]), int(fields["size"])
    return None


class ReadFaultRunner(simulation.SimRunner):
    """Fail one requested read while independent health stays clean."""
    persistent = False
    mixed = False
    short = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.read_attempts = []
        self.failures = 0

    def fault_at_location(self):
        return not self.failures or self.persistent

    def _run(self, argv, **kwargs):
        span = read_span(argv)
        if span is not None:
            self.read_attempts.append(span)
            start, length = span
            hits = start <= LOCATION < start + length
            if hits and self.fault_at_location():
                self.failures += 1
                self.history.append(list(argv))
                provenance = self.command_started(argv)
                self.dispatch_entered(argv, provenance.command_id)
                if self.short:
                    error = ""
                else:
                    error = ("dd: error reading '%s': Input/output error\n" % next(x[3:] for x in argv if x.startswith("if=")) if argv[0] == "dd"
                             else "fio: io_u error on file %s: Input/output error: read offset=%d\n" %
                             (next(x.split("=", 1)[1] for x in argv if x.startswith("--filename=")), LOCATION))
                if self.mixed:
                    error += "transport error: connection reset\n"
                amount = LOCATION - start
                result = models.CommandResult(list(argv), 0 if self.short else 1, stderr=error)
                if argv[0] == "dd":
                    result.stderr += "%d bytes (synthetic) copied, 1 s\n" % amount
                else:
                    result.stdout = json.dumps({"jobs": [{"error": 0 if self.short else 5,
                        "read": {"io_bytes": amount}, "write": {"io_bytes": 0}}]})
                return self.command_finished(result, provenance)
        return super()._run(argv, **kwargs)


class PersistentRead(ReadFaultRunner):
    persistent = True


class MixedRead(ReadFaultRunner):
    mixed = True


class ShortRead(ReadFaultRunner):
    short = True
