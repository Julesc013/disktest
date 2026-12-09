"""Protected invocation log setup and explicit recording changes."""
import os
import pwd
import re
import stat
from pathlib import Path

from . import journal as journal_store
from . import events as events_module
from . import disk_health
from . import log_backing
from . import process_supervision
from . import runtime_errors
from . import settings as settings_module
from . import terminal_ui


def enable_recording(config, device, ui, runner):
    """Change the single log choice only at a settled, reviewable boundary."""
    if runner is None:
        ui.text('Logging can be configured once a target context is available; no file was created.')
        return
    if (runner.active is not None or getattr(runner, 'blocked_reason', '') or ui.audit_failed or
            any(getattr(runner, name, None) is not None for name in ('internal_actor', 'advisory_actor', 'firmware_actor')) or
            getattr(ui.log, 'pending_io', None) is not None):
        raise runtime_errors.CheckError('Logging cannot change while activity or custody is unresolved')
    old_log = ui.log
    try:
        selected = ui.question('Log level', config.log_level, events_module.LOG_LEVELS,
            help_text='Concise/normal are summaries; verbose/debug cover complete application events. A new segment cannot reconstruct earlier omitted history.')
        if selected == config.log_level and ((old_log is not None and old_log.active) or selected == 'none'):
            config.log_origin, config.log_explicit = 'explicit settled-boundary choice', True
            settings_module.record_origin(config, 'log_level', 'editor')
            ui.event('settings.selection', {**settings_module.selection_metadata(config, 'log_level'),
                     'operation_authorization': False}, 'debug')
            ui.text('Log choice unchanged.', role='secondary')
            return
        destination = None
        if selected != 'none':
            identity = log_operator_identity()
            proposed = default_log_destination(selected, identity, ui.events.session_id + '-%06d' % ui.events.sequence)
            destination = ui.question('New log destination', proposed,
                hint='A new exact path is required. Back preserves the existing log and settings; earlier files remain retained.')
    except runtime_errors.Back:
        ui.text('Log choice unchanged.', role='secondary')
        return
    if old_log is not None and old_log.active:
        ui.event('journal.segment_change', {'old_path': old_log.path, 'old_level': old_log.level,
                 'new_level': selected, 'reason': 'explicit operator choice at settled boundary'})
        try:
            old_log.close()
        except BaseException:
            runner.blocked_reason = 'Previous journal could not be finalized; no later work or segment is permitted'
            raise
        if not old_log.closed_cleanly:
            runner.blocked_reason = 'Previous journal did not finalize; no new segment or work is permitted'
            raise runtime_errors.CheckError(runner.blocked_reason)
    ui.log = None
    if old_log is not None and old_log.path:
        ui.text('Previous segment saved and synchronized: ' + old_log.path
                + '. Final synchronized sequence: ' + str(old_log.last_synchronized_sequence)
                + '. This receipt is outside that closed file; earlier writes and coverage remain unchanged.')
    config.log_level, config.log_origin, config.log_explicit = selected, 'explicit settled-boundary choice', True
    settings_module.record_origin(config, 'log_level', 'editor')
    config.log_path, config.log_setup_done = destination, False
    ui.log = journal_store.EvidenceLog(level=selected)
    ui.event('journal.capture_boundary', {'meaning': ('Recording stops here; later activity is screen-only' if selected == 'none' else
        'Recording begins here; earlier discarded or filtered output is unavailable'),
        'previous_path': old_log.path if old_log is not None else None,
        'previous_level': old_log.level if old_log is not None else 'none',
        'previous_last_synchronized_sequence': old_log.last_synchronized_sequence if old_log is not None else None,
        'new_level': selected, 'new_path': destination})
    ui.event('settings.selection', {**settings_module.selection_metadata(config, 'log_level'),
             'operation_authorization': False}, 'debug')
    ui.field('Recording boundary', 'Stops here; later activity is screen-only' if selected == 'none' else
             'Begins here; earlier discarded or filtered output is unavailable')
    interactive = config.interactive
    config.interactive = False  # The exact level/path were just reviewed once.
    try:
        configure_logging(config, device, ui, runner)
    except BaseException:
        runner.blocked_reason = 'New requested recording segment could not be established; no later work is permitted'
        raise
    finally:
        config.interactive = interactive


def unused_log_name(path):
    """Suggest a name; O_EXCL at open remains the actual collision guard."""
    path = os.path.abspath(os.path.expanduser(str(path)))
    if not os.path.lexists(path):
        return path
    suffix = '.log.txt' if path.endswith('.log.txt') else Path(path).suffix
    base = path[:-len(suffix)] if suffix else path
    for number in range(2, 10002):
        candidate = base + "_" + str(number) + suffix
        if not os.path.lexists(candidate):
            return candidate
    raise runtime_errors.CheckError("Too many existing log names; choose an explicit new destination")


def log_operator_identity(environ=None, euid=None, pwd_lookup=None):
    """Resolve a caller from account data; malformed claimed sudo identity fails."""
    environ = os.environ if environ is None else environ
    euid = os.geteuid() if euid is None else euid
    lookup = pwd.getpwuid if pwd_lookup is None else pwd_lookup
    claims = [environ.get(name, '') for name in ('SUDO_UID', 'SUDO_GID', 'SUDO_USER')]
    if euid == 0 and any(claims):
        uid_text, gid_text, name = claims
        if (not isinstance(uid_text, str) or not isinstance(gid_text, str) or
                not re.fullmatch(r'[0-9]{1,10}', uid_text) or
                not re.fullmatch(r'[0-9]{1,10}', gid_text) or not isinstance(name, str) or not name):
            raise runtime_errors.CheckError('Claimed sudo operator identity is malformed; correct SUDO_UID/GID/USER or use an explicit verified invocation')
        uid, gid = int(uid_text), int(gid_text)
        if not 0 < uid < 2 ** 32 - 1 or not 0 < gid < 2 ** 32 - 1:
            raise runtime_errors.CheckError('Claimed sudo operator identity is outside the supported account range')
        try:
            account = lookup(uid)
        except (KeyError, OSError, ValueError, OverflowError) as exc:
            raise runtime_errors.CheckError('Claimed sudo operator has no verified account') from exc
        if (account.pw_uid, account.pw_gid, account.pw_name) != (uid, gid, name):
            raise runtime_errors.CheckError('Claimed sudo operator does not match the account database')
        route = 'verified-sudo-operator'
    else:
        try:
            account = lookup(euid)
        except (KeyError, OSError, ValueError, OverflowError) as exc:
            raise runtime_errors.CheckError('Current account has no verified state-storage identity') from exc
        uid, gid = account.pw_uid, account.pw_gid
        route = 'direct-root' if euid == 0 else 'ordinary-user'
    home = account.pw_dir
    if not isinstance(home, str) or not os.path.isabs(home) or any(not char.isprintable() for char in home):
        raise runtime_errors.CheckError('Verified account home is not a valid absolute path')
    return {'uid': uid, 'gid': gid, 'home': home, 'route': route}


def default_log_destination(level, identity, session_id, environ=None):
    environ = os.environ if environ is None else environ
    if identity['route'] == 'direct-root':
        directory = Path('/var/log/disktest')
    else:
        state = environ.get('XDG_STATE_HOME', '') if identity['route'] == 'ordinary-user' else ''
        if state and (not os.path.isabs(state) or any(not c.isprintable() for c in state)):
            raise runtime_errors.CheckError('XDG_STATE_HOME must be an absolute path without control characters')
        directory = (Path(state) if state else Path(identity['home']) / '.local' / 'state') / 'disktest' / 'logs'
    extension = '.jsonl' if level == 'debug' else '.log.txt'
    return str(directory / ('session-' + str(session_id) + extension))


def target_log_destination(level, identity, session_id, config, device, simulated=False):
    brand = config.brand or disk_health.suggested_brand(device)
    if brand.lower() == 'unknown' and device.vendor:
        brand = device.vendor
    name = journal_store.suggested_log_name(brand.upper(), device.model, device.serial or device.wwn, level)
    # Synthetic fixtures retain the test/state-directory isolation; physical
    # target records use the verified invoking account's home.
    parent = Path(default_log_destination(level, identity, session_id)).parent if simulated else Path(identity['home'])
    return unused_log_name(parent / name)


def prepare_default_log_directory(destination, identity, runner, target_free=False):
    """Create only private missing parents, under the verified intended owner.

    Each creation follows a positive backing proof on its held parent. Existing
    directories are never chowned or chmodded. A supervised child drops authority
    before creating an operator's directories; root-owned fallbacks are forbidden.
    """
    directory = str(Path(destination).parent)
    def guard(fd, status):
        if target_free:
            return log_backing.target_free_log_directory_guard(fd, status)
        return log_backing.log_directory_guard(fd, status, None, simulated=runner.simulated)
    def prepare():
        if os.geteuid() == 0 and identity['uid'] != 0:
            os.setgroups([])
            os.setgid(identity['gid'])
            os.setuid(identity['uid'])
        fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            for component in Path(directory).parts[1:]:
                try:
                    child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                except FileNotFoundError:
                    parent = os.fstat(fd)
                    if parent.st_uid != identity['uid']:
                        raise runtime_errors.CheckError('Missing log directory has no parent owned by the verified account')
                    guard(fd, parent)
                    os.mkdir(component, 0o700, dir_fd=fd)
                    child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                os.close(fd)
                fd = child
            status = os.fstat(fd)
            forbidden = 0o022 if Path(directory) == Path(identity['home']) else 0o077
            if status.st_uid != identity['uid'] or stat.S_IMODE(status.st_mode) & forbidden:
                raise runtime_errors.CheckError('Default log directory must be owned by the verified account and not writable by other users; existing permissions are unchanged')
            return guard(fd, status)
        finally:
            os.close(fd)
    return runner.local_io('Prepare private log state directory', prepare)


def verify_log_operator_access(log, identity, runner):
    """Verify actual account traversal/read access rather than just file UID."""
    expected = log._file_identity
    def verify():
        if os.geteuid() == 0 and identity['uid'] != 0:
            os.setgroups([])
            os.setgid(identity['gid'])
            os.setuid(identity['uid'])
        fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            for component in Path(log.path).parts[1:-1]:
                child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                os.close(fd)
                fd = child
            file_fd = os.open(Path(log.path).name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
            try:
                value = os.fstat(file_fd)
                if (value.st_dev, value.st_ino) != expected or value.st_uid != identity['uid']:
                    raise runtime_errors.CheckError('Operator read check did not reach the created private log')
            finally:
                os.close(file_fd)
        finally:
            os.close(fd)
        return True
    return runner.local_io('Verify log access for its intended account', verify)



def normalize_log_destination(path, identity):
    """Validate the proposed filename before normalization can remove a separator."""
    if (not isinstance(path, str) or not path.strip() or len(path) > 8192
            or any(not char.isprintable() for char in path)):
        raise runtime_errors.CheckError("Log destination must be a bounded nonempty filename without control characters")
    if path.endswith(os.sep):
        raise runtime_errors.CheckError("Log destination needs a filename; a trailing separator names a directory")
    if path.startswith("~/"):
        path = str(Path(identity['home']) / path[2:])
    return os.path.abspath(path)

def configure_logging(config, device, ui, runner, diagnostic=False, *, target_free=False, force_open=False):
    """Retain a bounded prelude, then establish the protected named journal."""
    if target_free and device is not None:
        raise runtime_errors.CheckError("A target-free journal cannot be attached to a selected device")
    log = ui.log
    if log is None:
        raise runtime_errors.CheckError('Evidence logger was not initialized')
    if runner is not None:
        runner.bind_recording_status()
    if config.log_setup_done:
        if device is not None:
            log_backing.checkpoint_log(ui, device, runner)
        return
    if config.interactive and not config.log_explicit:
        ui.text('Activity files can include device serials and local paths. Concise/normal retain summaries; verbose/debug retain complete application events. Nothing is uploaded.')
        config.log_level = ui.question('Log level', config.log_level, events_module.LOG_LEVELS,
            help_text='none creates no activity file or automatic recovery companion. Early events are retained; the default file is named after target identity is confirmed. Display level remains independent.')
        config.log_origin = 'interactive choice'
        config.log_explicit = True
        settings_module.record_origin(config, 'log_level', 'editor')
        ui.event('settings.selection', {**settings_module.selection_metadata(config, 'log_level'),
                 'operation_authorization': False}, 'debug')
    log.level = config.log_level
    if config.log_level == 'none':
        log.discard()
        config.log_setup_done = True
        ui.text('Activity logging: none; no automatic recovery companion. Save the terminal buffer if needed.', role='secondary')
        return
    if device is None and not config.log_path and not target_free and not force_open:
        ui.text('Log: preparing a private activity file after target identity is checked.', role='secondary')
        return
    identity = log_operator_identity()
    explicit_path = bool(config.log_path)
    session_id = ui.events.session_id + '-%06d' % ui.events.sequence
    suggested = config.log_path or (target_log_destination(config.log_level, identity, session_id, config, device, runner.simulated)
                    if device is not None else default_log_destination(config.log_level, identity, session_id))
    # Keep the raw proposal until validation so an invalid directory-only name
    # cannot silently become a file name after abspath().
    ui.field('Log owner', '%s (UID %d, GID %d)' % (identity['route'], identity['uid'], identity['gid']), minimum='verbose')
    while True:
        proposed = ui.question('Log destination', suggested,
            hint='A new private regular file (0600) is required on proven storage. Existing files are never overwritten or appended.') if config.interactive else suggested
        destination = None
        try:
            destination = normalize_log_destination(proposed, identity)
            if not explicit_path and proposed == suggested:
                prepare_default_log_directory(destination, identity, runner, target_free=target_free)
            def inspect_parent():
                parent = os.stat(str(Path(destination).parent), follow_symlinks=False)
                if parent.st_uid != identity['uid']:
                    raise runtime_errors.CheckError('Log parent is not owned by the verified intended account; choose an account-owned private destination')
                return {'device': parent.st_dev, 'inode': parent.st_ino}
            parent = runner.local_io('Checking the selected log directory', inspect_parent)
            def guard(fd, opened_parent):
                if (opened_parent.st_dev, opened_parent.st_ino) != (parent['device'], parent['inode']):
                    raise runtime_errors.CheckError('Log parent directory changed during selection')
                if target_free:
                    return log_backing.target_free_log_directory_guard(fd, opened_parent)
                return log_backing.log_directory_guard(fd, opened_parent, device, simulated=runner.simulated)
            log.open(destination, directory_guard=guard, owner=(identity['uid'], identity['gid']))
            verify_log_operator_access(log, identity, runner)
            config.log_path, config.log_setup_done = log.path, True
            ui.event('logging.selection', {'path': log.path, 'level': log.level, 'origin': config.log_origin,
                     'owner_uid': identity['uid'], 'owner_gid': identity['gid'], 'owner_route': identity['route'],
                     'operator_access_verified': True, 'backing': log.directory_observation})
            if device is not None:
                ui.event('target.identity', {'path': device.path, 'serial': device.serial, 'model': device.model,
                         'wwn': device.wwn, 'size': device.size})
            ui.field('Log', log.path)
            ui.field('Log level', log.level)
            ui.field('Log protection', 'Private file (0600); intended-account read access verified', minimum='verbose')
            ui.field('Log backing', log_backing.describe_checked_backing(log.directory_observation), minimum='verbose')
            if identity['route'] == 'direct-root':
                ui.text('This is a root-only private log. Use a deliberate privileged copy when sharing it.', role='secondary')
            if log.directory_observation.get('volatile'):
                ui.say('This journal is on volatile memory storage. Copy it to persistent storage before shutdown; synchronization does not provide reboot persistence.', 'WARN')
            return
        except (runtime_errors.Cancelled, KeyboardInterrupt):
            raise
        except (runtime_errors.CheckError, OSError, ValueError) as exc:
            if log.failed or log.active or log.prelude_truncated:
                ui.log_failed = ui.output_failed = True
                raise runtime_errors.CheckError('Requested evidence log could not be established: ' + str(exc)) from exc
            if not explicit_path and proposed == suggested and destination is not None and os.path.lexists(destination):
                suggested = unused_log_name(suggested)
                continue  # O_EXCL remains the actual reservation; retry only a collision.
            if not config.interactive:
                raise runtime_errors.CheckError(str(exc) + '; choose a proven --log PATH or correct the destination') from exc
            ui.say(str(exc), 'WARN')
            action = ui.question('Logging setup', 'change', ('change', 'none', 'cancel'),
                                 actions=(terminal_ui.UIAction('change', 'Change destination', 'c'),
                                          terminal_ui.UIAction('none', 'No activity file', 'n'),
                                          terminal_ui.UIAction('cancel', 'Cancel setup', 'q')),
                                 hint='Change chooses another exact path. None is an explicit opt-out. Cancel closes setup.')
            if action == 'none':
                config.log_level, config.log_origin = 'none', 'explicit setup opt-out'
                settings_module.record_origin(config, 'log_level', 'editor')
                ui.event('settings.selection', {**settings_module.selection_metadata(config, 'log_level'),
                         'operation_authorization': False}, 'debug')
                log.level = 'none'
                log.discard()
                config.log_path, config.log_setup_done = None, True
                ui.text('Activity logging: none; no automatic recovery companion. Save the terminal buffer if needed.', role='secondary')
                return
            if action == 'cancel':
                raise runtime_errors.OperatorQuit('Operator cancelled protected journal setup')
            suggested, explicit_path = proposed, True
