# Benchmark methodology

These benchmarks compare **the logs application and specific equivalent recipes**, not the intrinsic performance of programming languages. The Python and jq programs implement the generated fixture schema; they do not offer logs' malformed input handling, general aliases, interactive browser, or line-size limits.

## Reproduce

Requires a release `build/logs`, Python 3.11+, jq and ripgrep. No pip packages are required. Run from the repository root:

```sh
python3 benchmarks/run.py \
  --data-dir /tmp/blood-logs-benchmark-data \
  --output benchmarks/results/local.json \
  --runs 5 --high-cardinality
python3 benchmarks/baselines.py \
  --results benchmarks/results/local.json \
  --output benchmarks/results/narrow-baselines.json
```

Generated data stays outside the repo. To do a quick harness check, use `--rows 10000 --runs 3` and omit `--high-cardinality`; the narrower-baselines script needs the million-row dataset from the full run. Generation is deterministic; byte sizes and SHA-256 checksums appear in the results.

## Main comparison

All three implementations scan **the entire input**, retain the **first 10,000 matching originals**, group digit-normalized messages by severity, sort groups by count then first occurrence, and emit the full JSON report. Input parsing, process startup, filtering, grouping, serialization, and writes to `/dev/null` are timed. Before measuring each case, the harness decodes all three reports and asserts exact equality, including every retained original, physical line number, counter, and group.

| Scenario | Selection |
| --- | --- |
| `all` | All input lines |
| `search` | ASCII case-insensitive `timeout` search across the original line |
| `where` | JSON numeric `status >= 500` |

The JSONL fixture has eight message templates, three services, fixed-length timestamps, request IDs and durations. Half the status codes are 200; 25% are 4xx and 25% 5xx. Timeout messages are 12.5% of input. The extra high-cardinality fixture adds distinct alphabetic tokens, so grouping cannot collapse all messages into eight patterns. Inputs are valid UTF-8, flat JSON objects with explicit severity. They do not exercise malformed lines, nested objects, large individual records, compression, or live input.

**Retention affects interpretation:** the tool still counts matches after reaching the cap, but groups and originals cover at most 10,000 records. The recipes apply the same cap. Larger input sizes measure additional scanning/filtering against roughly fixed retained state, not a full-dataset aggregation. `dropped` counts are explicit in results. Normal JSON output can be several MiB even when the input is small.

The jq recipe uses raw-line input plus `fromjson` to preserve exact originals; its cost includes jq's string/regex/report operations. It is not a claim that the recipe is the fastest possible jq program. The Python recipe uses Python's standard JSON parser and `re.sub` with a dictionary for groups. Neither is intentionally slowed to mimic Blood's internal algorithm. Blood currently reparses a record when evaluating a field predicate; that overhead remains included.

## Narrower baselines

- `rg -i -F -c timeout FILE` counts raw text matches without JSON parsing, retention, grouping, or JSON report generation. Its count is checked against the fixture. It is **not functionally equivalent** to the main benchmark.
- The separate jq baselines emit filtered JSON objects using ordinary parsed JSON input. They do no grouping, original-text retention, or full report construction. Selection counts and all emitted objects' predicates are checked outside timing. These show why a full-report recipe should not be described as jq's general speed.

## Measurement

- One untimed warmup per case, followed by five timed trials. Validation also warms the input cache. These are **warm filesystem-cache, fresh-process** results; no disk-cache flushing or privileged commands.
- Single benchmark process; child runs never overlap. Main tool order is shuffled each trial with a fixed seed. Narrower baselines are run afterward and are not interleaved with the main suite.
- Wall time uses Python's monotonic `perf_counter`. Peak resident memory and CPU time come from **each child** via `os.wait4`, avoiding cumulative child-memory high-water marks. Darwin reports RSS in bytes; Linux reports KiB.
- Results include median, range, sample standard deviation, throughput in **MiB/s**, per-run RSS and CPU time, exact commands, binary hash, and app commit. MiB/s divides input bytes by elapsed time, even for filtering cases.
- No CPU affinity, power-mode controls, thermal controls, or exclusion of other applications. This is one developer laptop, not an isolated performance lab. Treat small millisecond differences and individual outliers cautiously.
- Interactive input latency, cold storage reads, compilation speed, long-running streams, and cross-platform performance are not measured.

See [RESULTS.md](RESULTS.md) for the recorded local run and [results/](results/) for raw samples.
