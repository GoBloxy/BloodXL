# BloodXL

![BloodXL banner](assets/bloodxl-banner.jpg)

Reconcile multi-GB ERP, billing, catalog and database exports by ID. A worksheet in Excel stops at 1,048,576 rows. A Python dictionary or pandas merge can exhaust memory, and a line diff cannot tell you which column changed for a SKU. BloodXL scans sorted files together and writes each changed cell, its key, and the byte offsets to JSONL. It checks ordering and duplicate keys through the last row.

## Download [v0.1.0](https://github.com/GoBloxy/BloodXL/releases/tag/v0.1.0)

Check the download against `SHA256SUMS.txt`. The CLI archives include the executable, README and license. Desktop binaries are separate.

| Platform | CLI |
|---|---|
| Linux x86-64, glibc 2.35+ | Extract `bloodxl-linux-x86_64.tar.gz` and run `./bloodxl --version`, install `bloodxl_0.1.0_amd64.deb` with `sudo dpkg -i bloodxl_0.1.0_amd64.deb`, or download `bloodxl-linux-x86_64` and use `chmod +x`. |
| Windows x86-64 | Run `.\bloodxl-windows-x86_64.exe --version` in PowerShell. |
| macOS arm64 | Extract `bloodxl-macos-arm64.tar.gz` and run `./bloodxl --version`. |

## Quickstart

### Build and verify

Requires Blood `0.0.25` (`toolchain: "0.0.25"` in `workspace.blood`). Native builds require Clang 16+ (plus MSVC Build Tools and Windows SDK on Windows).

```sh
blood pkg fetch
blood check --all-errors
blood lint
blood test --engine vm --skip-tag native
blood test --engine native
blood build bloodxl.main -o bloodxl --opt 3
```

### Generate the 10-million-row (~2 GB) fixture pair

Plants exactly one price change (`19.99 -> 199.99`) at 1-based data row `8,400,003` (`sku = 08400003`, string key with leading zero preserved):

```sh
./bloodxl gen-fixture --rows 10000000 --out-dir ./fixtures
# Quick 10k-row smoke test (~2 MB each):
./bloodxl gen-fixture --rows 10000 --out-dir ./fixtures-small
# Negative proof fixture (duplicate SKU near EOF):
./bloodxl gen-fixture --rows 10000 --out-dir ./fixtures-dup --duplicate-at 9999
```

### Reconcile two sorted CSV exports

```sh
# Human-readable summary + streaming JSONL evidence file
./bloodxl diff ./fixtures/left.csv ./fixtures/right.csv --key sku --out report.jsonl

# Structured JSON summary for CI pipelines
./bloodxl diff ./fixtures/left.csv ./fixtures/right.csv --key sku --out report.jsonl --json

# Unsorted exports: bounded external chunk sort + k-way streaming merge
./bloodxl diff unsorted_a.csv unsorted_b.csv --key sku --sort --run-bytes 16777216 --out report.jsonl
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

### Native desktop app (`bloodxl_ui`)

```sh
blood build bloodxl_ui.main -o bloodxl-ui --opt 3
./bloodxl-ui
```

Features:
- Warm-dark `pkg/ui` interface with left/right path fields, key selector, Start / Cancel controls, and live byte progress bar
- Tabular-mono elapsed stopwatch and KPI cards (`Changed`, `Added`, `Removed`, `Unchanged`)
- Virtualized diff table (`ui.VList`) highlighting changed cells (`19.99 → 199.99`) and a provenance inspector showing exact 1-based data rows, physical lines, byte offsets, and formula-trigger warnings
- One-click **Export JSONL** evidence output
- Headless UI rendering and interaction tests run via `ui.FakeShell`, `ui.Window.headless(.Dark)`, and `ui.OutlineText`

## JSONL evidence format

JSONL avoids spreadsheet formula auto-execution. Values starting with `=`, `+`, `-`, `@`, `\t`, or `\r` are preserved verbatim for forensic accuracy and annotated with `"formula_risk": true`.

See `sample_test_case` in [benchmarks.json](https://github.com/GoBloxy/BloodXL/releases/download/v0.1.0/benchmarks.json) for the CLI output and exact JSONL records.

## Architecture

```text
workspace.blood (toolchain: "0.0.25", members: [".", "core", "gui"])
├── core/        bloodxl_core (caps: [], pure zero-RC streaming state machines)
│   ├── types.blood         RowClass, KeySpec, Options, Error, Counts, Summary
│   ├── record_stream.blood RFC-4180 streaming wrapper over pkg/csv.StreamReader + BOM stripping
│   ├── reconciler.blood    Stepped two-cursor merge + strict EOF sort/duplicate verifier
│   ├── preview.blood       Bounded preview buffer (default 2,000 records / 4 MiB)
│   ├── jsonl.blood         std.json.Writer JSONL evidence & --json agent summaries
│   ├── sort_plan.blood     Bounded chunk sorting, multi-pass merge planner, k-way merger
│   ├── fixture.blood       Deterministic ~200 B/row catalog generator (10M rows ≈ 2 GB)
│   ├── reconciler_tests.blood  Differential, 1-byte chunking, edge-case & sort tests
│   └── verify_tests.blood  Exhaustive pkg/verify models, mutation gates & property tests
├── cli/         bloodxl (depends on bloodxl_core only; zero UI/FFI deps)
│   ├── args.blood          CLI parser and exit-code documentation
│   ├── ext_sort.blood      Disk-backed bounded external merge sort (<= 32 open files/pass)
│   ├── main.blood          1 MiB streaming I/O loops, JSONL writer, gen-fixture
│   └── cli_tests.blood     End-to-end MemFs tests (0 / 1 / 2 exits, --sort, EOF dup)
└── gui/         bloodxl_ui (pkg/ui + ui.app + ui.tokens + motion)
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
   - Real `bloodxl_core.Reconciler` checked exhaustively across all `729` 3-key subset pairs and all `121` 0-to-4-key ordering sequences.
   - Streaming vs. independent reference comparison across 1-byte / 7-byte / whole-slice chunks, split UTF-8 BOM, split CRLF, escaped `""`, quoted newlines, leading-zero keys, UTF-8 text, missing/extra columns, `--limit` soundness, formula triggers, and multi-run `--sort`.
4. **What the proofs do NOT cover:**
   - Operating system I/O, kernel page caching, GPU/font/windowing code in `pkg/ui`, native C libraries, files exceeding configured field/column bounds, or arbitrary disk failures.

## Reproduce the benchmarks

Install Python 3.11, Node.js, GNU diff and awk (included with Git for Windows), and GNU time on Linux. Use the release CLI built with Blood 0.0.25 and `--opt 3`.

```sh
python -m pip install pandas==2.3.3 duckdb-cli==1.4.4.post2
python scripts/bench_linux.py ./bloodxl results.json
# Windows
python scripts/bench_windows.py ./bloodxl-windows-x86_64.exe results.json
```

Each tool reads the same hashed catalog files with a quoted comma, a changed price, a removed SKU and an added SKU. Generation and hashing precede timing. Runs include startup and output, with no cache flush. Results use the median of three fresh processes at 1M rows and one run at 10M. Throughput counts both files in decimal MB and rows from one side. Peak memory uses GNU time or Win32 PeakWorkingSetSize. Size counts only the executable, excluding libraries and packages.

Only BloodXL produces per-cell evidence and verifies key order. Python csv, pandas and DuckDB compare complete parsed rows by key. Node and awk compare serialized lines by first field, valid for this single-line fixture. GNU diff compares lines only. The harness checks exact changed keys or corresponding deleted and inserted lines. Ratios divide rival measurements by BloodXL measurements. Failed allocations have no throughput or speedup.

## Uninstall

Delete the compiled `bloodxl` / `bloodxl-ui` binary and any generated `fixtures/` or `report.jsonl` files. BloodXL installs no daemons, registry keys, or background services.

## License

[MIT](LICENSE)
