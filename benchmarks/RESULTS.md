# Local benchmark results

Run on 27 December 2026 on an **Apple M3 Pro MacBook Pro (12 cores: 6 performance + 6 efficiency), 36 GB memory**, macOS 26.7.3, arm64. Blood 0.0.25; logs 0.1.0; Python 3.13.2; Apple jq 1.7.1; ripgrep 16.0.0. The laptop was not isolated from other applications.

Application commit: `76c384b3911328620b5daf4ac31d380158d0809b`. Binary SHA-256: `25f38f9c614b528142c250c96f827fd3bb458e26201c632ef5e2c5807ff613e3`. No application optimizations were made for this benchmark.

Five timed runs after one explicit warmup per case; median wall time, fresh process each run, warm filesystem cache, output to `/dev/null`. Reports were decoded and checked for exact equality before timing. The main suite contains 200 timed samples across 40 cases; the narrower jq baselines add 10 samples. See [methodology](README.md), [main raw samples](results/local.json), and [narrow baseline samples](results/narrow-baselines.json).

## One million lines

The file contains **1,000,000 lines, 144,434,595 bytes (137.74 MiB)** of synthetic JSONL. Every implementation scans the entire file and **retains/groups only the first 10,000 matches**. This is bounded log investigation, not aggregation over every matching message in the file. The measured commands emit full reports with original lines and source locations.

| Full-report workload | logs | Python recipe | jq recipe | logs throughput |
| --- | ---: | ---: | ---: | ---: |
| Scan + group | 0.517 s | 1.095 s | 9.515 s | 266.4 MiB/s |
| Search timeout + group | 0.541 s | 1.256 s | 8.630 s | 254.6 MiB/s |
| status >= 500 + group | 0.680 s | 1.126 s | 6.359 s | 202.5 MiB/s |

For the scan-and-group full report, logs was **2.12× faster than this Python recipe** and **18.40× faster than this jq recipe**. These ratios describe the measured programs and output contract; they are not language rankings or general claims about jq.

| Workload | logs min–max, 5 trials | logs peak RSS¹ | Python peak RSS¹ | jq peak RSS¹ |
| --- | ---: | ---: | ---: | ---: |
| Scan + group | 0.509–0.529 s | 16.3 MiB | 21.4 MiB | 24.3 MiB |
| Search timeout + group | 0.532–0.548 s | 16.3 MiB | 21.3 MiB | 24.1 MiB |
| status >= 500 + group | 0.677–0.684 s | 16.6 MiB | 21.6 MiB | 24.4 MiB |

¹ Median of each process’s peak resident set. This is measured process RSS, not just retained raw log bytes.

## Narrower tasks on the same million-line file

These commands do less work and are not equivalent full-report competitors. They show the cost of ordinary existing-tool searches and filters without the report recipe.

| Command/task | Median | Peak RSS¹ |
| --- | ---: | ---: |
| `rg -i -F -c timeout FILE` — raw text count | 0.052 s | 4.1 MiB |
| jq — emit JSON objects with case-insensitive timeout in message | 4.948 s | 2.7 MiB |
| jq — emit JSON objects with status >= 500 | 2.555 s | 2.4 MiB |

Ripgrep’s raw count was about **10.4× faster** than logs’ search-and-report workload. For text-only searching, ripgrep is the faster choice in this test. It does not parse fields, retain records for investigation, or group patterns. The narrower jq filters use ordinary parsed input, avoiding the full-report recipe’s need to preserve raw originals.

## Size scaling and distinct-message stress

| Dataset | Workload | logs | Python recipe | jq recipe | Retained/groups |
| --- | --- | ---: | ---: | ---: | ---: |
| 10,000 lines, 1.36 MiB | Scan + group | 0.018 s | 0.080 s | 0.548 s | 10,000/8 |
| 10,000 lines, 1.36 MiB | Search timeout + group | 0.011 s | 0.041 s | 0.123 s | 1,250/1 |
| 10,000 lines, 1.36 MiB | status >= 500 + group | 0.014 s | 0.046 s | 0.146 s | 2,500/2 |
| 100,000 lines, 13.68 MiB | Scan + group | 0.062 s | 0.176 s | 1.386 s | 10,000/8 |
| 100,000 lines, 13.68 MiB | Search timeout + group | 0.066 s | 0.193 s | 1.274 s | 10,000/1 |
| 100,000 lines, 13.68 MiB | status >= 500 + group | 0.081 s | 0.181 s | 1.075 s | 10,000/2 |
| 1,000,000 lines, 137.74 MiB | Scan + group | 0.517 s | 1.095 s | 9.515 s | 10,000/8 |
| 1,000,000 lines, 137.74 MiB | Search timeout + group | 0.541 s | 1.256 s | 8.630 s | 10,000/1 |
| 1,000,000 lines, 137.74 MiB | status >= 500 + group | 0.680 s | 1.126 s | 6.359 s | 10,000/2 |
| 100,000 lines, 14.35 MiB (unique tokens) | Scan + group | 0.066 s | 0.200 s | 1.444 s | 10,000/10,000 |
| 100,000 lines, 14.35 MiB (unique tokens) | Search timeout + group | 0.069 s | 0.212 s | 1.382 s | 10,000/10,000 |
| 100,000 lines, 14.35 MiB (unique tokens) | status >= 500 + group | 0.084 s | 0.203 s | 1.139 s | 10,000/10,000 |

The unique-token fixture produces 10,000 distinct retained groups. logs used roughly 20–21 MiB peak RSS in those cases. The regular fixture collapses to eight patterns (one for timeout-only and two for status >= 500), so the extra fixture checks that the result is not dependent only on a tiny group set.

## Interpretation

- logs processes this synthetic workload quickly and uses bounded retained state. Field filtering is slower than a full scan because the current implementation reparses JSON to evaluate the predicate. That is included in these numbers.
- Small files are influenced by startup and output generation: the full 10k-record report contains several MiB of JSON. At larger sizes the retention cap holds output size roughly fixed while all remaining input is still scanned.
- The benchmark is intentionally limited to valid, flat JSONL and these particular message distributions. It establishes a baseline for this app, not a claim about arbitrary production logs or other log-investigation products.
- Timing excludes terminal painting and human interaction. Cold disk reads, follow mode, malformed inputs, nesting, much larger retained limits, and other platforms are not measured.
- Every raw trial includes wall time, user/system CPU time, and peak RSS. Inputs have recorded SHA-256 checksums. See the methodology to reproduce the run.
