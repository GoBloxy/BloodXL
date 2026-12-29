# BloodCompare

![BloodCompare banner](assets/bloodcompare-banner.jpg)

Compare two sorted CSV exports by ID, inspect changed cells and save a small report without loading either file into memory in full.

Built in **[Blood](https://blood.so/) `0.0.25`** with a pure, zero-RC streaming core (`caps: []`), exhaustive `pkg/verify` proofs, a scriptable CI/agent CLI, and a warm-dark native `pkg/ui` desktop app.

> **Pre-alpha status:** Blood `0.0.25` is pre-alpha. Local checks on this workstation run on the Blood VM (`blood check --all-errors`, `blood lint`, `blood test --engine vm --skip-tag native`); native binary sizes, wall times, and peak RSS require a Clang/MSVC CI runner and are explicitly marked **pending native CI measurement** below.

## Quickstart

### Build and verify

Requires Blood `0.0.25` (`toolchain: "0.0.25"` in `workspace.blood`). Native builds require Clang 16+ (plus MSVC Build Tools and Windows SDK on Windows).

```sh
blood pkg fetch --frozen
blood check --all-errors
blood lint
blood test --engine vm --skip-tag native
blood build bloodcompare.main -o bloodcompare --opt 3
```

### Generate the 10-million-row (~2 GB) fixture pair

Plants exactly one price change (`19.99 -> 199.99`) at 1-based data row `8,400,003` (`sku = 08400003`, string key with leading zero preserved):

```sh
./bloodcompare gen-fixture --rows 10000000 --out-dir ./fixtures
# Quick 10k-row smoke test (~2 MB each):
./bloodcompare gen-fixture --rows 10000 --out-dir ./fixtures-small
# Negative proof fixture (duplicate SKU near EOF):
./bloodcompare gen-fixture --rows 10000 --out-dir ./fixtures-dup --duplicate-at 9999
```

### Reconcile two sorted CSV exports

```sh
# Human-readable summary + streaming JSONL evidence file
./bloodcompare diff ./fixtures/left.csv ./fixtures/right.csv --key sku --out report.jsonl

# Structured JSON summary for CI pipelines and AI coding agents
./bloodcompare diff ./fixtures/left.csv ./fixtures/right.csv --key sku --out report.jsonl --json

# Unsorted exports: bounded external chunk sort + k-way streaming merge
./bloodcompare diff unsorted_a.csv unsorted_b.csv --key sku --sort --run-bytes 16777216 --out report.jsonl
```

### Exit codes

| Exit code | Meaning |
|---:|---|
| `0` | Identical — both streams validated sorted & unique to EOF |
| `1` | Differences found — both streams validated sorted & unique to EOF |
| `2` | Error — invalid args, header/column mismatch, CSV syntax error, duplicate key, out-of-order key, or I/O failure (partial `--out` JSONL files are removed on failure) |

### CLI flags

- `diff <left.csv> <right.csv> --key <name|index>`:
  - `--key <col>` header name (or 0-based digits)
  - `--key-index <N>` explicit 0-based column index
  - `--key-name <name>` explicit literal header name (even if numeric)
  - `--out <report.jsonl>` stream RFC 8259 JSONL evidence records + final certified `summary` trailer
  - `--json` emit machine-readable JSON (`schema_version: 1`) on stdout
  - `--changed-only` emit `changed`, `added`, `removed` only (default)
  - `--include-unchanged` also emit `unchanged` rows into JSONL
  - `--limit <N>` cap emitted diff records while **still validating sorted keys to EOF**
  - `--sort` externally sort unsorted inputs via bounded chunks and multi-pass k-way merge (`<= 32` open files per pass)
  - `--sort-dir <dir>` temp directory for external sort runs
  - `--run-bytes <N>` max bytes per in-memory sort run (default `16777216`)
  - `--delimiter <char>` field delimiter byte (default `,`; supports `\t` or `tab`)
  - `--permissive-quotes` allow bare/trailing quotes in legacy exports
- `gen-fixture --rows <N> --out-dir <dir> [--change-row <R>] [--duplicate-at <R>] [--out-of-order-at <R>] [--json]`

### Native desktop app (`bloodcompare_ui`)

```sh
blood build bloodcompare_ui.main -o bloodcompare-ui --opt 3
./bloodcompare-ui
```

Features:
- Warm-dark `pkg/ui` interface with left/right path fields, key selector, Start / Cancel controls, and live byte progress bar
- Tabular-mono elapsed stopwatch and KPI cards (`Changed`, `Added`, `Removed`, `Unchanged`)
- Virtualized diff table (`ui.VList`) highlighting changed cells (`19.99 → 199.99`) and a provenance inspector showing exact 1-based data rows, physical lines, byte offsets, and formula-trigger warnings
- One-click **Export JSONL** evidence output
- Headless UI rendering and interaction tests run via `ui.FakeShell`, `ui.Window.headless(.Dark)`, and `ui.OutlineText`

## JSONL evidence format

JSONL avoids spreadsheet formula auto-execution. Values starting with `=`, `+`, `-`, `@`, `\t`, or `\r` are preserved verbatim for forensic accuracy and annotated with `"formula_risk": true`.

```json
{"kind":"changed","key":"08400003","left_row":8400003,"right_row":8400003,"left_line":8400004,"right_line":8400004,"left_byte_offset":1680000460,"right_byte_offset":1680000460,"changes":[{"column":4,"name":"price","old":"19.99","new":"199.99"}]}
{"kind":"summary","version":"0.1.0","complete":true,"sorted_verified":true,"identical":false,"key_column":"sku","key_index":0,"columns":8,"counts":{"unchanged":9999999,"changed":1,"added":0,"removed":0,"left_total":10000000,"right_total":10000000,"diff_total":1},"left_bytes":2000000000,"right_bytes":2000000000,"emitted_records":1,"report_truncated":false,"preview_capped":false,"first_diff":{"key":"08400003","row":8400003,"kind":"changed"}}
```

*(Example offsets illustrate format; use live output from `./bloodcompare gen-fixture` + `./bloodcompare diff` for exact fixture byte offsets.)*

## Architecture

```text
workspace.blood (toolchain: "0.0.25", members: [".", "core", "gui"])
├── core/        bloodcompare_core (caps: [], pure zero-RC streaming state machines)
│   ├── types.blood         RowClass, KeySpec, Options, Error, Counts, Summary
│   ├── record_stream.blood RFC-4180 streaming wrapper over pkg/csv.StreamReader + BOM stripping
│   ├── reconciler.blood    Stepped two-cursor merge + strict EOF sort/duplicate verifier
│   ├── preview.blood       Bounded preview buffer (default 2,000 records / 4 MiB)
│   ├── jsonl.blood         std.json.Writer JSONL evidence & --json agent summaries
│   ├── sort_plan.blood     Bounded chunk sorting, multi-pass merge planner, k-way merger
│   ├── fixture.blood       Deterministic ~200 B/row catalog generator (10M rows ≈ 2 GB)
│   ├── reconciler_tests.blood  Differential, 1-byte chunking, edge-case & sort tests
│   └── verify_tests.blood  Exhaustive pkg/verify models, mutation gates & property tests
├── cli/         bloodcompare (depends on bloodcompare_core only; zero UI/FFI deps)
│   ├── args.blood          CLI parser and exit-code documentation
│   ├── ext_sort.blood      Disk-backed bounded external merge sort (<= 32 open files/pass)
│   ├── main.blood          1 MiB streaming I/O loops, JSONL writer, gen-fixture
│   └── cli_tests.blood     End-to-end MemFs tests (0 / 1 / 2 exits, --sort, EOF dup)
└── gui/         bloodcompare_ui (pkg/ui + ui.app + ui.tokens + motion)
    ├── state.blood         Warm-dark palette, AppState, VList sync, pure update handler
    ├── view.blood          Retained-frame desktop view (controls, KPIs, virtualized table)
    ├── main.blood          ui.app.run desktop shell with live Fs scan & JSONL export
    └── gui_tests.blood     FakeShell / Window.headless interaction & layout tests
```

## Formal verification scope (`pkg/verify`)

1. **Exhaustive subset-pair model (`Proved`, 7,381 states):**
   - Explores every pair of sorted subsets over 4 keys with 2 possible values each (`3^4 × 3^4 = 6,561` complete pairs plus intermediate BFS states).
   - Proves partition completeness and disjointness (every input key enters exactly one of `unchanged`, `changed`, `removed`, `added`).
   - Proves conservation laws (`unchanged + changed + removed == left_count`, `unchanged + changed + added == right_count`).
   - Guarded by a fail-first mutation check (`verify.breaks`) confirming a mutant that hides changes is caught.
2. **Exhaustive bad-order soundness model (`Proved`, 121 states):**
   - Explores all key sequences of length `0..=4` over alphabet `{0, 1, 2}`.
   - Proves every duplicate or out-of-order key always fails closed at the exact first offending 1-based row and never certifies a clean verdict.
   - Guarded by a fail-first mutation check confirming a mutant that skips duplicate detection is caught.
3. **Implementation conformance & differential tests:**
   - Real `bloodcompare_core.Reconciler` checked exhaustively across all `729` 3-key subset pairs and all `121` 0-to-4-key ordering sequences.
   - Streaming vs. independent reference comparison across 1-byte / 7-byte / whole-slice chunks, split UTF-8 BOM, split CRLF, escaped `""`, quoted newlines, leading-zero keys, UTF-8 text, missing/extra columns, `--limit` soundness, formula triggers, and multi-run `--sort`.
4. **What the proofs do NOT cover:**
   - Operating system I/O, kernel page caching, GPU/font/windowing code in `pkg/ui`, native C libraries, files exceeding configured field/column bounds, or arbitrary disk failures.

## Fair benchmark protocol

No native binary size, wall time, or peak RSS numbers are published until measured directly on a native release build (`blood build bloodcompare.main -o bloodcompare --opt 3`). The workflow job `benchmark-10m` in [`.github/workflows/ci.yml`](.github/workflows/ci.yml) automates collection on `ubuntu-latest`:

| Metric | Acceptance target (from design spec) | Measured value |
|---|---:|---|
| Release CLI binary size | `<= 6 MiB` (aim) | Pending native CI measurement |
| 10M-row (~2 GB × 2) wall time | Record cold & warm p50/p95 | Pending native CI measurement |
| 10M-row peak RSS (`Maximum resident set size`) | `<= 48 MiB` (aim) | Pending native CI measurement |
| Local VM verification (`blood test --engine vm --skip-tag native`) | All pure tests passing, `pkg/verify` `Proved` | `22 passed, 0 failed, 0 skipped, 0 refused` (5 `@tag("native")` CLI/UI integration tests pending native CI) |

When comparing against Excel, DuckDB, or Power Query, publish OS, CPU, RAM, SSD, compiler flags, input hashes, cold vs. warm runs, and exact setup time separately.

## Uninstall

Delete the compiled `bloodcompare` / `bloodcompare-ui` binary and any generated `fixtures/` or `report.jsonl` files. BloodCompare installs no daemons, registry keys, or background services.

## License

[MIT](LICENSE)
