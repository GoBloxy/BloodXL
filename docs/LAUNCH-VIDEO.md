# BloodCompare Launch Video Kit

Hook line (use only **after** recording and verifying the 10M-row fixture on native hardware):

> I changed one price in ten million rows. Excel's sheet stops at 1,048,576. This tiny Blood app found the exact cell.

Replace every `[MEASURED_*]` token below with real numbers captured from `./dist/bloodcompare` on the recording machine (never use estimates or aims).

## 1. Fixture & Demo Commands

Build the native release CLI and UI on macOS arm64, Linux x86-64, or Windows (Clang 16+):

```sh
blood pkg fetch --frozen
blood build bloodcompare.main -o ./dist/bloodcompare --opt 3
blood build bloodcompare_ui.main -o ./dist/bloodcompare-ui --opt 3
```

Generate the two launch fixtures (10M rows ≈ 2 GB each; keep on fast SSD with >= 5 GB free):

```sh
# 1. Primary demo: 10,000,000 rows, 1 changed price (19.99 -> 199.99) at row 8,400,003 (SKU 08400003)
./dist/bloodcompare gen-fixture --rows 10000000 --out-dir ./fixtures/10m

# 2. Negative proof fixture: duplicate SKU near EOF (verifies fail-closed refusal)
./dist/bloodcompare gen-fixture --rows 10000000 --out-dir ./fixtures/10m-dup --duplicate-at 9999999
```

Run the recorded CLI pass (save real wall time + peak RSS):

```sh
# macOS:
/usr/bin/time -l ./dist/bloodcompare diff ./fixtures/10m/left.csv ./fixtures/10m/right.csv \
  --key sku --out ./fixtures/report.jsonl --json

# Linux:
/usr/bin/time -v ./dist/bloodcompare diff ./fixtures/10m/left.csv ./fixtures/10m/right.csv \
  --key sku --out ./fixtures/report.jsonl --json

# Negative proof (must exit 2 and refuse to certify):
./dist/bloodcompare diff ./fixtures/10m-dup/left.csv ./fixtures/10m-dup/right.csv \
  --key sku --out ./fixtures/partial.jsonl --json
echo "exit=$?"
```

## 2. 40-Second Storyboard — 16:9 (X Landscape)

| Time | Visual | On-screen caption | Audio / VO |
|---|---|---|---|
| `0:00–0:04` | Split card showing `left.csv` and `right.csv` exact sizes from `ls -lh` | `10,000,000 prices · 1 changed` | "Ten million rows in two CSVs. Only one price changed." |
| `0:04–0:09` | Real un-staged open of `left.csv` in Excel / worksheet hitting row `1,048,576` warning | `Worksheet stops at 1,048,576 rows` | "A worksheet runs out of room before row 1.1 million." *(Note: Power Query / Data Model can load more — keep comparison fair.)* |
| `0:09–0:15` | Launch BloodCompare UI with both files selected, key set to `sku`, click **Start scan** | `Constant-memory streaming merge` | "BloodCompare streams both files key by key — no full load." |
| `0:15–0:25` | Progress bar, live byte counter, and real stopwatch running beside Task Manager / Activity Monitor memory graph (label any sped-up segment!) | `Real stopwatch · Peak RSS: [MEASURED_PEAK_RSS]` | "Watch the row count climb while memory stays flat." |
| `0:25–0:31` | Highlight lands on row `8,400,003` · SKU `08400003` · `price` `19.99 → 199.99` | `Row 8,400,003 · 08400003 · 19.99 → 199.99` | "There it is — SKU 08400003, ten times the price." |
| `0:31–0:36` | Click **Export JSONL** and display the single 1-line JSONL record + `summary` trailer | `Exact row, line & byte offset exported` | "One tiny JSONL evidence record, formula-safe, with exact offsets." |
| `0:36–0:40` | Terminal CLI repeat returning exit `1` + `--json` summary, plus quick card for duplicate-near-EOF exit `2` | `CLI + GUI · [MEASURED_BINARY_SIZE] · MIT` | "Same core in CLI for CI and agents. Built in Blood." |

## 3. 40-Second Cut — 9:16 (Reels / Shorts / Vertical X)

- Keep **one dominant moving number** (`Rows scanned`) + cursor + stopwatch in the center safe zone (`1080×1920`).
- Increase terminal / table font size so `08400003` and `19.99 → 199.99` remain readable at phone thumbnail size.
- `0:00–0:03`: Big text over the two ~2 GB file sizes: `10,000,000 ROWS · 1 WRONG PRICE`.
- `0:03–0:08`: Excel warning card (`1,048,576` max rows).
- `0:08–0:24`: BloodCompare scanning silently with big tabular stopwatch & live RAM readout (`[MEASURED_PEAK_RSS]`).
- `0:24–0:32`: Snap zoom into `08400003` → `19.99 → 199.99`.
- `0:32–0:40`: JSONL evidence line + `blood.so` / GitHub link card (`Exit 0/1/2 · MIT`).
- Render a silent version with crisp captions so it works muted in autoplay feeds.

## 4. Ready-to-Post X Launch Tweet + Thread Draft

*(Fill all `[MEASURED_*]` placeholders from the real CI/recording run before posting!)*

**Tweet 1 (video attached):**
> I changed one price in ten million CSV rows.
>
> Excel's sheet stops at 1,048,576.
>
> BloodCompare streamed both ~2 GB exports in [MEASURED_TIME] at [MEASURED_PEAK_RSS] peak RAM and landed on row 8,400,003 (SKU `08400003`: `19.99 -> 199.99`).
>
> Built in Blood 0.0.25 (`[MEASURED_BINARY_SIZE]` CLI, MIT):
> [REPO_URL]

**Tweet 2 (proof & fail-closed):**
> What happens if a duplicate key hides at row 9,999,999?
>
> It refuses to certify the run, deletes any partial JSONL report, and exits `2` naming the exact row, line, and byte offset.
>
> Both the 4-key subset reconciliation model (7,381 states) and bad-order soundness model (121 states) are exhaustively `Proved` via `pkg/verify`.

**Tweet 3 (agents & CI):**
> Same pure `caps: []` core powers the desktop UI and CLI:
>
> - `0` identical · `1` diffs found · `2` order/duplicate/input error
> - `--json` summary for CI and coding agents
> - `--out report.jsonl` (flags spreadsheet formula triggers without altering raw evidence)
> - `--sort` bounded k-way external merge for unsorted exports

**Tweet 4 (fair benchmarks note):**
> Fair note: Excel Power Query & Data Model can handle exports past the worksheet limit, and DuckDB excels at ad-hoc joins. Full host specs, input hashes, cold vs. warm timings, and setup steps live in `README.md` and `.github/workflows/ci.yml`.

## 5. `https://blood.so/submit/` Pre-Submission Checklist

- [ ] Public, unarchived GitHub repository created and pushed on `main`
- [ ] Repo topic `blood-so` added on GitHub
- [ ] Root `package.blood` and `workspace.blood` present with `toolchain: "0.0.25"`
- [ ] `README.md` has 1-line description, quickstart, prerequisites, license, limits, and proof scope
- [ ] `LICENSE` (MIT) present at repository root
- [ ] CI green on Linux, macOS, and Windows (`blood check --all-errors`, `blood lint`, `blood test --engine vm`, `blood test --engine native`, release build)
- [ ] Real native benchmark job (`benchmark-10m`) executed and measured values pasted into `README.md` and video captions
- [ ] Negative duplicate-key-near-EOF test output captured and linked
- [ ] Short demo clip/GIF recorded with unedited stopwatch and visible memory trace
- [ ] Submit repo URL at `https://blood.so/submit/`
