"""Protected invocation log setup and explicit recording changes."""
import os
import pwd
import re
import stat
from pathlib import Path

from . import journal as journal_store
from . import events as events_module
from . import disk_health
from . import destinations
from . import log_backing
from . import process_supervision
from . import recording
from . import runtime_errors
from . import settings as settings_module
from . import terminal_ui


def enable_recording(config, device, ui, runner, *, select_history=False):
    """Change the operator projection only at a settled boundary."""
    if runner is None:
        ui.text('Logging can be configured once a target context is available; no file was created.')
        return
    if (runner.active is not None or getattr(runner, 'blocked_reason', '') or ui.audit_failed or
            any(getattr(runner, name, None) is not None for name in ('internal_actor', 'advisory_actor', 'firmware_actor')) or
            recording.pending(ui)):
        raise runtime_errors.CheckError('Logging cannot change while activity or custody is unresolved')
    old_log = ui.log
    try:
        history = config.log_history
        selected = config.log_level
        if select_history:
            history = ui.question('Activity-file history', history, events_module.LOG_HISTORY_MODES,
                help_text='Append retains every sampled state. Display retains the logical terminal buffer. Both append without rewriting; internal Debug is unchanged.')
        else:
            selected = ui.question('Log level', selected, events_module.LOG_LEVELS,
                help_text='Concise records the procedure; Normal adds key commands; Verbose is the human trace; Debug is an optional extra machine copy. The internal Debug journal is always on.')
        if selected == config.log_level and (history == config.log_history or selected == 'none') and ((old_log is not None and old_log.active) or selected == 'none'):
            config.log_history = history
            if select_history:
                settings_module.record_origin(config, 'log_history', 'editor')
            config.log_origin, config.log_explicit = 'explicit settled-boundary choice', True
            settings_module.record_origin(config, 'log_level', 'editor')
            ui.event('settings.selection', {**settings_module.selection_metadata(config, 'log_level'),
                     'operation_authorization': False}, 'debug')
            if select_history:
                ui.event('settings.selection', {**settings_module.selection_metadata(config, 'log_history'),
                         'operation_authorization': False}, 'debug')
                ui.text('Activity-file history preference: ' + history + '.', role='secondary')
            else:
                ui.text('Log choice unchanged.', role='secondary')
            return
        destination = None
        if selected != 'none':
            identity = log_operator_identity()
            proposed = (target_log_destination(selected, identity, ui.events.session_id, config, device, runner.simulated)
                        if device is not None else helper_log_destination(selected, identity, config))
            destination = ui.question('New log destination', proposed,
                hint='A new exact path is required. Back preserves the existing log and settings; earlier files remain retained.')
            if destination == proposed:
                destination = None  # Use the code-owned default preparation/collision path.
    except runtime_errors.Back:
        ui.text('Log choice unchanged.', role='secondary')
        return
    if getattr(config, "_defer_recording", False) and (old_log is None or not old_log.active):
        config.log_level, config.log_history = selected, history
        config.log_path, config.log_setup_done = destination, False
        config.log_origin, config.log_explicit = "reviewed draft choice", True
        config._default_log_deferred = True
        config._draft_recording = True
        settings_module.record_origin(config, "log_level", "editor")
        if select_history:
            settings_module.record_origin(config, "log_history", "editor")
        if old_log is None or old_log.discarded or old_log.closed:
            ui.log = journal_store.EvidenceLog(level=selected, history=history)
        else:
            old_log.level, old_log.history = selected, history
        ui.event("settings.selection", {**settings_module.selection_metadata(config, "log_level"),
                 "operation_authorization": False}, "debug")
        ui.text("Recording choice saved for this job; file opens at Start.", role="secondary")
        return
    if old_log is not None and old_log.active:
        ui.finish_progress()
        ui.event('journal.segment_change', {'old_path': old_log.path, 'old_level': old_log.level,
                 'new_level': selected, 'old_history': old_log.history, 'new_history': history,
                 'reason': 'explicit operator choice at settled boundary'})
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
    config.log_history = history
    settings_module.record_origin(config, 'log_level', 'editor')
    if select_history:
        settings_module.record_origin(config, 'log_history', 'editor')
        ui.event('settings.selection', {**settings_module.selection_metadata(config, 'log_history'),
                 'operation_authorization': False}, 'debug')
    config.log_path, config.log_setup_done = destination, False
    ui.log = journal_store.EvidenceLog(level=selected, history=history)
    ui.event('journal.capture_boundary', {'meaning': ('Operator recording stops here; internal Debug continues' if selected == 'none' else
        'New operator segment begins here; earlier content remains in internal Debug'),
        'previous_path': old_log.path if old_log is not None else None,
        'previous_level': old_log.level if old_log is not None else 'none',
        'previous_last_synchronized_sequence': old_log.last_synchronized_sequence if old_log is not None else None,
        'new_level': selected, 'new_path': destination, 'new_history': history})
    ui.event('settings.selection', {**settings_module.selection_metadata(config, 'log_level'),
             'operation_authorization': False}, 'debug')
    ui.field('Recording boundary', 'Operator file stops here; internal Debug continues' if selected == 'none' else
             'New operator segment begins here; earlier content remains in internal Debug' +
             (' | SIMULATION — no real device access' if runner.simulated else ''))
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
    suffix = next((ending for ending in ('.log.txt', '.recovery.json', '.qualification.json') if path.endswith(ending)), Path(path).suffix)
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
    name = journal_store.suggested_log_name(brand.upper(), device.model, device.serial or device.wwn, level,
                                           order_ref=config.order_ref)
    # Synthetic fixtures retain the test/state-directory isolation; physical
    # target records use the verified invoking account's home.
    parent = (destinations.resolve_directory('operator_log_dir', config, identity, simulated=simulated)
              if config.operator_log_dir else operator_state_directory(identity) if simulated else Path(identity['home']))
    return unused_log_name(parent / name)


def operator_state_directory(identity):
    private = Path(default_log_destination('debug', identity, '')).parent
    return (private.parent if private.name == 'logs' else private) / 'operator-logs'


def helper_log_destination(level, identity, config):
    """An explicitly requested device-free file has no disk identity."""
    parent = destinations.resolve_directory("operator_log_dir", config, identity)
    name = journal_store.suggested_log_name('DiskTest', config.command.upper(), 'NO-TARGET', level,
                                           order_ref=config.order_ref)
    return unused_log_name(parent / name)


def prepare_default_log_directory(destination, identity, runner, target_free=False, *, device=None, persistent=False):
    """Create only private missing parents, under the verified intended owner.

    Each creation follows a positive backing proof on its held parent. Existing
    directories are never chowned or chmodded. A supervised child drops authority
    before creating an operator's directories; root-owned fallbacks are forbidden.
    """
    directory = str(Path(destination).parent)
    def guard(fd, status):
        if target_free:
            return log_backing.target_free_log_directory_guard(fd, status)
        observation = log_backing.log_directory_guard(fd, status, device, simulated=runner.simulated)
        if persistent and (not isinstance(observation, dict) or observation.get("volatile")):
            raise runtime_errors.CheckError("Job state requires proven persistent local backing")
        return observation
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
                    try:
                        os.mkdir(component, 0o700, dir_fd=fd)
                    except FileExistsError:
                        # Another invocation may create the same private
                        # parent after our lookup. Reopen by held parent fd;
                        # do not follow symlinks or accept a foreign/public
                        # replacement merely because mkdir raced.
                        pass
                    child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                    created = os.fstat(child)
                    if created.st_uid != identity['uid'] or stat.S_IMODE(created.st_mode) & 0o077:
                        os.close(child)
                        raise runtime_errors.CheckError('New default log directory is not private and owned by the verified account')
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


def operator_export_path(path, identity=None):
    """Interactive names and tilde use the verified operator's home."""
    identity = identity or log_operator_identity()
    if isinstance(path, str) and path and os.path.basename(path) == path:
        path = str(Path(identity["home"]) / path)
    return normalize_log_destination(path, identity)


def artifact_name(config, device, suffix, log=None):
    if log is not None and getattr(log, "active", False):
        name = Path(log.path).name
        for ending in (".log.txt", ".jsonl"):
            if name.endswith(ending):
                return name[:-len(ending)] + suffix
    name = journal_store.suggested_log_name(config.brand or disk_health.suggested_brand(device),
        device.model, device.serial or device.wwn, order_ref=config.order_ref)
    return name[:-len(".log.txt")] + suffix


def open_protected_log(log, destination, identity, runner, device=None, *, target_free=False, prepare=False, persistent=False):
    """The same owner, no-follow, backing, and read-access contract for both roles."""
    if prepare:
        prepare_default_log_directory(destination, identity, runner, target_free=target_free, device=device, persistent=persistent)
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
        observation = log_backing.log_directory_guard(fd, opened_parent, device, simulated=runner.simulated)
        if persistent and (not isinstance(observation, dict) or observation.get("volatile")):
            raise runtime_errors.CheckError("Job state requires proven persistent local backing")
        return observation
    log.open(destination, directory_guard=guard, owner=(identity['uid'], identity['gid']))
    verify_log_operator_access(log, identity, runner)


def configure_internal_logging(ui, runner, device=None, *, target_free=False):
    """Establish mandatory private Debug before any target-capable work."""
    log = getattr(ui, 'internal_log', None)
    if log is None:
        return
    if log.failed or log.closed:
        raise runtime_errors.CheckError('Required internal Debug journal is unavailable')
    if log.active:
        return
    try:
        identity = log_operator_identity()
        config = getattr(ui, "_destination_config", None)
        if config is not None and config.internal_debug_dir:
            destination = unused_log_name(destinations.resolve_directory(
                "internal_debug_dir", config, identity) / ("session-" + ui.events.session_id + ".jsonl"))
        else:
            destination = unused_log_name(default_log_destination('debug', identity, ui.events.session_id))
        open_protected_log(log, destination, identity, runner, device, target_free=target_free, prepare=True)
        ui.event('logging.selection', {'role': 'internal-debug', 'path': log.path, 'level': 'debug', 'history': 'append',
                 'owner_uid': identity['uid'], 'owner_gid': identity['gid'], 'owner_route': identity['route'],
                 'operator_access_verified': True, 'backing': log.directory_observation})
        if log.directory_observation.get('volatile'):
            ui.say('Internal Debug is on volatile storage; copy evidence before shutdown.', 'WARN')
    except BaseException as exc:
        log.failed = True
        log.failure_reason = 'Required internal Debug journal could not be established: ' + str(exc)
        ui.log_failed = True
        runner.blocked_reason = log.failure_reason
        raise


def collect_order_reference(config, device, ui, *, ask=False, revisit=False):
    """Collect an identifier for the file and evidence, never attest the order."""
    if device is None or getattr(config, '_order_ref_prompted', False) and not revisit:
        return
    if ask and (not config.order_ref or revisit):
        while True:
            value = ui.question('Work order reference', config.order_ref,
                hint='Usually QO followed by six digits (e.g. QO123456). Enter a reference, or leave blank if unavailable. This does not confirm the order.')
            if isinstance(value, str) and len(value) <= 2000 and all(c.isprintable() for c in value):
                value = value.strip()
                config.order_ref = value.upper() if re.fullmatch(r'qo[0-9]{6}', value, re.I) else value
                break
            ui.text('Enter a bounded order reference without control characters, or leave blank.', role='warning')
    config._order_ref_prompted = True
    if config.order_ref:
        ui.field('Work order reference', config.order_ref)
    ui.event('target.identity', {'path': device.path, 'serial': device.serial, 'model': device.model,
             'wwn': device.wwn, 'size': device.size, 'work_order_reference': config.order_ref})

def configure_logging(config, device, ui, runner, diagnostic=False, *, target_free=False, force_open=False, defer_open=False):
    """Retain a bounded prelude, then establish the protected named journal."""
    if target_free and device is not None:
        raise runtime_errors.CheckError("A target-free journal cannot be attached to a selected device")
    log = ui.log
    if log is None:
        raise runtime_errors.CheckError('Evidence logger was not initialized')
    if runner is not None:
        runner.bind_recording_status()
    ui._destination_config = config
    configure_internal_logging(ui, runner, device, target_free=target_free)
    if config.log_setup_done:
        collect_order_reference(config, device, ui)
        if device is not None:
            log_backing.checkpoint_log(ui, device, runner)
        return
    if config.interactive and not config.log_explicit:
        ui.text('Activity files can include device serials and local paths. Operator recording defaults to None; choose a level to enable it. The separate private Debug journal is always retained; nothing is uploaded.')
        config.log_level = ui.question('Log level', config.log_level, events_module.LOG_LEVELS,
            help_text='None disables the optional operator file and its legacy settings companion only. Qualifying jobs keep independent state. The default operator filename includes the order and disk identity; internal Debug remains on.')
        config.log_origin = 'interactive choice'
        config.log_explicit = True
        settings_module.record_origin(config, 'log_level', 'editor')
        ui.event('settings.selection', {**settings_module.selection_metadata(config, 'log_level'),
                 'operation_authorization': False}, 'debug')
    log.level = config.log_level
    log.history = config.log_history
    collect_order_reference(config, device, ui, ask=bool(
        getattr(ui, 'internal_log', None) is not None and config.interactive and
        config.log_level != 'none' and not config.log_path))
    if config.log_level == 'none':
        log.discard()
        config.log_setup_done = True
        ui.text('Activity logging: none; no automatic recovery companion. Internal Debug remains on.' if getattr(ui, 'internal_log', None) else
                'Activity logging: none; no automatic recovery companion. Save the terminal buffer if needed.', role='secondary')
        return
    if device is None and not config.log_path and not target_free and not force_open:
        ui.text('Log: preparing a private activity file after target identity is checked.', role='secondary')
        return
    identity = log_operator_identity()
    explicit_path = bool(config.log_path)
    session_id = ui.events.session_id + '-%06d' % ui.events.sequence
    suggested = config.log_path or (target_log_destination(config.log_level, identity, session_id, config, device, runner.simulated)
                    if device is not None else helper_log_destination(config.log_level, identity, config))
    # Keep the raw proposal until validation so an invalid directory-only name
    # cannot silently become a file name after abspath().
    ui.field('Log owner', '%s (UID %d, GID %d)' % (identity['route'], identity['uid'], identity['gid']), minimum='verbose')
    deferred = bool(getattr(config, "_default_log_deferred", False))
    while True:
        proposed = ui.question('Log destination', suggested,
            hint='A new private regular file (0600) is required on proven storage. Existing files are never overwritten or appended.') if config.interactive and not deferred else suggested
        deferred = False
        destination = None
        try:
            interactive_path = config.interactive and (not explicit_path or proposed != suggested or getattr(config, "_draft_recording", False))
            destination = (operator_export_path(proposed, identity) if interactive_path else normalize_log_destination(proposed, identity))
            if (defer_open and not log.active and device is not None and
                    (not explicit_path and proposed == suggested or getattr(config, "_draft_recording", False))):
                # Automatic home name remains a draft. Explicit alternate
                # paths are checked/opened when deliberately requested.
                config._default_log_deferred = True
                if getattr(config, "_draft_log_description", None) != (destination, log.level):
                    ui.field("Log after Start", destination + " | Log level: " + log.level, role="secondary")
                    config._draft_log_description = (destination, log.level)
                return
            config._default_log_deferred = False
            config._draft_recording = False
            open_protected_log(log, destination, identity, runner, device, target_free=target_free,
                               prepare=not explicit_path and proposed == suggested)
            config.log_path, config.log_setup_done = log.path, True
            ui.event('logging.selection', {'role': 'operator', 'path': log.path, 'level': log.level, 'origin': config.log_origin,
                     'history': log.history, 'work_order_reference': config.order_ref,
                     'owner_uid': identity['uid'], 'owner_gid': identity['gid'], 'owner_route': identity['route'],
                     'operator_access_verified': True, 'backing': log.directory_observation})
            ui.field('Log', log.path + ' | Log level: ' + log.level + (' | display history' if log.history == 'display' else ''))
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
                ui.text('Activity logging: none; no automatic recovery companion. Internal Debug remains on.' if getattr(ui, 'internal_log', None) else
                        'Activity logging: none; no automatic recovery companion. Save the terminal buffer if needed.', role='secondary')
                return
            if action == 'cancel':
                raise runtime_errors.OperatorQuit('Operator cancelled protected journal setup')
            suggested, explicit_path = proposed, True
