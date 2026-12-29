# LumenBooks Rails Performance Benchmark

A self-contained benchmark task for **performance optimization of an existing Rails 8 monolith**
with an initial workspace, an engineer-built reference solution, and an independent 30-check
black-box verifier.

All data is deterministic synthetic data. There are no network calls, accounts, API keys,
cloud services or proprietary assets in the application. Runtime dependencies are locked in
`Gemfile.lock` and the environment is defined by a single Dockerfile.

## What is in this repository

| Path | Purpose |
| --- | --- |
| `TASK.md` | Complete task statement, external API/HTML contract, performance/SQL targets, run commands and acceptance mapping |
| `initial_workspace/` | Runnable but slow Rails 8.0.2.1 app: every feature works functionally, but benchmark endpoints execute thousands of SQL queries and take seconds |
| `reference_solution/` | Complete optimized solution: eager loading, grouped reservations, SQL aggregation, indexes and precomputed dashboard queries while preserving every external behaviour |
| `verifier/` | Independent black-box verifier (`run_verifier.py`) that starts disposable Rails production containers and runs 30 HTTP/HTML/SQL/performance checks |
| `verifier/negative_mutants/` | Scripts that build six defective variants (must fail) and an externally equivalent implementation with different internals (must pass) |
| `patches/reference.patch` | Unified diff from `initial_workspace/` to `reference_solution/` |
| `evidence/` | Raw command logs, results JSON, environment, performance numbers, clean seed logs, screenshots and secret scan |
| `RIGHTS_AND_PROVENANCE.md` | Origin, synthetic-data and AI training/evaluation/rewrite authorization notes |
| `LICENSE` | MIT license |
| `DELIVERY.md` | Delivery summary against the customer acceptance criteria |

## Environment

- Ubuntu 24.04.1 LTS x86_64, Docker 28.3.1, Python 3.12.3
- Container image built from `Dockerfile`: `ruby:3.3-slim`, Ruby 3.3.14, Bundler 2.5.22,
  Rails 8.0.2.1, sqlite3 2.4.1, Puma 6.6.1
- No host Ruby is required; all app commands run inside the Docker image.

## Quick start

Build the environment image from the repository root:

```bash
docker build -t clawhunt/rails-bench:8.0 -f Dockerfile .
```

Run the independent verifier against starter or reference (it creates temporary data
directories and containers, seeds both fixtures, and cleans up):

```bash
python3 verifier/run_verifier.py --target initial_workspace
python3 verifier/run_verifier.py --target reference_solution
```

Run only some checks (case-insensitive substring filter):

```bash
python3 verifier/run_verifier.py --target reference_solution --only performance
```

See `TASK.md` for manually starting the app with `bin/bench migrate`, `bin/bench seed
<functional|benchmark>` and `bin/server`.

## Verifier coverage (30 checks)

| Category | Checks |
| --- | --- |
| Functional/correctness by HTTP | 15: product index/filter/pagination/stock/reservations/show, order list/filters/detail/status, sales report, dashboard/HTML rendering |
| Validation | 3: order-create validation errors, malformed JSON + `/up`, error envelopes/content types |
| Data mutation | 2: order creation persistence + reservation updates, status transitions + cancellation release |
| Page ↔ API linkage | 4: created order visible on `/orders`, reservation reflected on `/products`, paid status on `/orders/:id`, dashboard/report revenue update |
| Performance + SQL count | 6: products list, in-stock products, filtered orders, sales report, dashboard, products HTML page — each requires p95 <= 300 ms and `X-Sql-Count` within budget |

The verifier only uses HTTP/HTML and the `X-Sql-Count` response header; it does not inspect
Ruby internals, so any correct optimized implementation passes.

## Results recorded in this package

- Reference solution: **30/30 passed** (`evidence/logs/reference_full.log`); warm p95 example:
  products list 138.4 ms / 3 SQL, in-stock products 90.5 ms / 3 SQL, filtered orders 48.0 ms /
  3 SQL, sales report 127.8 ms / 1 SQL, dashboard 63.2 ms / 5 SQL, products HTML 32.1 ms / 4 SQL.
- Initial workspace: **24/30 passed** (`evidence/logs/initial_workspace_full.log`); all 6
  performance checks fail: products 21 SQL, in-stock products 4,021 SQL / ~5.8 s,
  filtered orders 80 SQL, sales report 3,009 SQL / p95 ~2.0 s, dashboard 4,615 SQL / p95 ~6.7 s,
  products HTML 22 SQL.
- Equivalent variant with different internal `pluck`/SQL implementations: **30/30 passed**
  (`evidence/logs/equivalence_variant_full.log`).
- Negative mutants: **6/6 rejected** (`evidence/negative_cases.json` and
  `evidence/logs/negative_M*.log`): inactive products leaked, `per_page` ignored, cancelled
  orders counted as reserved, stock validation skipped, report ignores dates, SQL middleware
  removed.
- Clean environment logs: `evidence/logs/build_environment_clean.log`,
  `evidence/logs/clean_seed_functional.log`, `evidence/logs/clean_seed_benchmark.log`.
- Real UI screenshots: `evidence/screenshots/reference_dashboard.png` and
  `evidence/screenshots/reference_products.png`.
- Credential scan: `evidence/logs/secret_scan.log` — no credential-like matches.

## License

MIT — see `LICENSE`. All task text, code, synthetic data and documentation are original work;
third-party dependencies retain their own licenses listed in `RIGHTS_AND_PROVENANCE.md`.
