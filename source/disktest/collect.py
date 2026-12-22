"""One ordinary user's local support copy. No journal replay or device access."""
from contextlib import ExitStack
from dataclasses import replace
import argparse
import fcntl
import os
from pathlib import Path
import re
import secrets
import shutil
import sys
from zipfile import ZipFile, BadZipFile, ZIP_STORED, ZIP_DEFLATED

from .archive import _same, _snapshot
from .evidence import _check_file, _open_directory
from .locations import account_home, open_output
from . import preferences


_INPUTS = ("debug", "log", "report")


def _sources(stack, defaults, session, required):
    trace = r"session-"+session+r"\.debug\.jsonl(?:\.zst|\.gz)?"
    stem = r"[A-Za-z0-9_-]+-"+session+r"(?:-[0-9]+)?"
    for role, pattern in (("debug",trace), ("log",stem+r"\.log\.txt"), ("report",stem+r"\.report\.txt")):
        folder = defaults.directory(role)
        try:
            parent = (_open_directory if role == "debug" else open_output)(folder)
        except FileNotFoundError:
            if role in required:
                raise
            continue
        stack.callback(os.close,parent)
        with os.scandir(parent) as files:
            names = [item.name for item in files if re.fullmatch(pattern,item.name)]
        if not names and role not in required:
            continue
        if len(names) != 1:
            raise ValueError("expected one matching %s file in %s" % (role,folder))
        name, = names
        initial = os.stat(name,dir_fd=parent,follow_symlinks=False)
        _check_file(initial)
        fd = os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
        source = stack.enter_context(os.fdopen(fd,"rb"))
        fcntl.flock(fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
        if not os.path.samestat(initial,os.fstat(fd)):
            raise ValueError("output changed during selection")
        yield role, (parent, name, initial, source)


def _copy(folder, session, sources):
    """Stage beside the final file. Never overwrite a prior export."""
    name = "DiskTest-"+session+".zip"
    temporary = ".collect-"+secrets.token_hex(16)
    raw = os.open(temporary,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=folder)
    original = os.fstat(raw)
    try:
        with os.fdopen(raw,"w+b") as stream:
            with ZipFile(stream,"w") as output:
                for _, member, _, source in sources:
                    output.compression = ZIP_STORED if member.endswith((".zst",".gz")) else ZIP_DEFLATED
                    with output.open(member,"w",force_zip64=True) as part:
                        shutil.copyfileobj(source,part,1<<20)
            stream.flush()
            os.fsync(raw)
            with ZipFile(stream) as saved:
                if saved.testzip() is not None:
                    raise ValueError("support copy failed verification")
                for parent, member, before, source in sources:
                    current = _same(parent,member,before)
                    if (_snapshot(before) != _snapshot(current)
                            or saved.getinfo(member).file_size != before.st_size):
                        raise ValueError("output changed during export")
            _same(folder,temporary,original)
            os.link(temporary,name,src_dir_fd=folder,dst_dir_fd=folder,follow_symlinks=False)
    finally:
        if os.path.samestat(os.stat(temporary,dir_fd=folder,follow_symlinks=False),original):
            os.unlink(temporary,dir_fd=folder)
    os.fsync(folder)
    return name


def command(args):
    parser = argparse.ArgumentParser(allow_abbrev=False,description=(
        "Copy one private debug trace and matching optional log and report into a new ZIP. "
        "May contain serial numbers, order details and raw command responses. Nothing is uploaded."))
    parser.add_argument("--collect",metavar="SESSION",required=True,help="32-character run ID")
    parser.add_argument("--destination",type=Path,help="existing private directory, default home")
    for role in _INPUTS:
        parser.add_argument("--"+role+"-directory", help="require the %s file in this original directory" % role)
    if args in (["--collect","--help"], ["--collect","-h"]):
        parser.print_help()
        return 0
    options = parser.parse_args(args)
    if not re.fullmatch("[0-9a-f]{32}",options.collect):
        parser.error("expected a complete session ID")
    try:
        if not os.geteuid() or os.geteuid()!=os.getuid():
            raise PermissionError("collect as the ordinary account that owns the run")
        with ExitStack() as stack:
            chosen = {k:v for k,v in vars(options).items() if k.endswith("_directory") and v is not None}
            base = preferences.Preferences() if len(chosen) == len(_INPUTS) else preferences.current()
            folders = replace(base, **chosen)
            needed = {"debug"} | {role for role in _INPUTS if role+"_directory" in chosen}
            sources = dict(_sources(stack,folders,options.collect,needed))
            destination = (options.destination or account_home()).absolute()
            folder = open_output(destination)
            stack.callback(os.close,folder)
            name = _copy(folder,options.collect,sources.values())
        print("Private support copy  %s  (%s)" % (destination/name,", ".join(sources)))
        for role in _INPUTS:
            if role not in sources:
                print("No matching %s in %s  Use --%s-directory for another location." %
                      (role,folders.directory(role),role))
        if len(sources) < len(_INPUTS):
            print("To collect again, use --destination with a different existing private directory.")
        return 0
    except (OSError, ValueError, BadZipFile) as exc:
        print("Collection failed  %s" % exc,file=sys.stderr)
        return 3
