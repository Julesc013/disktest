#!/usr/bin/env python3
"""Measure fixed synthetic Normal projections; never runs a physical drive."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

CASES = ('sata-hdd', 'hpe-hdd', 'read-resume', 'write-local-fault', 'write-growing-fault',
         'medium-error', 'crc-error', 'emc-520', 'missing-host-tools', 'diagnostic-command-gap',
         'nvme-ssd', 'nvme-worn', 'scsi-history')
ARGS = ('--yes', '--job-checked', '--allow-destructive', '--no-log',
        '--accept-optional-smart-gap', '--color', 'never', '--progress', 'plain', '--output', 'normal')


def metrics(text):
    cleaned = []
    for line in text.splitlines():
        line = re.sub(r'^\[\d{2}:\d{2}:\d{2}\]\s*', '', line).strip()
        if line.startswith('$ ') or re.search(r'\b\d+(?:\.\d+)?%.*(?:ETA|MiB/s|GiB/s|MB/s|remaining|confirmed)', line):
            continue
        if line.strip('-='):
            cleaned.append(line)
    summary = text.split('\nCompleted work\n', 1)[-1] if '\nCompleted work\n' in text else ''
    stages = re.findall(r'^\s*COMPLETE — (.+?) \([\d.]+s\)\s*$', summary, re.M)
    why = re.search(r'^\s*Why:\s*(.*?)\s*$', summary, re.M)
    primary_dupes = 0
    if why:
        primary = why.group(1)
        primary_dupes = sum(1 for line in summary.splitlines() if any(
            label + ': ' + primary in line for label in ('Failure', 'Review', 'Limitation'))) * len(primary.split())
    return {'prose_words': sum(len(x.split()) for x in cleaned), 'summary_words': len(summary.split()),
            # These are narrow, deterministic classes of duplicate prose, not
            # a semantic assessment or the count of every redundant word.
            'complete_replay_words': sum(len(x.split()) for x in stages),
            'primary_duplicate_words': primary_dupes,
            'unchanged_zero_value_words': len(re.findall(r': 0 → 0\s*$', summary, re.M)) * 3}


def measure(root):
    outcomes = {}
    for scenario in CASES:
        with tempfile.TemporaryDirectory(prefix='disktest-normal-synthetic-') as state:
            argv = [sys.executable, '-B', str(root / 'disktest.py'), '--simulate', scenario, *ARGS]
            process = subprocess.run(argv, cwd=root, env=dict(os.environ, XDG_STATE_HOME=state),
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
            text = process.stdout.decode('utf-8', 'strict')
            if 'SIMULATION' not in text or '\nResult\n' not in text or 'Traceback' in text:
                raise RuntimeError('Missing complete synthetic result for ' + scenario)
            outcomes[scenario] = {'exit': process.returncode, **metrics(text)}
    return outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    print(json.dumps(measure(args.root.resolve()), indent=2))


if __name__ == '__main__':
    main()
