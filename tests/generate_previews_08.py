#!/usr/bin/env python3
"""Capture current DiskTest output from the executable; never authorize a real disk.

Reuse the established PTY recorder and terminal-cell renderer. The ordinary
cases are synthetic hardware fixtures. --native runs dd/fio only on disposable
regular files. No screen body text is written by this generator.
"""
import argparse
import hashlib
import html
import json
import re
import sys
import time

import generate_previews_07 as capture


CASES = dict(capture.CASES)
CASES.update({
    'wizard_40x25': ('sata-hdd', True, (), 40, 'xterm-256color'),
    'wizard_80x25': ('sata-hdd', True, (), 80, 'xterm-256color'),
    'narrow_40x25': ('sata-hdd', False, (), 40, 'xterm-256color'),
    'hold_40x25': ('crc-error', False, (), 40, 'xterm-256color'),
    'failed_40x25': ('medium-error', False, (), 40, 'xterm-256color'),
    'compact_80x25': ('sata-ssd', False, (), 80, 'xterm-256color'),
    'wide_160x50': ('sata-ssd', False, (), 160, 'xterm-256color'),
})
CASES.update({
    'unknown_media': ('unknown-media', False, (), 80, 'xterm-256color'),
    'encrypted_layout': ('encrypted-layout', False, (), 80, 'xterm-256color'),
    'inactive_member': ('inactive-member', False, (), 80, 'xterm-256color'),
    'sed_locked': ('sed-locked', False, (), 80, 'xterm-256color'),
    'missing_tools': ('missing-metadata-tools', False, (), 80, 'xterm-256color'),
    'hpe_unknown_defects': ('hpe-unknown-defects', False, ('--accept-optional-smart-gap',), 80, 'xterm-256color'),
    'other_disk_events': ('other-disk-events', False, (), 80, 'xterm-256color'),
    'scoped_exception': ('inactive-member', True, (), 80, 'xterm-256color'),
    'hot_hdd_default': ('hot-hdd', False, (), 80, 'xterm-256color'),
    'hot_ssd_default': ('hot-ssd', False, (), 80, 'xterm-256color'),
    'hot_hdd_limit': ('hot-hdd', False, ('--max-temperature', '55', '--cooldown-seconds', '0'), 80, 'xterm-256color'),
    'nvme_temperature': ('nvme-temperature', False, (), 80, 'xterm-256color'),
    'temperature_settings': ('hot-hdd', True, (), 80, 'xterm-256color'),
})

HEIGHTS = {'wizard_40x25': 25, 'wizard_80x25': 25,
           'narrow_40x25': 25, 'hold_40x25': 25, 'failed_40x25': 25,
           'compact_80x25': 25}


class ExceptionAnswers(capture.WizardAnswers):
    """Drive the actual two-confirmation UI; never synthesize its output."""
    def __call__(self, prompt):
        if prompt.startswith('Start this procedure'):
            self.approvals += 1
            return 'exceptions' if self.approvals == 1 else 'yes'
        answers = {
            'Exception number, or done': '1',
            'Authorize this specific risk and scope': 'yes',
            'Authorized job/exception reference': 'QO-SYNTHETIC-08',
            'Reason for this exception': 'Disposable synthetic inactive member; explicit data-erasure authorization',
            'Target serial and reference': 'SIM-INACTIVE-MEMBER QO-SYNTHETIC-08',
        }
        for label, response in answers.items():
            if prompt.startswith(label):
                return response
        return super().__call__(prompt)


class TemperatureAnswers(capture.WizardAnswers):
    """Exercise the optional guard through the actual numbered settings UI."""
    def __call__(self, prompt):
        if prompt.startswith('Start this procedure'):
            self.approvals += 1
            return 'settings' if self.approvals == 1 else 'yes'
        if prompt.startswith('Setting'):
            self.settings += 1
            return '10' if self.settings == 1 else '0'
        if prompt.startswith('Temperature safeguards (off, auto, or Celsius)'):
            return '55'
        if prompt.startswith('Total idle cooling budget seconds (0 disables waiting)'):
            return '0'
        return super().__call__(prompt)


ORIGINAL_PROMPT_READER = capture.old_gallery.displayed_prompt


def exception_prompt(buffer):
    # Blank defaults deliberately have no brackets. Recognize their actual last
    # line, rather than accidentally answering an earlier bracketed question.
    plain = capture.old_gallery.printable_terminal(buffer)
    last = plain.rsplit('\n', 1)[-1]
    for label in ('Authorized job/exception reference', 'Reason for this exception',
                  'Target serial and reference'):
        if last == label + ': ':
            return last
    return ORIGINAL_PROMPT_READER(buffer)


def capture_inputs():
    """Bind the recorder, terminal renderer and native fixture to the captures."""
    paths = ('tests/generate_previews_08.py', 'tests/generate_previews_07.py',
             'tests/generate_previews_06.py', 'tests/generate_mock_buffers.py',
             'tests/test_runner_07.py')
    return {name: hashlib.sha256((capture.ROOT / name).read_bytes()).hexdigest()
            for name in paths}


def write_index(destination, manifest):
    version = manifest['program_version']
    description = (
        'These screens replay real PTY bytes emitted by disktest.py. Hardware '
        'replies in the main cases are synthetic. Optional native cases use '
        'disposable regular files. They do not establish hardware qualification.'
    )
    details = (
        'The primary terminal is 80 columns by 50 rows. Other grids are named '
        'explicitly. ANSI foreground roles use the shown dark terminal palette; '
        'a real terminal supplies its own palette. Captions outside the grid '
        'identify the fixture. Full printable output and original ANSI bytes '
        'are retained. Resize events change subsequent output; historical '
        'reflow is not emulated. Unknown terminal controls are rejected.'
    )
    lines = ['# Disktest ' + version + ' — actual output previews', '',
             description, '', details, '',
             'Executable SHA-256: `' + manifest['source_sha256_after'] + '`.', '',
             'Source unchanged throughout captures: **' +
             str(manifest['source_unchanged']) + '**.', '',
             '[Open the image gallery](index.html).', '']
    gallery = []
    for case in manifest['cases']:
        name = case['name']
        title = name.replace('_', ' ')
        lines += ['## ' + title, '']
        if 'exit_status' in case:
            lines += ['Actual process exit: `%s`.' % case['exit_status'], '']
        lines += ['[Full printable output](' + name + '.txt) · '
                  '[Raw PTY](' + name + '.ansi.txt)', '']
        gallery.append('<section><h2>' + html.escape(title) + '</h2><p>' +
                       '<a href="' + name + '.txt">Full printable output</a> · '
                       '<a href="' + name + '.ansi.txt">Raw PTY</a></p>')
        for image in case['images']:
            lines += ['![' + image['title'] + '](' + image['file'] + ')', '']
            gallery.append('<figure><img loading="lazy" src="' + image['file'] +
                           '" alt="' + html.escape(image['title'], quote=True) +
                           '"><figcaption>' + html.escape(image['title']) +
                           ' — %s × %s cells</figcaption></figure>' %
                           (image['columns'], image['rows']))
        gallery.append('</section>')
    (destination / 'README.md').write_text('\n'.join(lines), encoding='utf-8')
    document = ('<!doctype html><html lang="en"><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1">'
                '<title>Disktest ' + html.escape(version) + ' — actual output</title>'
                '<style>body{font:16px/1.55 system-ui,sans-serif;margin:2rem;'
                'background:#f6f7f9;color:#182536;max-width:115rem}'
                'h1,h2{line-height:1.15}p{max-width:85ch}section{margin:3rem 0}'
                'figure{display:inline-block;vertical-align:top;margin:0 1rem 2rem 0;'
                'max-width:100%}img{display:block;max-width:100%;height:auto;'
                'border-radius:6px}figcaption{max-width:70ch;font-size:.9rem;'
                'margin-top:.5rem}code{overflow-wrap:anywhere}a{color:#064e9e}'
                '</style><h1>Disktest ' + html.escape(version) +
                ' — actual output</h1><p>' + html.escape(description) + '</p><p>' +
                html.escape(details) + '</p><p>Executable SHA-256: <code>' +
                manifest['source_sha256_after'] + '</code></p>' +
                ''.join(gallery) + '</html>')
    (destination / 'index.html').write_text(document, encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=tuple(CASES), action='append')
    parser.add_argument('--native', action='store_true',
                        help='Include real dd/fio on disposable regular files')
    parser.add_argument('--allow-changing-source', action='store_true',
                        help='Development only; final captures must not use this')
    options = parser.parse_args()
    capture.DEST = capture.ROOT / 'previews'
    capture.DEST.mkdir(parents=True, exist_ok=True)
    before = hashlib.sha256(capture.SCRIPT.read_bytes()).hexdigest()
    inputs_before = capture_inputs()
    runtime = capture.load_runtime()
    receipts = []
    for name in options.case or CASES:
        capture.ROWS = HEIGHTS.get(name, 50)
        for pattern in (name + '_*.png', name + '_*.viewport.txt'):
            for path in capture.DEST.glob(pattern):
                path.unlink()
        answer_class, prompt_pattern = capture.WizardAnswers, capture.BASE_PROMPT_PATTERN
        try:
            if name == 'scoped_exception':
                capture.WizardAnswers = ExceptionAnswers
                capture.old_gallery.displayed_prompt = exception_prompt
                capture.BASE_PROMPT_PATTERN += '|' + '|'.join(re.escape(label) for label in (
                    'Exception number, or done', 'Authorize this specific risk and scope',
                    'Authorized job/exception reference', 'Reason for this exception',
                    'Target serial and reference'))
            elif name == 'temperature_settings':
                capture.WizardAnswers = TemperatureAnswers
                capture.BASE_PROMPT_PATTERN += '|' + '|'.join(re.escape(label) for label in (
                    'Temperature safeguards (off, auto, or Celsius)',
                    'Total idle cooling budget seconds (0 disables waiting)'))
            receipt = capture.capture_case(name, CASES[name], runtime)
        finally:
            capture.WizardAnswers, capture.BASE_PROMPT_PATTERN = answer_class, prompt_pattern
            capture.old_gallery.displayed_prompt = ORIGINAL_PROMPT_READER
        if name == 'scoped_exception':
            raw = (capture.DEST / (name + '.ansi.txt')).read_bytes()
            if receipt['exit_status'] != 0 or b'Recorded scoped exception H-INACTIVE-LAYOUT' not in raw:
                raise RuntimeError('The actual exception workflow did not complete the authorized synthetic procedure')
            for suffix, label, title in (
                    ('risk', 'Authorize this specific risk and scope', 'Specific risk / first confirmation defaults to no'),
                    ('identity', 'Target serial and reference', 'Exact target and authority / second confirmation'),
                    ('review', 'Start this procedure', 'Rebuilt procedure / separate final Start')):
                matches = [item for item in receipt['prompts'] if item['prompt'].startswith(label)]
                at = matches[-1]['byte_offset']
                receipt['images'].append(capture.save_frame(name + '_' + suffix, raw, at,
                    receipt['columns'], receipt['resize_events'], title))
            receipt['images'].append(capture.save_frame(name + '_conclusion', raw, len(raw),
                receipt['columns'], receipt['resize_events'], 'Authorized inactive-layout erasure / actual synthetic result'))
        if not receipt['images']:
            raw = (capture.DEST / (name + '.ansi.txt')).read_bytes()
            receipt['images'].append(capture.save_frame(
                name + '_conclusion', raw, len(raw), receipt['columns'],
                receipt['resize_events'], name + ' / Conclusion'))
        if name in ('hot_hdd_default', 'hot_ssd_default', 'hot_hdd_limit', 'nvme_temperature', 'temperature_settings'):
            raw = (capture.DEST / (name + '.ansi.txt')).read_bytes()
            plain = capture.old_gallery.printable_terminal(raw.decode('utf-8', 'backslashreplace'))
            compact = re.sub(r'\s+', ' ', plain)
            expected = 0 if name in ('hot_hdd_default', 'hot_ssd_default') else 3
            conclusion = 'PASS — PROCEDURE COMPLETED' if expected == 0 else 'HOLD INCOMPLETE — THERMAL'
            if receipt['exit_status'] != expected or 'FINAL CONCLUSION — ' + conclusion not in compact:
                raise RuntimeError('Unexpected temperature preview result: ' + name)
            if name in ('hot_hdd_default', 'hot_ssd_default', 'nvme_temperature'):
                stages = re.search(r'Steps: (\d+) complete / (\d+) planned', compact)
                coverage = ('Full zero write: COMPLETE' if name == 'hot_hdd_default' else
                            'Full readback: full logical read complete')
                if ('Temperature guard: off' not in compact or coverage not in compact or
                        not stages or stages[1] != stages[2] or int(stages[1]) == 0):
                    raise RuntimeError('Disabled guard did not preserve the full workload: ' + name)
            if name == 'temperature_settings':
                for suffix, label, last, title in (
                        ('off_menu', 'Setting', False, 'Temperature safeguards off / optional setting 10'),
                        ('threshold', 'Temperature safeguards (off, auto, or Celsius)', False, 'Optional temperature limit / default off'),
                        ('cooling', 'Total idle cooling budget seconds', False, 'Selected 55C limit / optional cooling budget'),
                        ('plan', 'Start this procedure', True, 'Updated plan / explicit 55C stop threshold')):
                    matches = [item for item in receipt['prompts'] if item['prompt'].startswith(label)]
                    if not matches:
                        raise RuntimeError('Temperature UI did not ask the expected question: ' + label)
                    at = matches[-1 if last else 0]['byte_offset']
                    receipt['images'].insert(-1, capture.save_frame(name + '_' + suffix, raw, at,
                        receipt['columns'], receipt['resize_events'], title))
            else:
                guard = raw.find(b'Temperature guard:')
                command = raw.find(b'CMD [SYNTHETIC]', guard) if guard >= 0 else -1
                if command < 0:
                    raise RuntimeError('Temperature preview did not reach a reviewable plan: ' + name)
                # An enabled guard may correctly stop in preflight, before
                # Step 1. The actual reviewed plan still precedes its command.
                end = raw.rfind(b'\n', 0, command) + 1
                receipt['images'].insert(0, capture.save_frame(name + '_plan', raw, end,
                    receipt['columns'], receipt['resize_events'], 'Actual planned procedure / temperature setting'))
        if name.startswith('wizard_'):
            raw = (capture.DEST / (name + '.ansi.txt')).read_bytes()
            approval = next(item for item in receipt['prompts']
                            if item['prompt'].startswith('Start this procedure'))
            receipt['images'].insert(0, capture.save_frame(
                name + '_approval', raw, approval['byte_offset'],
                receipt['columns'], receipt['resize_events'],
                '%s x %s / Final approval' % (receipt['columns'], receipt['rows'])))
        receipts.append(receipt)
        print('%s: actual exit %s, %s bytes, %s images' %
              (name, receipt['exit_status'], receipt['bytes'], len(receipt['images'])),
              flush=True)
    if options.native:
        capture.ROWS = 50
        receipts.extend(capture.capture_native())
    after = hashlib.sha256(capture.SCRIPT.read_bytes()).hexdigest()
    inputs_unchanged = inputs_before == capture_inputs()
    manifest = {
        'source_sha256_before': before, 'source_sha256_after': after,
        'source_unchanged': before == after, 'program_version': runtime.VERSION,
        'capture_input_hashes': inputs_before, 'capture_inputs_unchanged': inputs_unchanged,
        'python': sys.version, 'capture_kind': 'actual PTY',
        'primary_terminal': {'columns': 80, 'rows': 50},
        'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'cases': receipts,
    }
    (capture.DEST / 'manifest.json').write_text(json.dumps(manifest, indent=2),
                                             encoding='utf-8')
    write_index(capture.DEST, manifest)
    if (before != after or not inputs_unchanged) and not options.allow_changing_source:
        raise RuntimeError('Source or capture inputs changed during captures; regenerate after freeze')
    print('Capture manifest saved; source unchanged:', before == after)


if __name__ == '__main__':
    main()
