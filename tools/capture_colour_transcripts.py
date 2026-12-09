#!/usr/bin/env python3
"""Selectable HTML review of actual colour-enabled synthetic DiskTest output.

No screenshots, physical I/O, or generated terminal text. Same-level human files equal the plain screen, and the raw Debug screen equals the independent internal journal.
"""
import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import zipfile

from source_metadata import runtime_binding, runtime_declarations
from validate_cli08 import EXPECTED

ROOT = Path(__file__).resolve().parents[1]
SGR = re.compile(r'\x1b\[([0-9;]*)m')
CASES = ('sas-short-same-hour', 'nvme-4kn', 'async-fallback', 'discard-error', 'medium-error', 'emc-520')
LEVELS = ('concise', 'normal', 'verbose', 'debug')
COLORS = {30:'#222',31:'#e06365',32:'#70cf94',33:'#f0c96b',34:'#80a7ff',35:'#ce95e9',
          36:'#77d6df',37:'#e0e2e4',90:'#8c959e',91:'#ff8589',92:'#9be8aa',93:'#ffe199',
          94:'#9bbaff',95:'#dda8f6',96:'#9deaf1',97:'#fff'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ansi_html(body):
    """Interpret only the application's actual SGR style; preserve all text."""
    state = {'color': None, 'bold': False, 'dim': False}
    parts, last = [], 0
    def span(text):
        if not text:
            return ''
        value = html.escape(text)
        styles = []
        if state['color']:
            styles.append('color:' + state['color'])
        if state['bold']:
            styles.append('font-weight:700')
        if state['dim']:
            styles.append('opacity:.67')
        return '<span style="%s">%s</span>' % (';'.join(styles), value) if styles else value
    for match in SGR.finditer(body):
        parts.append(span(body[last:match.start()]))
        for code in (int(i or 0) for i in match.group(1).split(';')):
            if code == 0:
                state.update(color=None, bold=False, dim=False)
            elif code == 1:
                state['bold'] = True
            elif code == 2:
                state['dim'] = True
            elif code == 22:
                state.update(bold=False, dim=False)
            elif code in COLORS:
                state['color'] = COLORS[code]
            elif code == 39:
                state['color'] = None
            else:
                raise ValueError('Unexpected SGR code: %s' % code)
        last = match.end()
    parts.append(span(body[last:]))
    return ''.join(parts)


def preview(directory, target, bundle):
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError('Use a fresh capture directory')
    before = runtime_binding(ROOT)
    version = runtime_declarations(ROOT / 'disktest.py')['VERSION']
    commit = subprocess.check_output(['git','rev-parse','HEAD'], cwd=str(ROOT), text=True).strip()
    rows, sections = [], []
    for scenario in CASES:
        captured = []
        for level in LEVELS:
            base = directory / (scenario + '-' + level)
            destination = base.with_suffix('.jsonl' if level == 'debug' else '.log')
            argv = [sys.executable, '-I', '-S', '-B', str(ROOT/'disktest.py'), '--simulate',scenario,
                    '--yes','--job-checked','--allow-destructive','--accept-optional-smart-gap',
                    '--color','always','--progress','plain','--output',level,'--log-level',level,'--log',str(destination)]
            if scenario == 'discard-error':
                argv.append('--discard')
            proc = subprocess.run(argv, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  timeout=90, env=dict(os.environ, XDG_STATE_HOME=str(base)+'-state', TERM='xterm-256color', COLUMNS='100', LINES='32'))
            raw = base.with_suffix('.ansi.txt'); control = base.with_suffix('.stderr.txt')
            raw.write_bytes(proc.stdout); control.write_bytes(proc.stderr)
            console = proc.stdout.decode('utf-8')
            plain = SGR.sub('', console)
            private, = (Path(str(base)+'-state') / 'disktest' / 'logs').glob('session-*.jsonl')
            private_path = base.with_suffix('.internal.jsonl')
            private.rename(private_path)
            match = (plain.encode() == private_path.read_bytes() and plain.encode().startswith(destination.read_bytes())
                     if level == 'debug' else plain.encode() == destination.read_bytes())
            if '\x1b' in plain or proc.returncode != EXPECTED[scenario][0] or not destination.is_file() or not match:
                raise ValueError('Wrong result, control sequence or console/journal mismatch: ' + scenario + '/' + level)
            if level in ('normal','verbose') and ('  $ ' not in plain or '\x1b[90m' not in console) and scenario not in ('emc-520',):
                raise ValueError('Missing native command colour or attempt: ' + scenario+'/'+level)
            row = {'scenario':scenario,'level':level,'exit':proc.returncode,'lines':len(plain.splitlines()),
                   'console_bytes':raw.stat().st_size,'journal_bytes':destination.stat().st_size,'equal_after_sgr':True,'internal_debug_sha256':digest(private_path), 'internal_debug_bytes':private_path.stat().st_size,
                   'console_sha256':digest(raw),'journal_sha256':digest(destination),'control_sha256':digest(control)}
            rows.append(row)
            if level == 'debug':
                # Full machine record lives in the accompanying evidence
                # bundle; keep the review page manageable and explicitly
                # disclose the selection rather than claiming it is complete.
                records = console.splitlines()
                sample = [line for line in records if any(token in line for token in ('"kind":"invocation.request"', '"kind":"command.start"', '"kind":"command.output"', '"kind":"command.terminal"', '"result_guidance"', '"kind":"journal.close"'))]
                sample = sample[:5] + sample[-2:] if len(sample) > 7 else sample
                console = '\n'.join(sample) + '\n'
                note = 'Selected original JSONL lines; complete %s-line Debug recording in the evidence ZIP.' % row['lines']
            else:
                note = 'Complete original console output; operator file is identical after removing SGR. The private Debug journal is also retained.'
            captured.append('<details%s><summary><b>%s</b><span>%s lines · exit %s</span></summary><p class="small">%s</p><pre>%s</pre></details>' %
                            (' open' if level == 'normal' and scenario == CASES[0] else '',level.capitalize(), row['lines'], proc.returncode,html.escape(note),ansi_html(console)))
        sections.append('<section id="%s"><h2>%s <span class="outcome">%s</span></h2>%s</section>' %
                        (scenario,html.escape(scenario.replace('-',' ').title()),html.escape(EXPECTED[scenario][1]),''.join(captured)))
    if before != runtime_binding(ROOT):
        raise ValueError('Runtime changed during preview capture')
    manifest = {**before,'version':version,'commit':commit,'python':platform.python_version(),
                'scope':'actual synthetic CLI, no hardware; human parity; private Debug equals Debug stdout',
                'status':'passed','cases':rows}
    receipt = directory/'manifest.json'; receipt.write_text(json.dumps(manifest,indent=2)+'\n')
    nav = ''.join('<a href="#%s">%s</a>' % (s,html.escape(s.replace('-',' '))) for s in CASES)
    document = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>DiskTest RC7 — Actual terminal review</title><style>
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;background:#12161b;color:#edf0f3;font:16px/1.5 system-ui,sans-serif}
main{max-width:1120px;margin:auto;padding:24px 18px 48px}h1{font-size:28px;margin:0 0 5px}h2{font-size:19px;margin:28px 0 10px}
p{margin:8px 0 14px;color:#b6c0ca}small,.small{font-size:13px;color:#a9b4be}.meta{font:12px/1.55 monospace;overflow-wrap:anywhere}
nav{display:flex;flex-wrap:wrap;gap:8px;margin:20px 0}nav a{color:#b2e0e3;text-decoration:none;background:#202a32;border:1px solid #36414a;border-radius:6px;padding:5px 10px}
.outcome{font-size:12px;vertical-align:middle;margin-left:8px;color:#b6c0ca}.legend{display:flex;flex-wrap:wrap;gap:12px;font-size:13px;padding:9px 0}
details{border:1px solid #36414a;border-radius:7px;background:#1b2027;margin:8px 0;overflow:hidden}
summary{cursor:pointer;padding:10px 13px;display:list-item;user-select:none}summary span{float:right;color:#a9b4be;font-size:12px;margin:4px 0 0 8px}
details .small{padding:0 13px;margin:0 0 8px}pre{white-space:pre;overflow:auto;margin:0;padding:16px;background:#0d1117;color:#e2e7ea;font:12.5px/1.48 ui-monospace,SFMono-Regular,Consolas,"Liberation Mono",monospace;tab-size:8}
.note{border-left:3px solid #77d6df;padding:6px 13px;margin:16px 0}.section-label{font-weight:700;color:#77d6df}
@media(max-width:520px){main{padding:17px 10px}h1{font-size:22px}pre{font-size:11px;padding:10px}summary span{float:none;display:block;margin-left:18px}}
</style><main><h1>DiskTest · RC7 terminal review</h1><p>Actual simulated runs. Select a level to expand the captured output; text is selectable and copyable. No images.</p>'''
    document += '<div class="meta">Version: %s<br>Commit: %s<br>Runtime SHA-256: %s</div>' % (html.escape(version),commit,before['runtime_tree_sha256'])
    document += '<div class="note">All %d comparisons passed: human screen/file parity and Debug screen/private journal parity. Optional Debug files retain their exact closed segment. None emits no routine unattended content (tested in the separate full matrix); Debug is machine JSONL, not a coloured human view.</div>' % len(rows)
    document += '<div class="legend"><span style="color:#77d6df;font-weight:bold">Section / activity</span><span style="color:#8c959e">Executed command</span><span style="color:#70cf94;font-weight:bold">Completed</span><span style="color:#f0c96b;font-weight:bold">Caution / material error</span><span style="color:#e06365;font-weight:bold">Danger / failure</span><span style="color:#ce95e9;font-weight:bold">Recovery</span></div><nav>'+nav+'</nav>'+''.join(sections)+'</main></html>'
    target.write_text(document,encoding='utf-8')
    if bundle:
        with zipfile.ZipFile(bundle,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
            archive.write(target,target.name)
            for path in sorted(directory.iterdir()):
                if path.is_file():
                    archive.write(path,'captures/'+path.name)
    print('%d/%d actual colour console/file captures match; %s' % (len(rows),len(rows),target))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--captures',required=True,type=Path)
    parser.add_argument('--html',required=True,type=Path)
    parser.add_argument('--bundle',type=Path)
    args=parser.parse_args()
    preview(args.captures.resolve(),args.html.resolve(),args.bundle.resolve() if args.bundle else None)
