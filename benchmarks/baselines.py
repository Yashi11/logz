#!/usr/bin/env python3
"""Measure narrower jq filters so the full-report recipe is not the only comparison."""
import argparse
import json
from pathlib import Path
import random
import shutil
import subprocess

from run import measure, summarize

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--results', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
results = json.loads(args.results.read_text())
data = next(d for d in results['datasets'] if d['rows'] == 1000000 and not d['unique'])
path = data['path']
commands = {
    'jq-search-filter-only': [shutil.which('jq'), '-c', 'select(.message | test("timeout"; "i"))', path],
    'jq-numeric-filter-only': [shutil.which('jq'), '-c', 'select(.status >= 500)', path],
}
for name, command in commands.items():
    output = subprocess.check_output(command, timeout=180)
    lines = output.splitlines()
    expected = data['rows']//8 if 'search' in name else data['rows']//4
    assert len(lines) == expected
    for raw in lines:
        obj = json.loads(raw)
        assert ('timeout' in obj['message'].lower()) if 'search' in name else obj['status'] >= 500
    for _ in range(results['warmups']):
        measure(command)
    print(f'{name}: output count and filter verified', flush=True)
samples = {name: [] for name in commands}
rng = random.Random(271828)
for trial in range(results['runs']):
    order = list(commands)
    rng.shuffle(order)
    for name in order:
        sample = measure(commands[name])
        sample['trial'] = trial
        samples[name].append(sample)
cases = [dict(tool=name, command=commands[name], samples=values,
              **summarize(values, data['bytes'])) for name, values in samples.items()]
args.output.write_text(json.dumps(dict(dataset=data, runs=results['runs'],
                                      note='Narrower tasks: emit matching JSON objects, no original text retention, pattern grouping, or report.',
                                      cases=cases), indent=2)+'\n')
for case in cases:
    print(f'{case["tool"]}: {case["median_seconds"]:.4f}s, {case["median_peak_rss_mib"]:.1f} MiB RSS')
