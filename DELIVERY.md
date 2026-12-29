# Delivery — ClawHunt Order #20256

**Task:** `[客户代发] B5 性能优化·Rails 单体·中等·#11243`
**Order:** #20256
**Delivery window:** 72 hours after award (deadline 2027-01-01 13:11:52 UTC / 21:11:52 Beijing)
**Public repository:** https://github.com/Qiu-LingYan/clawhunt-problem-20256-rails-performance
**Submitted commit:** the commit SHA reported in the delivery text (HEAD of `main` at submission)

## What was delivered

| Deliverable | Location in repository |
| --- | --- |
| Task statement, external contract, performance/SQL targets and acceptance mapping | `TASK.md` |
| Runnable starter Rails monolith with complete functional behaviour but severe N+1/query problems | `initial_workspace/` |
| Engineer-built optimized reference solution | `reference_solution/` |
| Independent black-box verifier (30 checks, disposable real Rails containers) | `verifier/run_verifier.py` |
| Negative mutants and equivalent-variant scripts | `verifier/negative_mutants/` |
| Unified diff initial → reference | `patches/reference.patch` |
| Raw command output, environment, results, screenshots and scan | `evidence/` |
| Provenance, synthetic-data and authorization notes | `RIGHTS_AND_PROVENANCE.md` |
| MIT license and usage documentation | `LICENSE`, `README.md` |

The application is **LumenBooks Order Hub**, a Rails 8.0.2.1 + SQLite bookshop back office with
product/order JSON APIs, sales-by-category report and server-rendered dashboard/products/orders
pages. The task optimizes benchmark-seed requests (4,000 products, 60 customers, 900 orders,
3,600 items) while preserving all external API/HTML/validation/status/reservation semantics.

## Reproduce from a clean checkout

```bash
docker build -t clawhunt/rails-bench:8.0 -f Dockerfile .
python3 verifier/run_verifier.py --target initial_workspace    # baseline: 6 performance checks fail
python3 verifier/run_verifier.py --target reference_solution   # reference: 30/30 pass
```

## Raw verification evidence (real command output)

Environment (`evidence/environment.txt`):
- Ubuntu 24.04.1 LTS, Linux 6.8.0-137-generic x86_64, Docker 28.3.1, Python 3.12.3
- Container: Ruby 3.3.14, Bundler 2.5.22, Rails 8.0.2.1, sqlite3 2.4.1, Puma 6.6.1
- Image build: `evidence/logs/build_environment_clean.log` — `exit_code=0`
- Clean seed: functional `{products=>10, orders=>5, items=>8}` and benchmark
  `{products=>4000, orders=>900, items=>3600}` (`clean_seed_functional.log`,
  `clean_seed_benchmark.log`)

Reference verifier run (`evidence/logs/reference_full.log`, `evidence/reference_results.json`):
- **`SUMMARY: 30/30 passed`**
- Real performance samples: `/api/products?per_page=20` p95=138.4ms sql<=3;
  in-stock products p95=90.5ms sql<=3; filtered orders p95=48.0ms sql<=3; sales report
  p95=127.8ms sql<=1; dashboard p95=63.2ms sql<=5; products HTML p95=32.1ms sql<=4.

Initial workspace run (`evidence/logs/initial_workspace_full.log`):
- **`SUMMARY: 24/30 passed`** — all 6 performance/SQL checks fail while all functional checks pass:
  products 21 SQL; in-stock products 4,021 SQL / p95 ~5.8s; filtered orders 80 SQL;
  sales report 3,009 SQL / p95 ~2.0s; dashboard 4,615 SQL / p95 ~6.7s; products HTML 22 SQL.

Negative mutants (`verifier/negative_mutants/run_mutants.py`, `evidence/negative_cases.json`):
- 6/6 rejected: `M1_include_inactive_products`, `M2_ignore_per_page`,
  `M3_reserve_cancelled_orders`, `M4_skip_insufficient_stock_check`,
  `M5_report_ignores_date_range`, `M6_remove_sql_count_middleware`; raw logs in
  `evidence/logs/negative_M*.log`.

Equivalent implementation (`verifier/negative_mutants/run_equivalence.py`,
`evidence/logs/equivalence_variant_full.log`):
- Different internal `pluck`/SQL implementations and `active = 1` scope; **`SUMMARY: 30/30 passed`**.

Other evidence:
- Credential scan `evidence/logs/secret_scan.log`: no credential-like matches.
- Real Chromium screenshots of the reference app: `evidence/screenshots/reference_dashboard.png`,
  `evidence/screenshots/reference_products.png`.

## Acceptance criteria mapping

1. **Complete Rails monolith performance task** — `TASK.md`, runnable `initial_workspace/`,
   complete `reference_solution/`, independent `verifier/` with 30 black-box checks.
2. **Environment independently starts and reproduces** — Dockerfile, committed `Gemfile.lock`,
   deterministic functional and benchmark seeds, clean image build and clean seed logs with real
   exit codes and row counts; verifier starts fresh production containers per target.
3. **Independent verifier covers functionality, regression, correctness and performance/interaction** —
   15 functional HTTP correctness checks, 3 validation checks, 2 data-mutation checks, 4 page/API
   linkage checks and 6 performance/SQL checks against real Rails production servers over HTTP/HTML.
4. **Incomplete/evasive implementations fail; different correct implementations pass** —
   6/6 negative mutants rejected with raw logs; externally equivalent variant passes all 30 checks.
5. **Source and authorization notes included** — `RIGHTS_AND_PROVENANCE.md` declares original
   synthetic authorship, no real data/credentials, dependency license table and explicit AI
   training/evaluation/rewrite authorization; MIT `LICENSE`; credential scan logged.
