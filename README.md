# logz

A log investigation CLI written in [Blood](https://github.com/anomalyco/blood).

Read JSONL and plain text, filter noisy records, and rank recurring message patterns. Works locally without external services. Blood is pre-alpha; this project pins **0.0.25**.

```sh
sh scripts/setup.sh
sh scripts/check.sh
./build/logz examples/demo.jsonl --groups
./build/logz examples/demo.jsonl --interactive
```

Setup downloads the official toolchain into `.toolchain/` and verifies its archive against the release SHA-256 manifest. It needs `curl`, `tar`, Python 3.11+, and Clang 16+. The native UI libraries are not required. The check script runs Blood tests, check, lint, build, and Python CLI integration checks. Use `BLOOD_BIN=/absolute/path/to/blood sh scripts/check.sh` with an existing compiler. Compiler caches live under the system temporary directory because Blood refuses caches inside a checkout.

Validated on macOS Apple Silicon. The setup script also selects Linux x86-64/arm64 archives; Linux execution has not been validated. See Blood's [platform requirements](https://github.com/anomalyco/blood#readme).

```sh
./build/logz server.jsonl --search timeout --level error
./build/logz server.jsonl --where 'status >= 500'
./build/logz server.jsonl --where 'service = api'
./build/logz server.jsonl --where 'http.status >= 500' --json
./build/logz api.jsonl worker.jsonl --groups
docker logs my-app 2>&1 | ./build/logz - --groups
```

Run `./build/logz --help` for all options. File paths starting with `-` can follow `--`. The operand `-` always means stdin, including after `--` (use `./-` for a file literally named `-`). Files are consumed in argument order. stdin is consumed to EOF; this version does not follow a live stream interactively.

Filters combine with AND. Search ignores ASCII case and searches the original line. Severity is a minimum threshold: `trace`, `debug`, `info`, `warn`, `error`, `fatal`. Unknown severity is included without a threshold and excluded when one is set. JSON aliases are `level`/`severity`/`log.level`, `message`/`msg`/`log`, and `timestamp`/`time`/`ts`/`@timestamp`. Plain text uses severity words separated by spaces, brackets, or colons; it does not parse logfmt, numeric severity conventions, or stack traces as multiline records.

`--where` accepts one `FIELD OP VALUE` expression. Operators are `= != > >= < <=`. Dotted fields navigate nested objects; an exact literal key takes precedence. Missing fields never match, even for `!=`. Equality compares the decoded string or compact JSON representation; `status = 503` matches the JSON number `503` or string `"503"`. Quote strings containing whitespace with JSON double quotes inside shell single quotes. Ordered comparisons require JSON numbers and use floating-point comparison; use equality for exact identifiers and integers outside the exact float range.

Batch reports show up to 40 records or groups. `--json` exports all retained records plus counts and groups. Every record includes `source`, physical `line` (1-based), `raw`, parsed message, timestamp, level, and parse flags. Group `first_record` is a **0-based index** into the report's `records`; terminal example numbers are 1-based. JSON preserves original control characters as JSON escapes; human-readable output makes controls visible as `?`.

The browser uses commands followed by **Return**:

| Command | Action |
| --- | --- |
| `n` / `p` (or `j` / `k`) | Next / previous page |
| `g` / `r` | Groups / records |
| `/timeout` | Search retained records; `/` clears search |
| `l error` / `l all` | Set / clear minimum severity |
| `o 2` | Inspect original record 2 in the current result set |
| `q`, Ctrl-D, Ctrl-C | Exit |

This is a line-buffered browser: it leaves terminal settings untouched, prints pages into scrollback, and requires terminal stdin/stdout plus file input. Its filters search the records retained after startup filters and limits. Group rows show an example record number to inspect with `o`.

Limits and interpretation:

- Default 10,000 retained matches; `--limit` accepts 1–100,000. Ingestion continues to count subsequent matches.
- Retained **raw text** has a 64 MiB budget; parsed messages, grouping, JSON export, and runtime allocations add memory overhead. This is not a total process memory ceiling.
- Lines exceeding 1 MiB and lines with invalid UTF-8 are skipped and counted. Blank lines are counted separately. CRLF is supported; a trailing line without a newline is processed.
- JSON objects are parsed to depth 32. Malformed, overly deep, or nonobject JSON-looking lines remain inspectable text; the report counts object-looking parse failures.
- Groups and severity views summarize retained records. Digit runs become `<n>`; other content and severity remain distinct. Grouping is a heuristic and can combine unrelated numeric values. It is not semantic error classification.
- Exit status: **0** at least one retained match, **1** no retained matches, **2** usage or I/O error. Skipped/truncated input is reported in counters and the human report; it does not change the exit status.
- Deferred: follow/rotation, compression, regex, timestamp sorting, before/after comparison, persistent indexing, and single-key full-screen navigation.

## Benchmarks

Median of five warm-cache, fresh-process runs over 1 million synthetic JSONL records (137.7 MiB), including startup and file loading. Each workflow groups the first 10,000 matching records; group counts were verified to match.

| Batch workload | logz 0.1.0 | lnav 0.14.1 | Miller 6.25.0 | jq 1.7.1 + Unix tools |
| --- | ---: | ---: | ---: | ---: |
| Scan and group | **0.544 s** | 0.965 s | 3.260 s | 2.776 s |
| Search `timeout` and group | **0.579 s** | 1.103 s | 3.580 s | 5.442 s |
| Filter `status >= 500` and group | **0.726 s** | 1.041 s | 3.355 s | 2.244 s |

logz uses `--groups`; lnav uses headless SQL with the JSONL schema configured; Miller uses its filter and grouping commands; the jq workflow uses `awk`, `sort`, and `uniq`. logz, Miller, and jq scan the entire input. lnav indexes the entire input before querying, providing a full browsing index while logz retains at most 10,000 matches. These timings compare bounded batch queries, not full-dataset aggregation or interactive feature parity.

Text-only baseline: ripgrep 16.0.0 counted `timeout` matches in **0.055 s**, without JSON parsing or grouping.
