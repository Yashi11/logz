#!/usr/bin/env python3
"""Generate synthetic logs, validate equivalence, run interleaved warm-cache trials.

No shell command interpolation, external Python dependencies, or privileged probes.
On macOS ru_maxrss is bytes; on Linux it is KiB. Each sample uses wait4 so memory
is the peak of that child, not the cumulative high-water mark of earlier children.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import shutil
import statistics
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MODES = ('all', 'search', 'where')
LIMIT = 10000


def generate(path, rows, unique=False):
    statuses = (200, 200, 200, 200, 404, 429, 500, 503)
    messages = ('Request completed', 'Cache hit', 'Session refreshed', 'Job completed',
                'Resource missing', 'Rate limit exceeded', 'Database connection refused', 'Upstream timeout')
    digest = hashlib.sha256()
    with path.open('wb') as stream:
        for index in range(rows):
            status = statuses[index % 8]
            # Letters are preserved by numeric normalization: high-cardinality stress case.
            token = ''
            number = index
            if unique:
                for _ in range(6):
                    token += chr(97 + number % 26)
                    number //= 26
                token = ' ' + token
            obj = dict(timestamp=f'2026-12-27T10:{index//60%60:02}:{index%60:02}Z',
                       level='error' if status >= 500 else ('warn' if status >= 400 else 'info'),
                       service=('api', 'worker', 'cache')[index % 3], status=status,
                       message=f'{messages[index % 8]}{token} for request {index} after {index % 9000 + 10}ms')
            data = (json.dumps(obj, separators=(',', ':'))+'\n').encode()
            stream.write(data)
            digest.update(data)
    return dict(rows=rows, bytes=path.stat().st_size, sha256=digest.hexdigest(), path=str(path), unique=unique)


def version(command):
    p = subprocess.run(command, capture_output=True, text=True)
    return (p.stdout or p.stderr).strip().splitlines()[0]


def measure(command):
    with open(os.devnull, 'wb') as sink, tempfile_stderr() as errors:
        start = time.perf_counter()
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=sink, stderr=errors)
        try:
            _, status, usage = os.wait4(process.pid, 0)
        except BaseException:
            process.kill()
            process.wait()
            raise
        elapsed = time.perf_counter() - start
        process.returncode = os.waitstatus_to_exitcode(status)
        if process.returncode:
            errors.seek(0)
            raise RuntimeError((command, process.returncode, errors.read().decode(errors='replace')))
    divisor = 1048576 if sys.platform == 'darwin' else 1024
    return dict(seconds=elapsed, peak_rss_mib=usage.ru_maxrss/divisor,
                user_seconds=usage.ru_utime, system_seconds=usage.ru_stime)


def tempfile_stderr():
    import tempfile
    return tempfile.TemporaryFile()


def commands(binary, path, mode):
    command = [str(binary), str(path), '--limit', str(LIMIT), '--json']
    if mode == 'search':
        command += ['--search', 'timeout']
    if mode == 'where':
        command += ['--where', 'status >= 500']
    return {
        'logs': command,
        'python': [sys.executable, str(HERE/'reference.py'), str(path), mode, str(LIMIT)],
        'jq': [shutil.which('jq'), '-Rnc', '--arg', 'mode', mode, '--arg', 'source', str(path),
               '--argjson', 'limit', str(LIMIT), '-f', str(HERE/'report.jq'), str(path)],
    }


def validate(command_set):
    outputs = {}
    for name, command in command_set.items():
        p = subprocess.run(command, capture_output=True, timeout=180)
        if p.returncode:
            raise RuntimeError((name, p.returncode, p.stderr.decode(errors='replace')))
        outputs[name] = json.loads(p.stdout)
    expected = outputs['python']
    for name, actual in outputs.items():
        if actual != expected:
            different = [key for key in expected if expected[key] != actual.get(key)]
            raise AssertionError(f'{name} differs from Python reference in {different}')
    return dict(lines=expected['lines'], matched=expected['matched'],
                retained=len(expected['records']), groups=len(expected['groups']),
                dropped=expected['dropped'], exact_report_equality=True)


def summarize(samples, size):
    times = [sample['seconds'] for sample in samples]
    median = statistics.median(times)
    return dict(median_seconds=median, min_seconds=min(times), max_seconds=max(times),
                stdev_seconds=statistics.stdev(times) if len(times) > 1 else 0,
                throughput_mib_s=size/1048576/median,
                median_peak_rss_mib=statistics.median(s['peak_rss_mib'] for s in samples))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, default=ROOT/'build/logs')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--rows', type=int, nargs='+', default=[10000, 100000, 1000000])
    parser.add_argument('--runs', type=int, default=5)
    parser.add_argument('--warmups', type=int, default=1)
    parser.add_argument('--high-cardinality', action='store_true')
    args = parser.parse_args()
    if args.runs < 3 or args.warmups < 1 or any(n < 8 for n in args.rows):
        parser.error('use at least 3 trials, 1 warmup, and 8 rows')
    for tool in ('jq', 'rg'):
        if not shutil.which(tool):
            parser.error(f'{tool} is required on PATH')
    args.output = args.output.resolve()
    args.data_dir = args.data_dir.resolve()
    args.binary = args.binary.resolve()
    args.data_dir.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result = dict(started_utc=datetime.now(timezone.utc).isoformat(),
                  platform=platform.platform(), architecture=platform.machine(),
                  python=platform.python_version(), jq=version(['jq', '--version']),
                  rg=version(['rg', '--version']), logs=version([str(args.binary), '--version']),
                  binary_sha256=hashlib.sha256(args.binary.read_bytes()).hexdigest(),
                  git_commit=version(['git', '-C', str(ROOT), 'rev-parse', 'HEAD']),
                  runs=args.runs, warmups=args.warmups, retained_limit=LIMIT,
                  methodology='Single-process sequential trials, warmed filesystem cache, output to /dev/null. Exact full JSON report equality checked before timing. Trial order shuffled with seed 271828. End-to-end process startup included. RSS from per-child wait4.',
                  datasets=[], cases=[])
    rng = random.Random(271828)
    specs = [(rows, False) for rows in args.rows]
    if args.high_cardinality:
        specs.append((100000, True))

    def save():
        args.output.write_text(json.dumps(result, indent=2)+'\n')

    for rows, unique in specs:
        name = f'{rows}' + ('-unique' if unique else '')
        path = args.data_dir/f'{name}.jsonl'
        dataset = generate(path, rows, unique)
        dataset['name'] = name
        result['datasets'].append(dataset)
        print(f'Dataset {name}: {dataset["bytes"]/1048576:.2f} MiB', flush=True)
        for mode in MODES:
            command_set = commands(args.binary, path, mode)
            verified = validate(command_set)
            print(f'  {mode}: exact report equality verified; {verified}', flush=True)
            for _ in range(args.warmups):
                for command in command_set.values():
                    measure(command)
            samples = {name: [] for name in command_set}
            for trial in range(args.runs):
                order = list(command_set)
                rng.shuffle(order)
                for tool in order:
                    sample = measure(command_set[tool])
                    sample.update(trial=trial, order=order.index(tool))
                    samples[tool].append(sample)
            for tool, values in samples.items():
                case = dict(dataset=name, mode=mode, tool=tool, command=command_set[tool],
                            verification=verified, samples=values, **summarize(values, dataset['bytes']))
                result['cases'].append(case)
                print(f'    {tool}: {case["median_seconds"]:.4f}s, {case["throughput_mib_s"]:.1f} MiB/s, {case["median_peak_rss_mib"]:.1f} MiB RSS', flush=True)
            save()
        # rg is a raw substring-search reference only: no JSON parsing, originals,
        # grouping, or report generation. Verify count but don't call it equivalent.
        command = [shutil.which('rg'), '--no-config', '-i', '-F', '-c', 'timeout', str(path)]
        actual_count = int(subprocess.check_output(command))
        assert actual_count == rows//8
        for _ in range(args.warmups):
            measure(command)
        samples = [measure(command) for _ in range(args.runs)]
        result['cases'].append(dict(dataset=name, mode='raw-search-only', tool='rg', command=command,
                                    samples=samples, **summarize(samples, dataset['bytes'])))
        print(f'  rg raw search only: {statistics.median(s["seconds"] for s in samples):.4f}s', flush=True)
        save()
    result['finished_utc'] = datetime.now(timezone.utc).isoformat()
    save()


if __name__ == '__main__':
    main()
