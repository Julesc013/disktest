"""Additional actual CLI/Runner PTY journeys for the canonical control gallery.

Every device is synthetic. The native control routes supervise a test-owned
Python child that only writes known pipe bytes and waits; firmware/kernel
states are expressly modelled, not physical observations.
"""
import hashlib
import json
from pathlib import Path
import time

from test_rc5_control_finishing import BASE, ControlPTY, worker_source


from control_finishing_spec import KINDS, SCOPE


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def wait_worker(session):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        raw = session.machine.read_bytes()
        if b'fixture.control-bound' in raw and b'T1VUAP8K' in raw and b'RVJSAf4K' in raw:
            return
        if session.eof:
            break
        session.drain(.04)
    raise RuntimeError('Fixture did not produce actual known pipe bytes')


def capture_extra(case, destination, render_frame, printable):
    name, kind, columns, rows = case
    args = BASE + ('--control-terminal',)
    redirected = True
    fixture = None
    if kind == 'cli-step':
        args += ('--step',)
    elif kind == 'cli-reject':
        redirected = False
    elif kind.startswith('worker-'):
        fixture = worker_source(kind[7:])
        if kind == 'worker-sink':
            args = tuple(item for item in args if item != '--no-log') + ('--log','__FIXTURE_JOURNAL__','--log-level','debug')
    else:
        args = tuple('async-fallback' if item == 'sata-ssd' else item for item in args)
        args += ('--read-engine', 'libaio', '--read-engine-policy',
                 'strict' if kind == 'recovery-strict' else 'preferred', '--recovery', 'ask')
    session = ControlPTY(args, redirected=redirected, fixture_source=fixture, columns=columns, rows=rows)
    frames = []
    def mark(role, token, after=0):
        at = session.wait(token, after=after)
        frames.append((role, at, name + ': ' + role))
        return at
    def see(token, after=0):
        return session.wait(token, after=after)
    try:
        if kind == 'cli-step':
            at = mark('stage', 'Next action [Continue]:')
            session.answer('b')
            at = see('existing plan only.', at)
            at = mark('back', 'Next action [Continue]:', at)
            session.answer('q')
            at = mark('quit', 'Quit this run? [No]:', at)
            session.answer('')
            at = see('Next action [Continue]:', at)
            session.answer('')
            at = mark('resumed', 'Next action [Continue]:', at)
            session.answer('q')
            at = see('Quit this run? [No]:', at)
            session.answer('yes')
        elif kind == 'cli-reject':
            # Actual strict JSONL was emitted on the PTY because stdout was not
            # redirected. Record a late frame with the invocation's error exit.
            pass
        elif kind == 'worker-firmware':
            at = mark('firmware', 'Resume this run [No]:')
            session.answer('no')
            at = mark('quit', 'Quit this run? [No]:', at)
            session.answer('yes')
        elif kind == 'worker-sink':
            mark('failed', 'AUDIT OUTPUT FAILED:')
        elif kind == 'worker-timeout':
            wait_worker(session)
            at = see('Command deadline exceeded;')
            mark('deadline', 'quiescence.', at)
        elif kind.startswith('worker-'):
            wait_worker(session)
            session.interrupt()
            at = see('Worker state: kernel-blocked.' if kind == 'worker-kernel' else 'Worker state: paused.')
            at = mark('held' if kind == 'worker-kernel' else 'paused', 'Resume this run [No]:', at)
            if kind == 'worker-skip':
                session.answer('skip')
            elif kind == 'worker-eof':
                import os
                os.write(session.fd, b'\x04')
            else:
                session.answer('')
                at = mark('quit', 'Quit this run? [No]:', at)
                if kind == 'worker-quit':
                    session.answer('')
                    at = mark('review', 'Resume this run [No]:', at)
                    session.answer('no')
                    at = see('Quit this run? [No]:', at)
                session.answer('yes')
            mark('skipped' if kind == 'worker-skip' else 'stopped', 'not a pass.', at)
        elif kind == 'recovery-strict':
            at = mark('strict', 'One full logical read is unavailable.')
            at = mark('continuation', 'Try this recovery route [No]:', at)
            session.answer('yes')
        else:
            at = mark('choice', 'Try this recovery route [No]:')
            session.answer('yes' if kind == 'recovery-accepted' else '')
            if kind == 'recovery-accepted':
                mark('remedy', 'no writes are added.', at)
        code = session.finish()
        expected = 2 if kind in ('cli-reject','worker-sink') else 0 if kind == 'recovery-accepted' else 3 if kind.startswith('recovery-') or kind in ('worker-skip','worker-timeout') else 130
        if code != expected:
            raise RuntimeError('%s returned %s, expected %s' % (name, code, expected))
        raw = session.buffer
        events_raw = session.machine.read_bytes() if redirected else raw.replace(b'\r\n', b'\n')
        if kind == 'worker-sink':
            machine_prefix = events_raw
            events_raw = session.journal.read_bytes()
            events = [json.loads(line) for line in events_raw.splitlines()]
            frames.append(('settled',len(raw),name+': settled'))
        else:
            events = session.events(redirected=redirected)
        if kind == 'cli-reject':
            # The explicit Debug control refusal is a machine event. Capture
            # the actual refusal's end, not later private-journal finalization
            # rows that can scroll the relevant event out of the viewport.
            offset, witnessed = 0, []
            for line in raw.splitlines(keepends=True):
                offset += len(line)
                event = json.loads(line)
                guidance = event.get('payload', {}).get('result_guidance', {})
                if (event.get('kind') == 'message' and guidance.get('verdict') == 'DISKTEST ERROR'
                        and 'Redirect debug stdout' in guidance.get('why', '')):
                    witnessed.append(offset)
            if len(witnessed) != 1:
                raise RuntimeError('Expected one observed Debug control refusal')
            frames.append(('rejected', witnessed[0], name + ': rejected'))
        elif kind.startswith('recovery-'):
            frames.append(('conclusion', len(raw), name + ': conclusion'))
        expected_frames = KINDS[name][2]
        if tuple(role for role, _at, _title in frames) != expected_frames:
            raise RuntimeError('Missing actual control frame(s): ' + name)
        if not raw.endswith(b'\n') and kind != 'cli-reject':
            # A final control region may end at a prompt only if unfinished.
            # Closed runs in this catalog are expected to have completed lines.
            raise RuntimeError('No terminal line ending at settled capture: ' + name)
        result = {'exit_code': code, 'event_count': len(events), 'scope': SCOPE,
                  'invocation_finish': [r['payload'] for r in events if r['kind'] == 'invocation.finish'],
                  'redirected_jsonl': redirected}
        paths = {
            '.ansi.txt': raw, '.txt': printable(raw.decode('utf-8')).encode('utf-8'),
            '.result.json': (json.dumps(result, indent=2) + '\n').encode('utf-8'),
            '.events.jsonl': events_raw,
        }
        if kind == 'worker-sink':
            paths['.machine-prefix.jsonl'] = machine_prefix
        for suffix, value in paths.items():
            (destination / (name + suffix)).write_bytes(value)
        images = [render_frame(destination, name + '-' + role, raw, at, columns, rows, title,
                               "ACTUAL CLI / SYNTHETIC TARGET OR MODELLED ACTOR")
                  for role, at, title in frames]
        return {'name': name, 'kind': kind, 'columns': columns, 'rows': rows, 'images': images,
                'files': [{'file': name + suffix, 'bytes': len(value), 'sha256': digest(value)} for suffix, value in paths.items()],
                'fixture_scope': SCOPE, 'exit_code': code, 'event_count': len(events),
                'modelled_actor': kind in ('worker-kernel','worker-firmware'), 'physical_hardware_qualified': False}
    finally:
        session.close()
