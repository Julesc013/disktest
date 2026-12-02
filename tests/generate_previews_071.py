#!/usr/bin/env python3
"""Capture 0.7.1 output from the executable; never authorize a real disk.

Reuse the established PTY recorder and terminal-cell renderer. The ordinary
cases are synthetic hardware fixtures. --native runs dd/fio only on disposable
regular files. No screen body text is written by this generator.
"""
import argparse
import hashlib
import html
import json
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
HEIGHTS = {'wizard_40x25': 25, 'wizard_80x25': 25,
           'narrow_40x25': 25, 'hold_40x25': 25, 'failed_40x25': 25,
           'compact_80x25': 25}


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
    capture.DEST = capture.ROOT / 'previews_071'
    capture.DEST.mkdir(parents=True, exist_ok=True)
    before = hashlib.sha256(capture.SCRIPT.read_bytes()).hexdigest()
    runtime = capture.load_runtime()
    receipts = []
    for name in options.case or CASES:
        capture.ROWS = HEIGHTS.get(name, 50)
        for pattern in (name + '_*.png', name + '_*.viewport.txt'):
            for path in capture.DEST.glob(pattern):
                path.unlink()
        receipt = capture.capture_case(name, CASES[name], runtime)
        if not receipt['images']:
            raw = (capture.DEST / (name + '.ansi.txt')).read_bytes()
            receipt['images'].append(capture.save_frame(
                name + '_conclusion', raw, len(raw), receipt['columns'],
                receipt['resize_events'], name + ' / Conclusion'))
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
    manifest = {
        'source_sha256_before': before, 'source_sha256_after': after,
        'source_unchanged': before == after, 'program_version': runtime.VERSION,
        'python': sys.version, 'capture_kind': 'actual PTY',
        'primary_terminal': {'columns': 80, 'rows': 50},
        'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'cases': receipts,
    }
    (capture.DEST / 'manifest.json').write_text(json.dumps(manifest, indent=2),
                                             encoding='utf-8')
    write_index(capture.DEST, manifest)
    if before != after and not options.allow_changing_source:
        raise RuntimeError('Source changed during captures; regenerate after freeze')
    print('Capture manifest saved; source unchanged:', before == after)


if __name__ == '__main__':
    main()
