#!/usr/bin/env python3
"""Reproducible synthetic costs; no real-device latency is measured here.

Optional --baseline FILE --baseline-config FILE add the original comparison.
All fake backend data and config files live in a temporary directory.
"""
import argparse
import datetime
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3] / "source/alsblk"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def data(count):
    return json.dumps({'blockdevices': [
        {'name': f'device{i:04d}', 'size': '931.5G', 'type': 'disk',
         'pttype': 'gpt', 'fstype': 'ext4', 'fsver': '1.0',
         'mountpoints': [f'/data/set-{i % 8}', '/archive/shared'],
         'fsuse%': '35%', 'fsavail': '580G', 'fssize': '900G', 'fsused': '320G',
         'label': '資料-e\u0301' if i % 16 == 15 else f'DATA-{i % 5}',
         'wwn': f'0x5000000000{i:06x}', 'model': 'Example Storage Model',
         'serial': f'SAMPLE-{i:012d}', 'tran': 'sata', 'hctl': f'0:0:{i}:0',
         'maj:min': f'8:{i}', 'rota': True, 'rm': False, 'ro': False,
         'phy-sec': 4096, 'log-sec': 512, 'min-io': 4096, 'opt-io': 0,
         'alignment': 0, 'disc-gran': '4K', 'disc-max': '2G',
         'disc-zero': False, 'zoned': 'none', 'state': 'running', 'hotplug': False}
        for i in range(count)]}, ensure_ascii=False)


def render(module, payload, original_config=None):
    settings, columns = module.parse_config(original_config or module.DEFAULT_CONFIG_TEXT)
    obj = (module.validate_snapshot(payload) if hasattr(module, 'validate_snapshot')
           else json.loads(payload))
    rows = module.flatten_tree(obj['blockdevices'], settings, columns)
    module.measure_columns(columns, rows)
    chosen, _, _ = module.select_columns(columns, 119, settings.padding)
    if hasattr(module, "table_lines"):
        return "".join(line + "\n" for line in module.table_lines(chosen, rows, settings.padding))
    # The archived pre-2.0 source used a printing-only helper.
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        module.output_table(chosen, rows, settings.padding)
    return output.getvalue()


def summary(samples):
    return {'median_ms': statistics.median(samples), 'min_ms': min(samples),
            'max_ms': max(samples), 'samples_ms': samples}


def compare(functions, samples=11, repeat=1):
    values = {name: [] for name in functions}
    for function in functions.values():
        for _ in range(2):
            function()
    items = list(functions.items())
    for i in range(samples):
        for name, function in (items if i % 2 == 0 else list(reversed(items))):
            start = time.perf_counter_ns()
            for _ in range(repeat):
                function()
            values[name].append((time.perf_counter_ns() - start) / 1e6 / repeat)
    return {name: summary(times) for name, times in values.items()}


def peak_bytes(function):
    tracemalloc.start()
    try:
        function()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--baseline-config', type=Path)
    parser.add_argument('--output', type=Path, default=Path("evidence/alsblk/performance.json"))
    args = parser.parse_args()
    if bool(args.baseline) != bool(args.baseline_config):
        parser.error('supply both baseline paths or neither')
    current = load(ROOT/'alsblk.py', 'benchmark_v2')
    original = load(args.baseline, 'benchmark_original') if args.baseline else None
    baseline_text = args.baseline_config.read_text(encoding="utf-8") if original else None
    result = {'scope': 'Synthetic renderer, config and fixture backend',
              'date': datetime.date.today().isoformat(), 'python': platform.python_version(),
              'platform': platform.platform(), 'samples': 11, 'warmups': 2,
              'width': 120, 'columns': 38, 'source_sha256':
              hashlib.sha256((ROOT/'alsblk.py').read_bytes()).hexdigest(),
              'baseline_sha256': hashlib.sha256(args.baseline.read_bytes()).hexdigest() if original else None,
              'renderer': []}
    for count in (16, 128, 1024):
        payload = data(count)
        methods = {'v2': lambda: render(current, payload)}
        if original:
            methods['original'] = lambda: render(original, payload, baseline_text)
        outputs = [f() for f in methods.values()]
        result['renderer'].append({'rows': count, 'identical_output': len(set(outputs)) == 1,
                                   'timings': compare(methods),
                                   'peak_python_bytes': {k: peak_bytes(f) for k, f in methods.items()}})
    with tempfile.TemporaryDirectory(prefix='lsblk-benchmark-') as temp:
        folder = Path(temp)
        config = folder/'config.conf'
        config.write_text(current.DEFAULT_CONFIG_TEXT)
        result['config'] = compare({
            'embedded_parse': lambda: current.parse_config(current.DEFAULT_CONFIG_TEXT),
            'file_read_and_parse': lambda: current.parse_config(config.read_text(encoding='utf-8'))},
            repeat=100)
        fixture = folder/'inventory.json'
        fixture.write_text(data(16))
        backend = folder/'mock-lsblk'
        backend.write_text('#!/bin/sh\nexec /bin/cat "$LSBLK_BENCH_FIXTURE"\n')
        backend.chmod(0o755)
        env = dict(os.environ, LSBLK_AUTO_REAL=str(backend), LSBLK_BENCH_FIXTURE=str(fixture),
                   XDG_CONFIG_HOME=str(folder/'empty-xdg'), COLUMNS='120')
        env.pop('ALSBLK_CONFIG', None)
        env.pop('ALSBLK_REAL', None)
        env.pop('LSBLK_AUTO_CONFIG', None)
        env.pop('LSBLK_AUTO_ACTIVE', None)

        def process(path, config_path=None, no_site=False):
            call_env = dict(env)
            if config_path:
                call_env['LSBLK_AUTO_CONFIG'] = str(config_path)
            command = [sys.executable] + (['-S'] if no_site else []) + [str(path)]
            run = subprocess.run(command, env=call_env, text=True, capture_output=True, timeout=5)
            if run.returncode:
                raise RuntimeError(run.stderr)
            return run.stdout

        methods = {'v2_embedded': lambda: process(ROOT/'alsblk.py'),
                   'v2_file': lambda: process(ROOT/'alsblk.py', config),
                   'v2_embedded_no_site': lambda: process(ROOT/'alsblk.py', no_site=True)}
        if original:
            if hasattr(original, 'DEFAULT_CONFIG_TEXT'):
                methods['original_embedded'] = lambda: process(args.baseline)
            methods['original_file'] = lambda: process(args.baseline, args.baseline_config)
            methods['original_file_no_site'] = lambda: process(args.baseline, args.baseline_config, True)
        outputs = [f() for f in methods.values()]
        result['mocked_process'] = {'rows': 16, 'identical_output': len(set(outputs)) == 1,
                                    'timings': compare(methods)}
    result['method'] = ('Renderer includes one config parse, JSON processing, normalization, '
        'measurement, selection and rendering. Config text is preloaded for both. '
        'Peak Python allocations use one separate traced run per renderer. '
        'Config measurement averages 100 calls per sample, warm local file cache. '
        'Mocked process includes Python startup plus a shell exec/cat fixture backend; '
        'it excludes actual lsblk/sysfs/udev/filesystem inventory and terminal painting. '
        'Separate -S cases skip Python site startup. No guarantee for another host.')
    if not result['mocked_process']['identical_output'] or any(not r['identical_output'] for r in result['renderer']):
        raise SystemExit('Renderer or fixture backend output changed')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({'renderer': [{**{k: r[k] for k in ('rows','identical_output')},
          'median_ms': {k:v['median_ms'] for k,v in r['timings'].items()}}
          for r in result['renderer']], 'config_median_ms': {k:v['median_ms'] for k,v in result['config'].items()},
          'process_median_ms': {k:v['median_ms'] for k,v in result['mocked_process']['timings'].items()}}, indent=2))


if __name__ == '__main__':
    main()
