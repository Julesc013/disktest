#!/usr/bin/env python3
"""Actual 0.7 CLI/PT Y captures and exact 80-column x 50-row terminal previews.

Every CLI case includes --simulate: no live hardware command is authorized.
Optional --native adds Runner captures on disposable regular files (8 MiB).
Pillow is development-only. Runtime disktest.py remains standard-library only.
Rendered cells come exclusively from recorded PTY bytes, never invented output.
"""
import argparse
import codecs
import errno
import fcntl
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import pty
import re
import select
import shlex
import struct
import subprocess
import sys
import termios
import textwrap
import time
import unittest

import generate_mock_buffers as old_gallery
from generate_previews_06 import TerminalCells, replay, BACKGROUND, FOREGROUND, FONT_ROOT, COLORS, BRIGHT

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'disktest.py'
DEST = ROOT / 'previews_07'
ANSI = re.compile(r'\x1b\[[?0-9;]*[A-Za-z]')
BASE_PROMPT_PATTERN = old_gallery.PROMPT_LABEL.pattern
ROWS = 50
TEXT_ONLY = False  # Historical callers may still inspect the original PNG fixture path.

CASES = {
    'wizard': ('sata-hdd', True, (), 80, 'xterm-256color'),
    'hdd': ('sata-hdd', False, (), 80, 'xterm-256color'),
    'ssd': ('sata-ssd', False, (), 80, 'xterm-256color'),
    'nvme': ('nvme-ssd', False, (), 80, 'xterm-256color'),
    'sas_pi2': ('sas-4kn-pi2', False, (), 80, 'xterm-256color'),
    'hp': ('hpe-hdd', False, (), 80, 'xterm-256color'),
    'emc_520': ('emc-520', False, (), 80, 'xterm-256color'),
    'sun': ('sun-disk', False, (), 80, 'xterm-256color'),
    'native_8k_route': ('scsi-8k-native', False, (), 80, 'xterm-256color'),
    'nvme_8k': ('nvme-8k', False, (), 80, 'xterm-256color'),
    'async_fallback': ('async-fallback', False, (), 80, 'xterm-256color'),
    'media_failure': ('medium-error', False, (), 80, 'xterm-256color'),
    'baseline_pending': ('ata-pending', False, (), 80, 'xterm-256color'),
    'baseline_worn': ('nvme-worn', False, (), 80, 'xterm-256color'),
    'connection_issue': ('crc-error', False, (), 80, 'xterm-256color'),
    'persistence_issue': ('flush-error', False, (), 80, 'xterm-256color'),
    'skipped_required': ('sata-hdd', False, ('--set-step', 'zero=off'), 80, 'xterm-256color'),
    'unsupported_selftest': ('unsupported-selftest', False, (), 80, 'xterm-256color'),
    'dumb_40': ('sata-ssd', False, (), 40, 'dumb'),
    'wide_120': ('sata-ssd', False, (), 120, 'xterm-256color'),
    'resize': ('sata-hdd', True, (), 80, 'xterm-256color'),
}


def load_runtime():
    if SCRIPT == ROOT / 'disktest.py':
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
            sys.path.insert(0, str(ROOT / "source"))
        import runtime_fixture
        return runtime_fixture
    spec = importlib.util.spec_from_file_location('preview_disktest07', str(SCRIPT))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def png_view(screen, title, caption, theme='dark'):
    from PIL import Image, ImageColor, ImageDraw, ImageFont
    if theme not in ('dark', 'light'):
        raise ValueError('Unknown preview terminal palette: ' + theme)
    palette = {}
    if theme == 'light':
        # DiskTest emits ANSI palette roles. This explicit terminal palette
        # changes rendering only; every cell still comes from the same PTY.
        values = ('#20252b', '#b3192d', '#1d6425', '#8a5700', '#1557a0', '#824098', '#006d78', '#59636e')
        bright = ('#5a6470', '#a80f25', '#1a5b20', '#805000', '#134d94', '#74318b', '#00636b', '#111820')
        palette.update(zip(COLORS, values))
        palette.update(zip(BRIGHT, bright))
        palette.update({BACKGROUND: '#f7f9fc', FOREGROUND: '#202731'})
    background = palette.get(BACKGROUND, BACKGROUND)
    regular = ImageFont.truetype(str(FONT_ROOT / 'DejaVuSansMono.ttf'), 15)
    bold = ImageFont.truetype(str(FONT_ROOT / 'DejaVuSansMono-Bold.ttf'), 15)
    cell_width, cell_height, margin, header = int(math.ceil(regular.getlength('M'))), 20, 12, 52
    canvas = Image.new('RGB', (screen.columns * cell_width + 2 * margin,
                              screen.rows * cell_height + header + 2 * margin), background)
    draw = ImageDraw.Draw(canvas)
    draw.text((margin, 8), caption, fill='#00636b' if theme == 'light' else '#8ae1e8', font=bold)
    draw.text((margin, 29), title, fill='#59636e' if theme == 'light' else '#a7b3c2', font=regular)
    draw.line((margin, header - 3, canvas.width - margin, header - 3), fill='#354353')
    rows = screen.lines[-screen.rows:]
    for row_index, row in enumerate(rows):
        y = margin + header + row_index * cell_height
        for column, (char, fg, bg, heavy, dim) in enumerate(row[:screen.columns]):
            x = margin + column * cell_width
            fg, bg = palette.get(fg, fg), palette.get(bg, bg)
            if bg != background:
                draw.rectangle((x, y, x + cell_width, y + cell_height), fill=bg)
            if dim:
                f, b = ImageColor.getrgb(fg), ImageColor.getrgb(bg)
                fg = tuple(round(a * .72 + c * .28) for a, c in zip(f, b))
            if char:
                draw.text((x, y), char, fill=fg, font=bold if heavy else regular)
    return canvas


def save_frame(name, raw, end, columns, events, title, native=False, theme='dark'):
    screen = replay(raw, columns, ROWS, events, end=end)
    visible = screen.lines[-screen.rows:]
    text = [''.join(cell[0] for cell in row[:screen.columns]) for row in visible]
    text += [''] * (ROWS - len(text))
    viewport = DEST / (name + '.viewport.txt')
    viewport.write_text('\n'.join(text) + '\n', encoding='utf-8')
    details = {'file': viewport.name, 'columns': screen.columns, 'rows': ROWS,
            'source_end_byte': end, 'source_sha256': hashlib.sha256(raw).hexdigest(),
            'viewport_sha256': hashlib.sha256(('\n'.join(text)+'\n').encode()).hexdigest(),
            'title': title, 'native_regular_file': native, 'terminal_palette': theme}
    if not TEXT_ONLY:
        caption = 'ACTUAL PTY / NATIVE REGULAR-FILE FIXTURE' if native else 'ACTUAL PROGRAM / SYNTHETIC HARDWARE'
        picture = png_view(screen, title + ' / ' + theme + ' palette', caption, theme=theme)
        path = DEST / (name + '.png')
        picture.save(path, 'PNG', optimize=True)
        details.update(file=path.name, pixel_width=picture.width, pixel_height=picture.height)
    return details


class WizardAnswers:
    def __init__(self, edit=True):
        self.approvals = self.steps = self.settings = 0
        self.edit = edit

    def __call__(self, prompt):
        if prompt.startswith('Quit this run'):
            return 'yes'
        if prompt.startswith('Does this model'):
            return 'yes'
        if prompt.startswith(('Device (', 'Brand/OEM')):
            return ''
        if prompt.startswith(('Save a log', 'Save diagnostic')):
            return 'no'
        if prompt.startswith('Are all these work-order'):
            return 'yes'
        if prompt.startswith(('Start this procedure', 'Collect the diagnostic')):
            self.approvals += 1
            if self.edit:
                return {1:'edit',2:'settings',3:'commands'}.get(self.approvals, 'yes')
            return 'yes'
        if prompt.startswith('Step number, or done'):
            self.steps += 1
            return '2' if self.steps == 1 else 'done'
        if prompt.startswith('short selection'):
            return 'auto'
        if prompt.startswith('Parameter to adjust'):
            return 'selftest_timeout'
        if prompt.startswith(('Self-test wait', 'Self-test timeout')):
            return 'auto'
        if prompt.startswith('Setting'):
            self.settings += 1
            return '11' if self.settings == 1 else '0'
        if prompt.startswith('Display detail'):
            return 'normal'
        if prompt.startswith('After '):
            return ''
        raise RuntimeError('Unexpected actual wizard question: '+prompt)


def launch_pty(args, slave, env):
    # The slave was opened before the child session existed. Explicitly acquire
    # it as the controlling terminal so the line discipline delivers real
    # Ctrl+C/SIGINT instead of merely echoing ^C into an unowned PTY.
    return subprocess.Popen(args, stdin=slave, stdout=slave, stderr=slave,
        cwd=str(ROOT), env=env, close_fds=True, start_new_session=True,
        preexec_fn=lambda: fcntl.ioctl(slave, termios.TIOCSCTTY, 0))


def capture_case(name, case, runtime):
    scenario, interactive, extra, columns, term = case
    args = [sys.executable, str(SCRIPT), '--simulate', scenario, '--color', 'auto', '--progress', 'auto']
    args += ['--interactive'] if interactive else ['--yes','--allow-destructive','--job-checked','--no-log']
    args += list(extra)
    if '--simulate' not in args:
        raise RuntimeError('Preview capture refuses a live invocation')
    # Extend the proven prompt matcher with the current operation parameter labels.
    labels = [BASE_PROMPT_PATTERN, re.escape('Step number, or done'),
              re.escape('Parameter to adjust, or done'), r'[a-z]+ selection', re.escape('Display detail')]
    labels += [re.escape(value[0]) for value in runtime.PARAMETERS.values()]
    old_gallery.PROMPT_LABEL = re.compile('|'.join(labels))
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', ROWS, columns, 0, 0))
    env = dict(os.environ, XDG_STATE_HOME=str(DEST / "state"), TERM=term,COLUMNS=str(columns),LINES=str(ROWS),PYTHONIOENCODING='utf-8')
    env.pop('NO_COLOR',None)
    process = launch_pty(args, slave, env)
    os.close(slave)
    raw = bytearray()
    prompts, frames, events = [], [], []
    answer = WizardAnswers(edit=name=='wizard')
    last_handled = -1
    responded_generation = -1
    deadline = time.monotonic()+45
    try:
        while True:
            if time.monotonic()>deadline:
                raise RuntimeError('Actual preview timed out: %s\n%s' % (name,bytes(raw)[-12000:].decode('utf-8','replace')))
            ready,_,_=select.select([master],[],[],.1)
            if ready:
                try: data=os.read(master,65536)
                except OSError as exc:
                    if exc.errno==errno.EIO:data=b''
                    else:raise
                if not data:break
                raw.extend(data)
            if interactive and len(raw)!=last_handled:
                # Keyboard questions may redraw more than once while restoring
                # focus. Bracketed-paste activation marks the actual question
                # lifetime; do not submit a second scripted answer to a redraw.
                generation = raw.rfind(b'\x1b[?2004h')
                if raw.rfind(b'\x1b[?2004l') > generation:
                    generation = -1
                if generation >= 0 and generation == responded_generation:
                    continue
                prompt = old_gallery.displayed_prompt(raw.decode('utf-8','backslashreplace'))
                if prompt:
                    response=answer(prompt)
                    prompts.append({'prompt':prompt,'answer':response,'byte_offset':len(raw)})
                    if len(prompts)>90:raise RuntimeError('Wizard prompt loop')
                    if prompt.startswith('Does this model'):frames.append(('identity',len(raw),'Identity confirmation'))
                    elif prompt.startswith('Start this procedure') and answer.approvals==1:frames.append(('plan',len(raw),'Automatically derived plan / default no'))
                    elif prompt.startswith('Step number') and answer.steps==1:frames.append(('edit',len(raw),'Individual step selection and restrictions'))
                    elif prompt.startswith('short selection'):frames.append(('step_options',len(raw),'Step selection / typed parameters'))
                    elif prompt.startswith('Setting') and answer.settings==1:frames.append(('settings',len(raw),'Optional settings'))
                    elif prompt.startswith('Display detail'):frames.append(('display_settings',len(raw),'Independent display verbosity'))
                    elif prompt.startswith('Start this procedure') and answer.approvals==4:frames.append(('commands',len(raw),'Exact command preview before approval'))
                    if name=='resize' and len(events)<2:
                        width = 40 if len(events)==0 else 120
                        fcntl.ioctl(master,termios.TIOCSWINSZ,struct.pack('HHHH',ROWS,width,0,0))
                        events.append({'kind':'resize','byte_offset':len(raw),'columns':width,'rows':ROWS,'trigger':prompt})
                    last_handled=len(raw)
                    responded_generation = generation
                    # ESC is a complete semantic Back/stay event. Do not add
                    # Enter, which would belong to a later input generation.
                    keys = response if response in ('\x03', '\x04', '\x1b') or response.endswith(('\r', '\n')) else response + '\n'
                    os.write(master, keys.encode())
        code=process.wait(timeout=5)
    finally:
        os.close(master)
        if process.poll() is None:
            process.kill();process.wait(timeout=5)
    raw=bytes(raw)
    plain=old_gallery.printable_terminal(raw.decode('utf-8','backslashreplace'))
    if 'Traceback' in plain or not ('FINAL CONCLUSION' in plain or
            '\nResult\n' in plain and 'Why:' in plain and 'Next:' in plain):
        raise RuntimeError('Actual case did not produce a conclusion: %s exit%s\n%s' % (name,code,plain[-10000:]))
    if term=='dumb' and b'\x1b' in raw:raise RuntimeError('Dumb terminal received escape sequences')
    (DEST/(name+'.ansi.txt')).write_bytes(raw)
    heading=('ACTUAL EXECUTABLE OUTPUT / SYNTHETIC HARDWARE\n'
             'No live disk command was executed. Native device replies are deterministic fixtures.\n'
             'The procedure, decisions, UI and verdict below were produced by disktest.py.\n'
             'Command: '+shlex.join(args)+'\n\n')
    (DEST/(name+'.txt')).write_text(heading+plain+'\nPROCESS EXIT STATUS: '+str(code)+'\n',encoding='utf-8')
    frames.append(('conclusion',len(raw),'Conclusion / next action'))
    progress=list(re.finditer(rb'\r\x1b\[K[^\r\n]*',raw))
    if progress:
        midpoint=progress[len(progress)//2]
        frames.append(('running',midpoint.end(),'Live in-place progress from executable'))
    # The recovery viewport ends at the completed retry, not at the earlier
    # plan's generic "Available alternative" description.
    for label,marker in (('selftest',b'Self-test completed'),('metadata',b'e2fsck'),('native_result',b'records out'),('recovery',b'Exact direct-read coverage')):
        offset=raw.lower().find(marker.lower())
        if offset>=0:
            end=raw.find(b'\n',offset+len(marker))
            if end>=0:frames.append((label,end+1,label.replace('_',' ').title()))
    images=[]
    focus = {
        'wizard': {'identity','plan','edit','step_options','settings','commands'},
        'hdd': {'selftest','metadata','running','native_result','conclusion'},
        'ssd': {'running','conclusion'},
        'async_fallback': {'recovery','conclusion'},
    }
    singles = {'nvme_8k','sas_pi2','hp','native_8k_route','media_failure','connection_issue',
               'persistence_issue','skipped_required','emc_520','dumb_40','resize'}
    selected = focus.get(name, {'conclusion'} if name in singles else set())
    for suffix,end,title in frames:
        if suffix in selected:
            images.append(save_frame(name+'_'+suffix,raw,end,columns,events,name+' / '+title))
    return {'name':name,'scenario':scenario,'command':args,'exit_status':code,'bytes':len(raw),
            'columns':columns,'rows':ROWS,'term':term,'prompts':prompts,'resize_events':events,'images':images,
            'stdout_sha256':hashlib.sha256(raw).hexdigest()}


def capture_native():
    from test_runner_07 import PtySession
    receipts=[]
    test=unittest.TestCase()
    for kind in ('dd','fio_stream'):
        session=PtySession(test,native=kind,timeout=15,color='always')
        try:
            session.ready()
            if kind=='fio_stream':session.wait('ETA')
            else:
                end=time.monotonic()+3
                while session.target.stat().st_size<65536 and time.monotonic()<end:session.drain(.03)
                test.assertGreaterEqual(session.target.stat().st_size,65536)
            session.interrupt();session.wait('Worker state: paused');session.drain(.15)
            paused=session.buffer
            session.answer('r');result=session.result()
            test.assertEqual(result['returncode'],0);test.assertFalse(result['interrupted'])
            name='native_'+kind
            raw=session.buffer
            (DEST/(name+'.ansi.txt')).write_bytes(raw)
            (DEST/(name+'.txt')).write_text('ACTUAL NATIVE TOOL / DISPOSABLE 8 MiB REGULAR FILE\nNo disk device was accessed. Fixture pacing/dependencies are controlled by a temporary wrapper.\n\n'+old_gallery.printable_terminal(raw.decode('utf-8','replace')),encoding='utf-8')
            (DEST/(name+'.result.json')).write_text(json.dumps(result,indent=2),encoding='utf-8')
            images=[save_frame(name+'_paused',raw,len(paused),80,(),kind+' / Ctrl+C menu, same worker retained',native=True)]
            receipts.append({'name':name,'bytes':len(raw),'native_regular_file':True,'images':images,'result_file':name+'.result.json'})
        finally:session.close()
    return receipts


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',choices=tuple(CASES),action='append',help='Capture selected cases; default all')
    parser.add_argument('--native',action='store_true',help='Also capture real dd/fio on disposable regular files')
    parser.add_argument('--allow-changing-source',action='store_true',help='Development only; record source changes without release-ready claim')
    opts=parser.parse_args()
    DEST.mkdir(parents=True,exist_ok=True)
    before=hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    runtime=load_runtime()
    receipts=[]
    for name in opts.case or CASES:
        # Remove only artifacts this generator owns for the selected case.
        for pattern in (name+'_*.png', name+'_*.viewport.txt'):
            for path in DEST.glob(pattern):
                path.unlink()
        receipt=capture_case(name,CASES[name],runtime);receipts.append(receipt)
        print('%s: actual exit %s, %s bytes, %s images' % (name,receipt['exit_status'],receipt['bytes'],len(receipt['images'])),flush=True)
    if opts.native:receipts+=capture_native()
    after=hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    manifest={'source_sha256_before':before,'source_sha256_after':after,'source_unchanged':before==after,
              'program_version':runtime.VERSION,'python':sys.version,'capture_kind':'actual PTY',
              'primary_terminal':{'columns':80,'rows':50},'created_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
              'cases':receipts}
    (DEST/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    lines=['# Disktest 0.7 — actual output previews','',
           'These images replay real PTY bytes emitted by the executable. The main cases use synthetic hardware; the optional native cases use disposable regular files. They are not photographs of physical drives.',
           '', 'The terminal grid is 80 columns by 50 rows unless the filename marks another width. Colors are captured from the program. The short caption outside the grid identifies the fixture. Each full printable buffer and raw ANSI stream is retained alongside its images.',
           '', 'Source SHA-256: `'+after+'`.',
           '', 'Resize changes affect subsequent output; historical reflow is not emulated. Unknown terminal controls are rejected. No terminal body text is invented by the renderer.', '']
    for r in receipts:
        lines += ['## '+r['name'],'']
        if 'exit_status' in r:lines+=['Actual process exit: `%s`.' % r['exit_status'],'']
        lines+=['[Full printable output]('+r['name']+'.txt) · [Raw PTY]('+r['name']+'.ansi.txt)','']
        for img in r['images']:lines+=['!['+img['title']+']('+img['file']+')','']
    (DEST/'README.md').write_text('\n'.join(lines),encoding='utf-8')
    if before!=after and not opts.allow_changing_source:raise RuntimeError('Source changed during captures; regenerate after freeze')
    print('Capture manifest saved; source unchanged:',before==after)


if __name__=='__main__':main()
