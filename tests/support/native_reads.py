"""Shared native reads fixtures. Test cases own the expected outcomes."""
import os
from pathlib import Path
import re
import unittest
from support.fio import fio_tool


def required_engine(runner, name):
    fio = fio_tool()
    version = runner.run([fio, '--version'], display=False, announce=False)
    engines = runner.run([fio, '--enghelp'], display=False, announce=False)
    if version.returncode or engines.returncode or name not in engines.stdout.split():
        raise unittest.SkipTest('Native fio engine is unavailable: ' + name)
    return fio

def reads(pid):
    values = dict(line.split(':', 1) for line in Path('/proc/%s/io' % pid).read_text().splitlines())
    return int(values['syscr'])

def process_start(pid):
    value = Path('/proc/%s/stat' % pid).read_text()
    return int(value[value.rfind(')') + 2:].split()[19])

def direct_target_open(pid, identity):
    """Witness fio's actual O_DIRECT target open, beyond inherited pin/loader I/O."""
    for descriptor in Path('/proc/%s/fd' % pid).iterdir():
        try:
            observed = descriptor.stat()
            if (observed.st_dev, observed.st_ino) != identity:
                continue
            info = Path('/proc/%s/fdinfo/%s' % (pid, descriptor.name)).read_text()
            flags = re.search(r'(?m)^flags:\s*([0-7]+)$', info)
            if flags and int(flags.group(1), 8) & os.O_DIRECT:
                return True
        except (FileNotFoundError, ProcessLookupError):
            continue
    return False
