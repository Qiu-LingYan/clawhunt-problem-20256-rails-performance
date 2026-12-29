# LumenBooks Order Hub — Rails Monolith Performance Optimization

## Objective

`initial_workspace/` contains a working Rails 8.0 SQLite application called **LumenBooks Order Hub**:
a small bookshop back office with a dashboard, product catalog, order list/detail pages and a
JSON API for products, orders and sales-by-category reports.

Under the functional seed (10 products, 5 orders) every feature works, but under the benchmark
seed (4,000 products, 60 customers, 900 orders, ~3,600 order items) the existing implementation
loads whole tables into Ruby and performs N+1 queries. Some requests run thousands of SQL
queries and take several seconds.

Your task is to optimize the Rails monolith so the public HTTP API and server-rendered pages
meet the latency and SQL-query targets below **while preserving every external behaviour**.
The same application, routes, response JSON fields, HTML test hooks, status codes, validation
errors and persistence rules must remain intact.

Deliver the optimized application in `reference_solution/` form (the workspace you modify).
No new external services, accounts, API keys, cloud databases or native extensions are allowed.
The only runtime dependency is the existing Docker image defined by `Dockerfile` (Ruby 3.3,
Rails 8.0.2.1, sqlite3 2.4.1, puma 6.6.1).

## Repository layout

- `initial_workspace/` — runnable but slow starter app (this is the task input).
- `reference_solution/` — engineer-built optimized solution (validation reference).
- `verifier/` — independent black-box verifier that starts real Rails production containers.
- `patches/reference.patch` — unified diff from `initial_workspace/` to `reference_solution/`.
- `evidence/` — real command output, environment, performance and negative-case records.
- `TASK.md`, `README.md`, `LICENSE`, `RIGHTS_AND_PROVENANCE.md`, `DELIVERY.md`.

## Environment and how to run

Environment image (from repository root):

```bash
docker build -t clawhunt/rails-bench:8.0 -f Dockerfile .
```

Start the starter or any candidate workspace (example: `initial_workspace`):

```bash
DATA=$(mktemp -d)
docker run --rm -v "$PWD/initial_workspace:/app" -v "$DATA:/data" \
  -e RAILS_ENV=production -e APP_DB_PATH=/data/app.sqlite3 -e SEED_MODE=functional \
  clawhunt/rails-bench:8.0 bash -lc 'bash bin/bench migrate && bash bin/bench seed functional'

docker run --rm -v "$PWD/initial_workspace:/app" -v "$DATA:/data" \
  -e RAILS_ENV=production -e APP_DB_PATH=/data/app.sqlite3 -e RAILS_LOG_TO_STDOUT=true \
  -p 3000:3000 clawhunt/rails-bench:8.0 bash bin/server
```

Benchmark seed: same commands with `SEED_MODE=benchmark`, `SEED_PRODUCTS=4000`,
`SEED_CUSTOMERS=60`, `SEED_ORDERS=900`, `SEED_MAX_ITEMS=4`.

Independent verifier (starts disposable functional and benchmark containers itself):

```bash
python3 verifier/run_verifier.py --target initial_workspace   # baseline: performance checks fail
python3 verifier/run_verifier.py --target reference_solution  # reference: all checks pass
```

The verifier is read-only and must not be edited. It drives the app only through HTTP/HTML and
the `X-Sql-Count` response header installed by the starter's `SqlCountMiddleware`.

## Data model and seed fixtures

The functional seed is deterministic and lives in `db/bench_seed.rb`:

- Products `BK-0001..BK-0009` are active; `BK-0010` is inactive. Product 8 has zero stock.
  Prices: BK-0001 1299, BK-0002 1599, BK-0003 999, BK-0004 3499, BK-0005 1199,
  BK-0006 2799, BK-0007 1899, BK-0008 899, BK-0009 1399, BK-0010 1099 (cents).
- Orders 1..5: order 1 paid (Alice, items BK-0001 x2 + BK-0003 x1), order 2 shipped
  (Bruno, BK-0002 x1 + BK-0004 x1), order 3 pending (Alice, BK-0001 x3), order 4 cancelled
  (Carla, BK-0003 x4), order 5 paid (Carla, BK-0005 x1 + BK-0007 x2).
- Reserved quantity counts `order_items.quantity` for open orders only
  (`pending`, `paid`, `shipped`); `cancelled` orders do not reserve stock.
  `available = stock - reserved`.
- Tax is `(subtotal_cents * 8 + 50) / 100` integer division.

The benchmark seed creates 4,000 synthetic products, 60 customers, 900 orders and up to 4 items
per order using deterministic `Random.new(20260101)`.

## Required external behaviour (must remain unchanged)

### JSON API

All API responses are JSON with camel/snake keys exactly as in the starter code; errors use
`{ "error": "<code>", "message": "<human message>" }` with HTTP 400/404/422 as appropriate.

- `GET /api/products?page=&per_page=&q=&category=&in_stock=`
  - `active: true` products only, sorted by SKU ascending; `page >= 1`, `1 <= per_page <= 100`,
    default page 1/per_page 20. Invalid pagination → 422 `invalid_pagination`.
  - `q` matches SKU or name case-insensitively; `category` matches case-insensitively.
  - `in_stock` must be `true` or `false`; invalid → 422 `invalid_filter`.
    `in_stock=true` keeps only `available > 0`; `in_stock=false` does not filter.
  - Response: `{items, page, per_page, total, total_pages}`. Each item has
    `id, sku, name, category, price_cents, stock, reserved, available, active`.
  - `GET /api/products/:id` returns one active product object; inactive or missing → 404 `not_found`.
- `GET /api/orders?page=&per_page=&status=&from=&to=&q=`
  - Orders sorted `created_at DESC, id DESC`; pagination rules same as products.
  - `status` must be `pending|paid|shipped|cancelled` (invalid → 422 `invalid_status`).
  - `from`/`to` are ISO dates `YYYY-MM-DD` (`created_at` within inclusive day range; invalid → 422
    `invalid_date`; `from > to` → 422 `invalid_date`).
  - `q` matches customer name/email substring case-insensitively, or exact `ORD-000001`-style
    number; SQL `%`/`_` in `q` must be treated literally.
  - Each item: `{id, number:"ORD-%06d", customer:{id,name,email}, status, item_count, total_cents, created_at ISO8601 UTC}`.
  - `GET /api/orders/:id` returns detail with `subtotal_cents, tax_cents, total_cents,
    cancelled_at, created_at, updated_at` and `items` ordered by item id:
    `{product_id, sku, name, quantity, unit_price_cents, line_total_cents}`.
  - `POST /api/orders` accepts `{customer_id, items:[{product_id, quantity}]}` with JSON body:
    returns 201 detail with `status: "pending"`. Validation errors (422):
    `customer_not_found`, `items_required`, `invalid_item`, `invalid_quantity`,
    `duplicate_product`, `product_not_found`, `product_unavailable`, `insufficient_stock`.
    Malformed/non-object JSON → 400 `invalid_json`. Stock reservations must include the new
    pending order, and the transaction must be atomic.
  - `PATCH /api/orders/:id/status` accepts `{status}`; allowed transitions
    `pending→paid|cancelled`, `paid→shipped|cancelled`; otherwise 422 `invalid_transition`.
    Cancelling sets `cancelled_at` and releases reserved stock.
- `GET /api/reports/sales_by_category?from=&to=`
  - Requires valid ISO dates, from <= to; invalid date → 422 `invalid_date`; invalid range → 422
    `invalid_range`. Includes only `paid`/`shipped` orders in the inclusive date range; groups
    `units` and `revenue_cents` (sum of `line_total_cents`) by product category, sorted by category
    name; response `{from, to, categories:[{category, units, revenue_cents}], total_revenue_cents}`.

### Server-rendered pages (must keep test hooks)

- `GET /` dashboard shows `stat-products`, `stat-orders`, `stat-revenue` (format `$D.CC`),
  `stat-low-stock` (active products with `available <= 10`), and up to 5 `top-product-row`
  rows sorted by units sold descending then SKU ascending.
- `GET /products` supports `q`/`category` form, shows `X matching products`, rows with
  `data-testid="product-row"` and `data-sku`, and columns including Reserved and Available.
- `GET /orders` lists orders newest first with `order-row` and `data-order-id`; pagination links.
- `GET /orders/:id` shows `order-customer`, `order-item-row` with `data-product-sku`, and
  `order-total` in `$D.CC` format.
- `GET /up` health endpoint returns 200.

### Response header / observability contract

The starter installs `lib/middleware/sql_count_middleware.rb` which adds `X-Sql-Count` with the
number of non-cached, non-schema SQL statements per request. This header must remain present and
truthful (do not remove or forge the middleware).

## Performance targets (benchmark seed, production container, local Docker)

Measurements are warm (2 warm-up requests, then 5 measured requests); `p95` is the 95th percentile
of those 5 requests. Every listed endpoint must independently satisfy both limits:

| Request | p95 latency | `X-Sql-Count` max |
| --- | --- | --- |
| `GET /api/products?per_page=20` | <= 300 ms | <= 8 |
| `GET /api/products?per_page=20&in_stock=true` | <= 300 ms | <= 8 |
| `GET /api/orders?per_page=20&status=paid&from=2026-02-01&to=2026-04-30&q=synthetic` | <= 300 ms | <= 8 |
| `GET /api/reports/sales_by_category?from=2026-01-01&to=2026-06-30` | <= 300 ms | <= 5 |
| `GET /` | <= 300 ms | <= 12 |
| `GET /products?q=synthetic&category=Fiction` | <= 300 ms | <= 10 |

The starter fails these targets (thousands of SQL statements and multi-second dashboard/report
requests). Solutions may add database indexes, change query strategy, pre-aggregate/cache
appropriately, or otherwise optimize internals, provided every functional contract above stays
exactly equivalent.

## Acceptance criteria mapping

| Customer criterion | How this package satisfies it |
| --- | --- |
| 1. Complete Rails monolith performance task: task statement, initial workspace, reference solution, verifier | `TASK.md`, `initial_workspace/`, `reference_solution/`, `verifier/` (30 black-box checks) |
| 2. Environment independently startable and reproducibly stable | `Dockerfile`, pinned `Gemfile.lock`, deterministic seeds, documented run commands, clean-environment logs under `evidence/logs/` |
| 3. Verifier designed independently, covering functionality, regression, correctness and performance/interaction where applicable | `verifier/run_verifier.py`: 18 functional/correctness, 3 validation, 2 data-mutation, 4 page/API linkage, 6 performance/SQL checks; drives real Rails production containers over HTTP/HTML |
| 4. Incomplete/evasive implementations fail; different correct implementations pass | 6/6 negative mutants rejected with raw logs (`evidence/negative_cases.json`); an externally equivalent variant with different internal SQL/pluck implementations passes all 30 checks (`evidence/logs/equivalence_variant_full.log`) |
| 5. Source and authorization notes included | Original synthetic code/data; dependency license table and AI training/evaluation/rewrite authorization in `RIGHTS_AND_PROVENANCE.md`; MIT `LICENSE`; credential scan logged |
