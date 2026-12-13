"""Shared fio fixtures. Test cases own the expected outcomes."""
import os
from pathlib import Path
import shutil
import subprocess
import unittest
from disktest import constants


def fio_tool():
    root = os.environ.get('DISKTEST_NATIVE_TOOL_ROOT', '')
    private = Path(root) / 'usr/bin/fio' if root else None
    value = str(private) if private and private.exists() else shutil.which('fio', path=constants.SAFE_PATH)
    if not value:
        raise unittest.SkipTest('Native Flexible I/O Tester is unavailable')
    version = subprocess.run([value, '--version'], capture_output=True, text=True, timeout=5)
    if version.returncode or not version.stdout.startswith('fio-'):
        raise unittest.SkipTest('The executable named fio is not Flexible I/O Tester')
    return value
