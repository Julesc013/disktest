#!/usr/bin/env python3
"""Capture actual Runner controls; GNU dd writes only disposable regular files.

This supplementary gallery is not the full registered-screen qualification.
No block device is opened. A paced FIFO fixture creates real native progress and
an intentional producer delay; a separate Python fixture demonstrates a
boundary-only command that continues while its control menu remains open.
"""
import argparse
import datetime
import hashlib
import html
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "source"))
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'tools'))
from source_metadata import runtime_binding, runtime_declarations
from support.worker_pty import PtySession
from capture_extra_control_rc5 import capture_extra
from control_finishing_spec import KINDS as EXTRA_CASES, INPUTS as EXTRA_INPUTS
import generate_previews_07 as renderer
from disktest import constants, ownership_locks, runtime_errors, value_parsing


CAPACITY = 8 * 1024 * 1024
COMMAND_TIMEOUT = 30
# This starts after the capture's final resume/quit decision. Allow the whole
# command budget plus bounded fixture settlement and debug-journal closure;
# PtySession.result() alone retains its short, general-test eight-second wait.
RESULT_TIMEOUT = COMMAND_TIMEOUT + 10
CASES = tuple((name + '-%sx40' % columns, kind, columns, 40)
              for name, kind in (('native-dd', 'dd_direct'), ('native-stalled-dd', 'dd_read_stall'),
                                 ('continuing-boundary', 'boundary'))
              for columns in (80, 100)) + (('native-stalled-dd-plain-80x40', 'dd_read_stall', 80, 40),) + tuple((name, kind, columns, 40) for name, (kind, columns, _) in EXTRA_CASES.items())
INPUTS = ('tools/capture_control_rc5.py', 'tests/test_runner_07.py', 'tests/support/worker_pty.py', 'tests/support/paths.py',
          'tests/runtime_fixture.py', 'tests/runner_fixtures.py',
          'tests/generate_previews_07.py', 'tests/generate_previews_06.py',
          'tests/generate_mock_buffers.py', 'tools/source_metadata.py') + EXTRA_INPUTS


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_events(path, complete=False):
    if not path.exists():
        return []
    with path.open('rb') as stream:
        raw = stream.read(8 * 1024 * 1024 + 1)
    if len(raw) > 8 * 1024 * 1024:
        raise RuntimeError('Control capture exceeded its bounded event-file size')
    lines = raw.splitlines(keepends=True)
    if lines and not lines[-1].endswith(b'\n'):
        if complete:
            raise RuntimeError('Completed control capture has a partial event')
        lines.pop()
    records = [value_parsing.strict_json_loads(line.decode('utf-8')) for line in lines]
    if any(type(record) is not dict or type(record.get('sequence')) is not int for record in records):
        raise RuntimeError('Control capture has invalid event records')
    if records and [record['sequence'] for record in records] != list(range(
            records[0]['sequence'], records[0]['sequence'] + len(records))):
        raise RuntimeError('Control capture lost or duplicated an event')
    return records


def require_status_evidence(records, kind):
    statuses = [event['payload'] for event in records if event.get('kind') == 'command.status']
    if not statuses:
        raise RuntimeError('No actual command status was recorded')
    for item in statuses:
        if (item.get('coverage_validated') is not False or
                item.get('hardware_quiescence_established') is not False):
            raise RuntimeError('Provisional status claimed accepted coverage or hardware quiescence')
        if item.get('state') == 'paused':
            tasks = item.get('observed_task_states')
            if not tasks or any(state not in ('T', 't') or type(count) is not int or count <= 0
                                for state, count in tasks.items()):
                raise RuntimeError('Paused status lacks an all-stopped task observation')
    if kind == 'boundary':
        if not any(item.get('control_open') and item.get('state') == 'waiting' for item in statuses):
            raise RuntimeError('Boundary capture did not observe the continuing worker')
    else:
        if not any(item.get('state') == 'paused' for item in statuses):
            raise RuntimeError('Native capture lacks observed userspace suspension')
        if not any(type(item.get('reported_bytes')) is int and 0 < item['reported_bytes'] < CAPACITY
                   and item.get('expected_bytes') == CAPACITY for item in statuses):
            raise RuntimeError('Native capture lacks actual partial progress')
        if kind == 'dd_read_stall' and not any(
                type(item.get('no_increase_active_seconds')) in (int, float) and
                item['no_increase_active_seconds'] >= 15 for item in statuses):
            raise RuntimeError('Stalled capture did not retain the actual no-increase interval')
    return statuses


def wait_for_status(session, path, predicate, seconds=8):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        session.drain(.04)
        matches = [event['payload'] for event in read_events(path)
                   if event.get('kind') == 'command.status' and predicate(event['payload'])]
        if matches:
            return matches[-1]
    raise RuntimeError('Expected control status was not observed before the fixture deadline')


def wait_for_result(session):
    session.wait('FINAL_RESULT ', deadline=RESULT_TIMEOUT)
    return session.result()


def render_frame(destination, name, raw, end, columns, rows, title, caption="ACTUAL RUNNER PTY / DISPOSABLE FIXTURE"):
    screen = renderer.replay(raw, columns, rows, end=end)
    visible = screen.lines[-rows:]
    lines = [''.join(cell[0] for cell in row[:columns]) for row in visible]
    lines += [''] * (rows - len(lines))
    viewport = destination / (name + '.viewport.txt')
    viewport.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    record = {'file': viewport.name, 'sha256': digest(viewport), 'bytes': viewport.stat().st_size,
              'viewport': viewport.name, 'viewport_sha256': digest(viewport),
              'columns': columns, 'rows': rows, 'source_end_byte': end,
              'source_sha256': hashlib.sha256(raw).hexdigest(), 'title': title}
    if not renderer.TEXT_ONLY:
        picture = renderer.png_view(screen, title, caption)
        image = destination / (name + '.png')
        picture.save(image, 'PNG', optimize=True)
        record.update(file=image.name, sha256=digest(image), bytes=image.stat().st_size,
                      pixel_width=picture.width, pixel_height=picture.height)
    return record


def capture_case(case, destination):
    name, kind, columns, rows = case
    check = unittest.TestCase()
    with tempfile.TemporaryDirectory(prefix='disktest-control-log-') as temporary:
        log_path = Path(temporary) / 'actual-debug.jsonl'
        setup = ('import stat\n'
                 'r.ui.output="normal"\nr.heartbeat=.3\n'
                 'r.operation_label=%r\n' % ('Boundary-only disposable Python worker' if kind == 'boundary'
                                             else 'GNU dd reads a paced disposable-file stream' if kind == 'dd_read_stall'
                                             else 'GNU dd zero write to disposable regular file') +
                 'r.target_label="DISPOSABLE FIXTURE; no disk device"\n'
                 'capture_log=d.EvidenceLog(level="debug")\n'
                 'r.ui.log=capture_log\n'
                 'capture_log.open(%r,lambda fd,info:stat.S_ISDIR(info.st_mode))\n' % str(log_path) +
                 'capture_run=r.run\n'
                 'def run_and_close(argv,**kwargs):\n'
                 ' try: return capture_run(argv,**kwargs)\n'
                 ' finally: capture_log.close()\n'
                 'r.run=run_and_close\n')
        if '-plain-' in name:
            setup += 'r.ui.progress_mode="plain"\n'
        session = PtySession(check, native='' if kind == 'boundary' else kind,
                             mode='boundary' if kind == 'boundary' else 'worker',
                             # The continuing fixture has an explicit bounded
                             # release, not a guessed 1.6-second scheduling window.
                             duration=20 if kind == 'boundary' else 1.6, timeout=COMMAND_TIMEOUT,
                             setup=setup, lock=True, color='always', columns=columns, rows=rows,
                             controlled_release=kind == 'boundary')
        frames = []
        try:
            # Normal display releases a native stdout excerpt after completion.
            # Bind the live fixture PID from the real status journal instead of
            # waiting for a deliberately suppressed WORKER_READY marker.
            first = wait_for_status(session, log_path, lambda item: type(item.get('pid')) is int)
            session.worker_pid = first['pid']
            if kind == 'boundary':
                session.interrupt()
                session.wait('Resume this run')
                # A repeated snapshot can mean the child has not been
                # scheduled yet. Require the same live PID in the open menu
                # and a strictly newer counter before refreshing the frame.
                wait_for_status(session, log_path, lambda item: item.get('state') == 'waiting'
                                and item.get('control_open') and item.get('pid') == session.worker_pid
                                and item.get('observed_task_states'))
                session.wait_for_counter_advance()
                frames.append(('continuing', len(session.buffer), 'Boundary control; worker continues'))
                session.interrupt()
                session.wait('Resume this run', after='Control remains open; refreshing observed status.')
                session.drain(.15)
                frames.append(('refreshed', len(session.buffer), 'Repeated Ctrl+C; observed state refreshed'))
                session.answer('yes')
                # Release only after an actual accepted Resume of the still
                # running attempt, not merely typed input or fabricated status.
                session.wait('Continuing the same attempt; reported progress is retained.')
                session.release_marker.touch(mode=0o600, exist_ok=False)
            else:
                wait_for_status(session, log_path, lambda item: type(item.get('reported_bytes')) is int
                                and 0 < item['reported_bytes'] < CAPACITY)
                if kind == 'dd_read_stall':
                    wait_for_status(session, log_path, lambda item:
                                    (item.get('no_increase_active_seconds') or 0) >= 15.1, seconds=20)
                    session.wait('B reported;', deadline=3)
                    if '-plain-' not in name:
                        import re
                        deadline = time.monotonic() + 3
                        while not any(float(age) >= 15 for age in re.findall(rb'no increase ([0-9]+\.[0-9]+)s', session.buffer)):
                            if time.monotonic() >= deadline:
                                raise RuntimeError("Observed stalled status was not yet visible in the terminal")
                            session.drain(.05)
                    session.drain(.05)
                    frames.append(('stalled', len(session.buffer), 'Intentional producer gap; last native count retained'))
                else:
                    session.wait('B reported;', deadline=3)
                    session.drain(.05)
                    frames.append(('running', len(session.buffer), 'Actual GNU dd progress on an 8 MiB regular file'))
                session.interrupt()
                session.wait('Worker state: paused')
                wait_for_status(session, log_path, lambda item: item.get('state') == 'paused')
                before = session.target.stat().st_size
                session.drain(.15)
                check.assertEqual(session.target.stat().st_size, before)
                with check.assertRaises(runtime_errors.CheckError):
                    ownership_locks.Ownership('fixture', str(session.path / 'locks'), require_root=False).acquire()
                if '-plain-' not in name:
                    frames.append(('paused', len(session.buffer), 'Ctrl+C; same worker and ownership retained'))
                if kind == 'dd_read_stall':
                    session.answer('no')
                    session.wait('Quit this run?')
                    if '-plain-' not in name:
                        frames.append(('quit', len(session.buffer), 'Protected quit; No remains the default'))
                    session.answer('yes')
                else:
                    session.answer('yes')
            result = wait_for_result(session)
            check.assertEqual(result['actor_state'], 'terminated')
            check.assertEqual(result['interrupted'], kind == 'dd_read_stall')
            check.assertFalse(result['timed_out'])
            check.assertFalse(result['cleanup_causes'])
            if kind != 'dd_read_stall':
                check.assertEqual(result['returncode'], 0)
            records = read_events(log_path, complete=True)
            statuses = require_status_evidence(records, kind)
            file_evidence = None
            if kind != 'boundary':
                size = session.target.stat().st_size
                file_evidence = {'bytes': size, 'sha256': digest(session.target),
                                 'regular_file': session.target.is_file(), 'physical_hardware_qualified': False}
                if kind == 'dd_direct':
                    check.assertEqual(size, CAPACITY)
                    check.assertEqual(file_evidence['sha256'], hashlib.sha256(bytes(CAPACITY)).hexdigest())
                else:
                    check.assertEqual(size, CAPACITY)
                    check.assertEqual(file_evidence['sha256'], hashlib.sha256(b'\xa5' * CAPACITY).hexdigest())
                    file_evidence['unchanged_source_for_paced_stream'] = True
            raw = session.buffer
            (destination / (name + '.ansi.txt')).write_bytes(raw)
            (destination / (name + '.txt')).write_text(renderer.old_gallery.printable_terminal(
                raw.decode('utf-8')), encoding='utf-8')
            (destination / (name + '.result.json')).write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
            shutil.copyfile(log_path, destination / (name + '.events.jsonl'))
            images = [render_frame(destination, name + '-' + frame, raw, end, columns, rows, title)
                      for frame, end, title in frames]
            files = [{'file': name + suffix, 'bytes': (destination / (name + suffix)).stat().st_size,
                      'sha256': digest(destination / (name + suffix))}
                     for suffix in ('.ansi.txt', '.txt', '.result.json', '.events.jsonl')]
            return {'name': name, 'kind': kind, 'columns': columns, 'rows': rows,
                    'images': images, 'files': files, 'command': result['argv'],
                    'status_observations': len(statuses), 'returncode': result['returncode'],
                    'interrupted': result['interrupted'], 'actor_state': result['actor_state'],
                    'file_evidence': file_evidence,
                    'fixture_scope': 'Actual Runner and journal; no full Execution admission or hardware qualification',
                    'producer_delay_seconds': 17 if kind == 'dd_read_stall' else 0,
                    'progress_mode': 'plain' if '-plain-' in name else 'auto'}
        finally:
            session.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', action='append', choices=[case[0] for case in CASES], default=[])
    parser.add_argument('--text-only', action='store_true', help='Retain terminal cells and real event files; do not render images')
    args = parser.parse_args()
    renderer.TEXT_ONLY = args.text_only
    destination = args.output.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    before = runtime_binding(ROOT)
    inputs = {name: digest(ROOT / name) for name in INPUTS}
    selected = [case for case in CASES if not args.case or case[0] in args.case]
    tool = shutil.which('dd', path=constants.SAFE_PATH)
    dependency = None
    if any(case[1] != 'boundary' for case in selected):
        if not tool:
            raise RuntimeError('Actual GNU dd is required; no synthetic replacement is allowed')
        completed = subprocess.run([tool, '--version'], capture_output=True, text=True, check=True, timeout=5)
        dependency = {'path': tool, 'version': completed.stdout.splitlines()[0], 'sha256': digest(tool)}
    records = []
    for case in selected:
        print('Capturing ' + case[0], flush=True)
        if case[0] in EXTRA_CASES:
            records.append(capture_extra(case, destination, render_frame, renderer.old_gallery.printable_terminal))
        else:
            records.append(capture_case(case, destination))
    if runtime_binding(ROOT) != before or any(digest(ROOT / name) != value for name, value in inputs.items()):
        raise RuntimeError('Runtime or capture inputs changed; retain as exploratory only and regenerate')
    manifest = {'schema_version': 2 if args.text_only else 1, **before, 'generator_inputs': inputs,
                'program_version': runtime_declarations(ROOT / 'run.py')['VERSION'],
                'captured_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                'method': 'Actual PTY bytes, product debug journals and separate machine JSONL, replayed into terminal cells',
                'scope': 'Supplementary native-control gallery; not all registered screens',
                'hardware_qualified': False, 'gnu_dd': dependency,
                'fio': {'used': False, 'reason': 'This harness requires only verified GNU dd and controlled Python workers'},
                'complete_declared_cases': not bool(args.case), 'cases': records,
                'summary': ({'sessions': len(records), 'images': 0, 'text_viewports': sum(len(item['images']) for item in records)}
                            if args.text_only else {'sessions': len(records), 'images': sum(len(item['images']) for item in records)})}
    lines = ['<!doctype html><html lang=en><meta charset=utf-8>',
             '<meta name=viewport content="width=device-width,initial-scale=1">',
             '<title>DiskTest actual control captures</title>',
             '<style>body{font:16px/1.5 system-ui;max-width:100rem;margin:2rem auto;padding:1rem}img{max-width:100%;height:auto}figure{margin:2rem 0}</style>',
             '<h1>Actual DiskTest control captures</h1>',
             '<p>Real Runner, product journal and PTY output. GNU dd touches only disposable regular files. ',
             'A paced FIFO produces the deliberate delay. These frames do not qualify any physical drive.</p>']
    for record in records:
        lines.append('<h2>' + html.escape(record['name']) + '</h2>')
        lines.append('<p><a href="%s.txt">Complete terminal transcript</a> · <a href="%s.events.jsonl">Actual debug journal</a></p>' % (record['name'], record['name']))
        for frame in record['images']:
            if args.text_only:
                lines.append('<p><a href="%s">%s (monospaced terminal cells)</a></p>' %
                             (frame['file'], html.escape(frame['title'])))
            else:
                lines.append('<figure><img src="%s" alt="%s"><figcaption>%s</figcaption></figure>' %
                             (frame['file'], html.escape(frame['title'], quote=True), html.escape(frame['title'])))
    (destination / 'index.html').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    manifest['gallery'] = {'file': 'index.html', 'sha256': digest(destination / 'index.html')}
    (destination / 'control-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(manifest['summary'], sort_keys=True))


if __name__ == '__main__':
    main()
