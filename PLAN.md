# logs — implementation plan

Build a local log investigation CLI in Blood. Turn noisy JSONL and plain-text logs into searchable records and recurring error patterns while preserving access to every original line.

## Release 0.1

1. **Foundation:** create a private GitHub repository, pin the Blood toolchain, add repeatable setup and checks.
2. **Ingestion:** read files or stdin incrementally, preserve source and line numbers, parse JSON objects when valid, tolerate plain text and malformed JSON, enforce a maximum line size.
3. **Investigation:** substring search, severity filters, numeric/string field predicates, summaries, and normalized message grouping. Deterministic results and explicit limits.
4. **Terminal experience:** command-driven record browser with search, severity selection, group view, original-record detail, and help. Commands are submitted with Return; leave terminal settings untouched. Keep stdout suitable for pipelines in noninteractive mode.
5. **Quality and delivery:** fixtures, behavioral tests, CLI integration tests, CI, README with examples, and a runnable macOS binary.

## Interface

```sh
logs app.jsonl                       # report; no implicit terminal control
logs app.jsonl --interactive         # terminal browser
logs app.jsonl --search timeout --level error
logs app.jsonl --where 'status >= 500'
logs app.jsonl --groups
logs app.jsonl --json
docker logs app 2>&1 | logs -
```

Options will be documented against the implemented behavior. Filters combine with AND. `--where` initially accepts one field/operator/value expression with operators `=`, `!=`, `>`, `>=`, `<`, `<=`. Missing fields do not match. Grouping is a heuristic; show representative originals and counts, never claim semantic equivalence.

## Design

- Use Blood's standard JSON, derived CLI parser, filesystem and stdio facilities. No third-party runtime dependencies.
- Stream ingestion; bound retained records and individual line size. Report truncation explicitly.
- Parse and filter independently from presentation so batch and terminal modes agree.
- No external services or telemetry. Treat terminal control sequences in log content as data.
- Use synthetic fixtures only. Do not commit local logs, credentials, toolchain caches, or binaries.
- Pin the compiler because Blood is pre-alpha. Run `blood test` during development; finish with `blood check`, `blood lint`, and `blood build`.

## Deferred

File rotation/follow mode, regex queries, compressed input, date arithmetic, multi-file timestamp merge, comparison mode, persistent indexes, and distribution on other platforms. Piped input works to EOF; a continuously running pipe is not a live browser in 0.1.

## Acceptance

- Equivalent file/stdin results; mixed logs and Unicode survive ingestion.
- Malformed input cannot silently disappear; source locations stay correct.
- Filters, pattern counts, exit codes, and JSON output have integration coverage.
- Terminal cleanup restores the session after normal exit and interruption.
- Repository contains instructions sufficient to reproduce the build.

## Delivery notes

The first browser uses normal line-buffered terminal input and scrollback. A full-screen, single-key TUI is deferred; this avoids changing terminal modes in the initial release while retaining investigation commands. Unit tests cover core behavior and pseudo-TTY integration checks cover browsing and interruption. Group normalization deliberately handles digit runs only; representative originals remain available.
