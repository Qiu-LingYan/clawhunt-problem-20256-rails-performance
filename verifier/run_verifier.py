#!/usr/bin/env python3
"""Independent black-box verifier for the Rails performance benchmark (LumenBooks).

Starts real Rails production containers (Docker) for a functional fixture and a
4,000-product benchmark fixture, then drives HTTP and HTML externally.
"""
import argparse, json, os, re, shutil, socket, subprocess, sys, tempfile, time, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE = os.environ.get("RAILS_BENCH_IMAGE", "clawhunt/rails-bench:8.0")


def docker(*args, check=True, timeout=180):
    r = subprocess.run(["docker", *args], text=True, capture_output=True, timeout=timeout)
    if check and r.returncode != 0:
        raise RuntimeError(f"docker {' '.join(args)} failed: {r.stdout[-500:]} {r.stderr[-500:]}")
    return r


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def ensure_image():
    r = docker("image", "inspect", IMAGE, check=False)
    if r.returncode == 0:
        return
    print(f"[setup] building {IMAGE} from Dockerfile", flush=True)
    docker("build", "-t", IMAGE, "-f", "Dockerfile", str(ROOT), timeout=600)


class Server:
    def __init__(self, target, mode):
        self.target = Path(target).resolve()
        self.mode = mode
        self.root = Path(tempfile.mkdtemp(prefix=f"verifier-{mode}-"))
        self.app = self.root / "app"
        self.data = self.root / "data"
        self.data.mkdir()
        shutil.copytree(self.target, self.app)
        for d in ("storage", "tmp/pids", "log"):
            (self.app / d).mkdir(parents=True, exist_ok=True)
        for f in (self.app / "storage").glob("*.sqlite3*"):
            f.unlink()
        self.name = f"verify-{mode}-{os.getpid()}-{int(time.time())}"
        self.port = free_port()
        seed_env = ["-e", "RAILS_ENV=production", "-e", "APP_DB_PATH=/data/app.sqlite3", "-e", f"SEED_MODE={mode}"]
        if mode == "benchmark":
            seed_env += ["-e", "SEED_PRODUCTS=4000", "-e", "SEED_CUSTOMERS=60", "-e", "SEED_ORDERS=900", "-e", "SEED_MAX_ITEMS=4"]
        fixtures = ROOT / "verifier" / "fixtures"
        docker(
            "run", "--rm",
            "-v", f"{self.app}:/app", "-v", f"{self.data}:/data",
            "-v", f"{fixtures}:/verifier-fixtures:ro", *seed_env,
            IMAGE, "bash", "-lc",
            f"bash bin/bench migrate && SEED_MODE={mode} bundle exec rails runner 'load \"/verifier-fixtures/bench_seed.rb\"'",
            timeout=240,
        )
        docker(
            "run", "-d", "--name", self.name,
            "-v", f"{self.app}:/app", "-v", f"{self.data}:/data",
            "-e", "RAILS_ENV=production", "-e", "APP_DB_PATH=/data/app.sqlite3", "-e", "RAILS_LOG_TO_STDOUT=true",
            "-p", f"127.0.0.1:{self.port}:3000",
            IMAGE, "bash", "bin/server",
        )
        self.url = f"http://127.0.0.1:{self.port}"
        deadline = time.time() + 75
        last = None
        while time.time() < deadline:
            try:
                req = urllib.request.Request(self.url + "/up")
                with urllib.request.urlopen(req, timeout=5) as r:
                    if r.status == 200:
                        return
            except Exception as e:
                last = e
            time.sleep(1)
        logs = docker("logs", "--tail", "80", self.name, check=False).stdout[-2000:]
        raise RuntimeError(f"server {self.name} did not become ready: {last}\n{logs}")

    def close(self):
        docker("rm", "-f", self.name, check=False)
        shutil.rmtree(self.root, ignore_errors=True)


class Client:
    def __init__(self, base):
        self.base = base

    def raw(self, method, path, body=None, headers=None, timeout=30):
        url = self.base + path
        data = body
        if isinstance(body, (dict, list)):
            data = json.dumps(body).encode()
            headers = {**(headers or {}), "Content-Type": "application/json"}
        req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read()
                return r.status, dict(r.headers), b, (time.perf_counter() - t0) * 1000
        except urllib.error.HTTPError as e:
            b = e.read()
            return e.code, dict(e.headers), b, (time.perf_counter() - t0) * 1000

    def json(self, method, path, body=None, expect=None):
        status, headers, b, ms = self.raw(method, path, body)
        if expect is not None and status != expect:
            raise AssertionError(f"{method} {path}: expected HTTP {expect}, got {status}: {b[:400]!r}")
        try:
            parsed = json.loads(b.decode())
        except Exception as e:
            raise AssertionError(f"{method} {path}: invalid JSON ({e}): {b[:300]!r}")
        return status, headers, parsed, ms

    def text(self, path, expect=200):
        status, headers, b, ms = self.raw("GET", path)
        if status != expect:
            raise AssertionError(f"GET {path}: expected {expect}, got {status}: {b[:300]!r}")
        return b.decode("utf-8", "ignore")


def ok(cond, msg):
    if not cond:
        raise AssertionError(msg)


def err_code(parsed):
    return parsed.get("error") if isinstance(parsed, dict) else None


def clean_html_text(s):
    return re.sub(r"<[^>]+>", " ", s)


def header(headers, name):
    lname = name.lower()
    for k, v in headers.items():
        if k.lower() == lname:
            return v
    return None


CHECKS = []


def register(name, category, needs_func=True):
    def deco(fn):
        CHECKS.append((name, category, fn, needs_func))
        return fn
    return deco


# ---------------- Functional correctness (read-only) ----------------

@register("01_products_index_contract", "functional")
def _(fn, bench):
    _, _, p, _ = fn.json("GET", "/api/products", expect=200)
    ok(p["page"] == 1 and p["per_page"] == 20 and p["total"] == 9 and p["total_pages"] == 1, f"bad page metadata: {p}")
    items = p["items"]
    ok([x["sku"] for x in items] == [f"BK-{i:04d}" for i in range(1, 10)], "active products must be sorted by sku and exclude inactive BK-0010")
    keys = {"id", "sku", "name", "category", "price_cents", "stock", "reserved", "available", "active"}
    ok(all(set(x) == keys for x in items), "product JSON keys differ")
    ok(all(x["active"] is True for x in items), "inactive products leaked")


@register("02_products_reserved_available", "functional")
def _(fn, bench):
    _, _, p, _ = fn.json("GET", "/api/products?per_page=100", expect=200)
    by = {x["id"]: x for x in p["items"]}
    expected = {1: (5, 15), 2: (1, 7), 3: (1, 49), 4: (1, 14), 5: (1, 4), 6: (0, 40), 7: (2, 10), 8: (0, 0), 9: (0, 30)}
    for pid, (reserved, available) in expected.items():
        ok(by[pid]["reserved"] == reserved, f"product {pid} reserved expected {reserved} got {by[pid]['reserved']}")
        ok(by[pid]["available"] == available, f"product {pid} available expected {available} got {by[pid]['available']}")


@register("03_products_filters_query_category", "functional")
def _(fn, bench):
    _, _, a, _ = fn.json("GET", "/api/products?q=bramble", expect=200)
    ok([x["sku"] for x in a["items"]] == ["BK-0002"], "q=bramble must find BK-0002")
    _, _, b, _ = fn.json("GET", "/api/products?q=SQLITE", expect=200)
    ok([x["sku"] for x in b["items"]] == ["BK-0006"], "q=SQLITE must be case-insensitive and find BK-0006")
    _, _, c, _ = fn.json("GET", "/api/products?category=fiction", expect=200)
    ok([x["sku"] for x in c["items"]] == ["BK-0001", "BK-0002", "BK-0008"], "category=fiction mismatch")
    ok(c["total"] == 3, "category filter total mismatch")


@register("04_products_in_stock_filter", "functional")
def _(fn, bench):
    _, _, a, _ = fn.json("GET", "/api/products?per_page=100&in_stock=true", expect=200)
    skus = [x["sku"] for x in a["items"]]
    ok(a["total"] == 8 and "BK-0008" not in skus, "in_stock=true must exclude zero-available BK-0008")
    ok("BK-0005" in skus, "in_stock=true must include available=4 BK-0005")
    _, _, b, _ = fn.json("GET", "/api/products?per_page=100&in_stock=false", expect=200)
    ok(b["total"] == 9, "in_stock=false must not filter")
    st, _, e, _ = fn.json("GET", "/api/products?in_stock=maybe", expect=422)
    ok(err_code(e) == "invalid_filter", f"wrong in_stock error: {e}")


@register("05_products_pagination_and_errors", "functional")
def _(fn, bench):
    _, _, a, _ = fn.json("GET", "/api/products?per_page=2&page=2", expect=200)
    ok([x["sku"] for x in a["items"]] == ["BK-0003", "BK-0004"], "pagination page 2 wrong")
    ok(a["page"] == 2 and a["per_page"] == 2 and a["total_pages"] == 5, "pagination metadata wrong")
    _, _, b, _ = fn.json("GET", "/api/products?per_page=2&page=5", expect=200)
    ok([x["sku"] for x in b["items"]] == ["BK-0009"], "last page wrong")
    _, _, c, _ = fn.json("GET", "/api/products?per_page=2&page=99", expect=200)
    ok(c["items"] == [], "out-of-range page must be empty")
    for q in ["page=0", "per_page=101", "page=abc", "per_page=0"]:
        _, _, e, _ = fn.json("GET", f"/api/products?{q}", expect=422)
        ok(err_code(e) == "invalid_pagination", f"{q} should raise invalid_pagination, got {e}")


@register("06_products_show_and_404", "functional")
def _(fn, bench):
    _, _, p, _ = fn.json("GET", "/api/products/5", expect=200)
    ok(p["sku"] == "BK-0005" and p["reserved"] == 1 and p["available"] == 4, "product show mismatch")
    _, _, e, _ = fn.json("GET", "/api/products/10", expect=404)
    ok(err_code(e) == "not_found", "inactive product must 404")
    _, _, e2, _ = fn.json("GET", "/api/products/9999", expect=404)
    ok(err_code(e2) == "not_found", "missing product must 404")


@register("07_orders_index_contract", "functional")
def _(fn, bench):
    _, _, p, _ = fn.json("GET", "/api/orders", expect=200)
    ok(p["page"] == 1 and p["per_page"] == 20 and p["total"] == 5 and p["total_pages"] == 1, f"orders metadata wrong: {p}")
    ok([x["id"] for x in p["items"]] == [5, 4, 3, 2, 1], "orders must be created_at desc, id desc")
    five = p["items"][0]
    ok(five["number"] == "ORD-000005" and five["item_count"] == 3 and five["total_cents"] == 5397, f"order 5 summary wrong: {five}")
    ok(five["customer"] == {"id": 3, "name": "Carla Okafor", "email": "carla.okafor@example.test"}, "order customer wrong")
    ok(five["created_at"] == "2026-02-05T16:45:00Z", f"created_at wrong: {five['created_at']}")
    ok(set(five) == {"id", "number", "customer", "status", "item_count", "total_cents", "created_at"}, "order summary keys wrong")


@register("08_orders_filters_and_errors", "functional")
def _(fn, bench):
    _, _, a, _ = fn.json("GET", "/api/orders?status=paid", expect=200)
    ok([x["id"] for x in a["items"]] == [5, 1], "status=paid mismatch")
    _, _, b, _ = fn.json("GET", "/api/orders?from=2026-02-02&to=2026-02-03", expect=200)
    ok([x["id"] for x in b["items"]] == [3, 2], "date range mismatch")
    _, _, c, _ = fn.json("GET", "/api/orders?q=Alice", expect=200)
    ok([x["id"] for x in c["items"]] == [3, 1], "q=Alice mismatch")
    _, _, d, _ = fn.json("GET", "/api/orders?q=ORD-000002", expect=200)
    ok([x["id"] for x in d["items"]] == [2], "order number search mismatch")
    _, _, e, _ = fn.json("GET", "/api/orders?q=%25", expect=200)
    ok(e["total"] == 0, "SQL wildcard q=% must be treated literally")
    for q in ["status=lost", "from=2026-13-01", "to=bad", "from=2026-02-05&to=2026-02-01", "per_page=200", "page=x"]:
        st, _, err, _ = fn.json("GET", f"/api/orders?{q}", expect=422)
        ok(err_code(err) is not None, f"{q} should return JSON error")


@register("09_orders_show_detail_and_404", "functional")
def _(fn, bench):
    _, _, o, _ = fn.json("GET", "/api/orders/1", expect=200)
    ok(o["id"] == 1 and o["number"] == "ORD-000001" and o["status"] == "paid", "order 1 identity wrong")
    ok(o["customer"] == {"id": 1, "name": "Alice Chen", "email": "alice.chen@example.test"}, "order 1 customer wrong")
    ok((o["subtotal_cents"], o["tax_cents"], o["total_cents"]) == (3597, 288, 3885), "order 1 totals wrong")
    ok(o["cancelled_at"] is None and o["created_at"] == "2026-02-01T10:00:00Z", "order 1 timestamps wrong")
    ok(len(o["items"]) == 2, "order 1 item count wrong")
    ok(o["items"][0] == {"product_id": 1, "sku": "BK-0001", "name": "Atlas of Quiet Maps", "quantity": 2, "unit_price_cents": 1299, "line_total_cents": 2598}, "order 1 item 0 wrong")
    ok(o["items"][1]["sku"] == "BK-0003" and o["items"][1]["line_total_cents"] == 999, "order 1 item 1 wrong")
    _, _, e, _ = fn.json("GET", "/api/orders/9999", expect=404)
    ok(err_code(e) == "not_found", "missing order must 404")


@register("10_reports_sales_by_category", "functional")
def _(fn, bench):
    _, _, r, _ = fn.json("GET", "/api/reports/sales_by_category?from=2026-02-01&to=2026-02-28", expect=200)
    ok(r["from"] == "2026-02-01" and r["to"] == "2026-02-28", "report dates wrong")
    expected = [
        {"category": "Fiction", "units": 3, "revenue_cents": 4197},
        {"category": "Lifestyle", "units": 2, "revenue_cents": 3798},
        {"category": "Mystery", "units": 2, "revenue_cents": 2198},
        {"category": "Technical", "units": 1, "revenue_cents": 3499},
    ]
    ok(r["categories"] == expected, f"report categories wrong: {r['categories']}")
    ok(r["total_revenue_cents"] == 13692, f"report total wrong: {r['total_revenue_cents']}")
    _, _, one, _ = fn.json("GET", "/api/reports/sales_by_category?from=2026-02-05&to=2026-02-05", expect=200)
    ok(one["categories"] == [{"category": "Lifestyle", "units": 2, "revenue_cents": 3798}, {"category": "Mystery", "units": 1, "revenue_cents": 1199}], "single-day report wrong")
    ok(one["total_revenue_cents"] == 4997, "single-day total wrong")


@register("11_reports_validation_errors", "functional")
def _(fn, bench):
    cases = [("from=bad&to=2026-02-01", "invalid_date"), ("from=2026-02-01", "invalid_date"),
             ("from=2026-02-05&to=2026-02-01", "invalid_range")]
    for q, code in cases:
        _, _, e, _ = fn.json("GET", f"/api/reports/sales_by_category?{q}", expect=422)
        ok(err_code(e) == code, f"{q}: expected {code}, got {e}")


@register("12_dashboard_html_stats", "functional")
def _(fn, bench):
    html = fn.text("/")
    ok('data-testid="stat-products">9<' in html, "dashboard product count wrong")
    ok('data-testid="stat-orders">5<' in html, "dashboard order count wrong")
    ok('data-testid="stat-revenue">$147.88<' in html, "dashboard revenue wrong")
    ok('data-testid="stat-low-stock">4<' in html, "dashboard low stock wrong")
    skus = re.findall(r'data-testid="top-product-row"[^>]*data-sku="([^"]+)"', html)
    ok(skus == ["BK-0001", "BK-0007", "BK-0002", "BK-0003", "BK-0004"], f"top products order wrong: {skus}")


@register("13_products_html_search_and_rows", "functional")
def _(fn, bench):
    html = fn.text("/products")
    ok("9 matching products" in html, "products page total text wrong")
    ok(html.count('data-testid="product-row"') == 9, "products page row count wrong")
    row = re.search(r'data-testid="product-row" data-sku="BK-0001".*?</tr>', html, re.S)
    ok(row is not None, "BK-0001 row missing")
    cells = [clean_html_text(c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row.group(0), re.S)]
    ok(cells[0] == "BK-0001" and cells[5] == "5" and cells[6] == "15", f"BK-0001 reserved/available cells wrong: {cells}")
    one = fn.text("/products?q=bramble")
    ok("1 matching products" in one and one.count('data-testid="product-row"') == 1 and 'data-sku="BK-0002"' in one, "search page q=bramble wrong")
    fic = fn.text("/products?category=Fiction")
    ok("3 matching products" in fic and fic.count('data-testid="product-row"') == 3, "category page wrong")
    ok('value="Fiction" selected' in fic, "selected category option missing")


@register("14_orders_html_list_and_detail", "functional")
def _(fn, bench):
    html = fn.text("/orders")
    ok("5 orders" in html, "orders page count text wrong")
    ids = re.findall(r'data-testid="order-row" data-order-id="(\d+)"', html)
    ok(ids == ["5", "4", "3", "2", "1"], f"orders page order wrong: {ids}")
    detail = fn.text("/orders/5")
    ok("Carla Okafor" in detail and 'data-testid="order-total">$53.97<' in detail, "order 5 detail totals/customer wrong")
    ok(detail.count('data-testid="order-item-row"') == 2, "order 5 item rows wrong")
    ok('data-product-sku="BK-0005"' in detail and 'data-product-sku="BK-0007"' in detail, "order 5 item SKUs wrong")
    d1 = fn.text("/orders/1")
    ok("Alice Chen" in d1 and 'data-testid="order-total">$38.85<' in d1, "order 1 detail wrong")
    ok(d1.count('data-testid="order-item-row"') == 2, "order 1 item rows wrong")


@register("15_order_detail_html_render", "functional")
def _(fn, bench):
    d1 = fn.text("/orders/1")
    ok('data-product-sku="BK-0001"' in d1 and 'data-product-sku="BK-0003"' in d1, "order 1 detail items wrong")
    ok("$38.85" in clean_html_text(d1), "order 1 total missing")


# ---------------- Validation (no writes) ----------------

@register("16_order_create_validation_errors", "validation")
def _(fn, bench):
    valid_item = [{"product_id": 1, "quantity": 1}]
    cases = [
        ({"customer_id": 999, "items": valid_item}, "customer_not_found"),
        ({"customer_id": 1, "items": []}, "items_required"),
        ({"customer_id": 1, "items": "x"}, "items_required"),
        ({"customer_id": 1, "items": ["x"]}, "invalid_item"),
        ({"customer_id": 1, "items": [{"product_id": 0, "quantity": 1}]}, "invalid_item"),
        ({"customer_id": 1, "items": [{"product_id": 1, "quantity": 0}]}, "invalid_quantity"),
        ({"customer_id": 1, "items": [{"product_id": 1, "quantity": 1}, {"product_id": 1, "quantity": 2}]}, "duplicate_product"),
        ({"customer_id": 1, "items": [{"product_id": 999, "quantity": 1}]}, "product_not_found"),
        ({"customer_id": 1, "items": [{"product_id": 10, "quantity": 1}]}, "product_unavailable"),
        ({"customer_id": 1, "items": [{"product_id": 8, "quantity": 1}]}, "insufficient_stock"),
        ({"customer_id": 1, "items": [{"product_id": 5, "quantity": 5}]}, "insufficient_stock"),
    ]
    for payload, code in cases:
        _, _, e, _ = fn.json("POST", "/api/orders", payload, expect=422)
        ok(err_code(e) == code, f"payload {payload} expected {code} got {e}")


@register("17_malformed_json_and_health", "validation")
def _(fn, bench):
    st, _, b, _ = fn.raw("POST", "/api/orders", b"{bad", headers={"Content-Type": "application/json"})
    ok(st == 400, f"malformed JSON should be 400, got {st}")
    e = json.loads(b.decode())
    ok(err_code(e) == "invalid_json", f"malformed JSON error code wrong: {e}")
    _, _, e2, _ = fn.json("POST", "/api/orders", [1, 2], expect=400)
    ok(err_code(e2) == "invalid_json", "JSON array body must be invalid_json")
    st, _, _, _ = fn.raw("GET", "/up")
    ok(st == 200, f"/up health check expected 200, got {st}")


@register("18_error_envelopes_and_content_types", "validation")
def _(fn, bench):
    _, _, e, _ = fn.json("GET", "/api/products/999", expect=404)
    ok(e == {"error": "not_found", "message": "Resource not found"}, f"404 envelope wrong: {e}")
    _, _, e2, _ = fn.json("GET", "/api/orders?status=lost", expect=422)
    ok(set(e2) == {"error", "message"} and e2["error"] == "invalid_status", f"422 envelope wrong: {e2}")
    _, headers, _, _ = fn.json("GET", "/api/products", expect=200)
    ok("application/json" in (header(headers, "Content-Type") or ""), "products API must return application/json")


# ---------------- Mutating correctness ----------------

@register("19_order_create_persists_and_reserves", "mutation")
def _(fn, bench):
    payload = {"customer_id": 1, "items": [{"product_id": 1, "quantity": 1}, {"product_id": 6, "quantity": 2}]}
    st, _, order, _ = fn.json("POST", "/api/orders", payload, expect=201)
    ok(order["id"] == 6 and order["number"] == "ORD-000006" and order["status"] == "pending", f"created order identity wrong: {order}")
    ok((order["subtotal_cents"], order["tax_cents"], order["total_cents"]) == (6897, 552, 7449), "created order totals wrong")
    ok(len(order["items"]) == 2 and order["items"][0]["sku"] == "BK-0001" and order["items"][1]["sku"] == "BK-0006", "created order items wrong")
    _, _, p1, _ = fn.json("GET", "/api/products/1", expect=200)
    _, _, p6, _ = fn.json("GET", "/api/products/6", expect=200)
    ok(p1["reserved"] == 6 and p1["available"] == 14, f"product 1 reservation wrong: {p1}")
    ok(p6["reserved"] == 2 and p6["available"] == 38, f"product 6 reservation wrong: {p6}")
    _, _, listed, _ = fn.json("GET", "/api/orders", expect=200)
    ok(listed["total"] == 6 and listed["items"][0]["id"] == 6, "created order not visible in list")


@register("20_order_status_transitions_and_cancel", "mutation")
def _(fn, bench):
    _, _, a, _ = fn.json("PATCH", "/api/orders/6/status", {"status": "paid"}, expect=200)
    ok(a["status"] == "paid", "pending->paid failed")
    _, _, b, _ = fn.json("PATCH", "/api/orders/6/status", {"status": "shipped"}, expect=200)
    ok(b["status"] == "shipped", "paid->shipped failed")
    _, _, e, _ = fn.json("PATCH", "/api/orders/6/status", {"status": "paid"}, expect=422)
    ok(err_code(e) == "invalid_transition", "shipped->paid must be invalid_transition")
    _, _, bad, _ = fn.json("PATCH", "/api/orders/6/status", {"status": "lost"}, expect=422)
    ok(err_code(bad) == "invalid_status", "invalid target must be invalid_status")
    _, _, o7, _ = fn.json("POST", "/api/orders", {"customer_id": 2, "items": [{"product_id": 3, "quantity": 1}]}, expect=201)
    ok(o7["id"] == 7, "expected order id 7")
    _, _, c, _ = fn.json("PATCH", "/api/orders/7/status", {"status": "cancelled"}, expect=200)
    ok(c["status"] == "cancelled" and c["cancelled_at"] is not None, "cancel must set cancelled_at")
    _, _, e2, _ = fn.json("PATCH", "/api/orders/7/status", {"status": "paid"}, expect=422)
    ok(err_code(e2) == "invalid_transition", "cancelled->paid must be invalid_transition")
    _, _, p3, _ = fn.json("GET", "/api/products/3", expect=200)
    ok(p3["reserved"] == 1 and p3["available"] == 49, f"cancelled order must release reservation: {p3}")


# ---------------- Page-API linkage ----------------

@register("21_api_create_visible_on_orders_page", "linkage")
def _(fn, bench):
    _, _, o, _ = fn.json("POST", "/api/orders", {"customer_id": 3, "items": [{"product_id": 4, "quantity": 1}]}, expect=201)
    oid = o["id"]
    ok(oid == 8 and o["status"] == "pending", f"expected order 8: {o}")
    html = fn.text("/orders")
    first = re.search(r'data-testid="order-row" data-order-id="(\d+)"', html)
    ok(first and first.group(1) == str(oid), f"new order should be first row, got {first.group(1) if first else None}")
    ok(f"ORD-{oid:06d}" in html and "Carla Okafor" in html, "new order number/customer not on orders page")


@register("22_api_create_updates_products_page", "linkage")
def _(fn, bench):
    _, _, before, _ = fn.json("GET", "/api/products/4", expect=200)
    _, _, created, _ = fn.json("POST", "/api/orders", {"customer_id": 1, "items": [{"product_id": 4, "quantity": 1}]}, expect=201)
    after = fn.json("GET", "/api/products/4", expect=200)[2]
    ok(after["reserved"] == before["reserved"] + 1, f"product 4 reserved should increase by 1: before={before['reserved']} after={after['reserved']}")
    ok(after["available"] == after["stock"] - after["reserved"], "available must equal stock - reserved")
    html = fn.text("/products?q=Data")
    row = re.search(r'data-testid="product-row" data-sku="BK-0004".*?</tr>', html, re.S)
    ok(row is not None, "BK-0004 not found on products page")
    cells = [clean_html_text(c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row.group(0), re.S)]
    ok(cells[0] == "BK-0004" and cells[5] == str(after["reserved"]) and cells[6] == str(after["available"]), f"products page reservation not refreshed: {cells}")


@register("23_api_status_reflected_on_order_page", "linkage")
def _(fn, bench):
    _, _, o, _ = fn.json("PATCH", "/api/orders/8/status", {"status": "paid"}, expect=200)
    ok(o["status"] == "paid", "order 8 pending->paid failed")
    html = fn.text("/orders/8")
    ok('class="badge paid">paid</span>' in html, "order 8 page did not show paid badge")
    ok('data-testid="order-total">$37.79<' in html, "order 8 total should be 3499 + tax 280 = $37.79")


@register("24_paid_order_updates_dashboard_and_report", "linkage")
def _(fn, bench):
    html_before = fn.text("/")
    m = re.search(r'data-testid="stat-revenue">\$([0-9]+\.[0-9]{2})<', html_before)
    ok(m, "dashboard revenue not found before")
    before_cents = int(round(float(m.group(1)) * 100))
    _, _, order, _ = fn.json("POST", "/api/orders", {"customer_id": 2, "items": [{"product_id": 9, "quantity": 1}]}, expect=201)
    oid = order["id"]
    _, _, paid, _ = fn.json("PATCH", f"/api/orders/{oid}/status", {"status": "paid"}, expect=200)
    ok(paid["status"] == "paid", "new order could not be paid")
    # product 9 price 1399; tax=(1399*8+50)//100=112; total=1511
    html_after = fn.text("/")
    m2 = re.search(r'data-testid="stat-revenue">\$([0-9]+\.[0-9]{2})<', html_after)
    ok(m2, "dashboard revenue not found after")
    after_cents = int(round(float(m2.group(1)) * 100))
    ok(after_cents - before_cents == 1511, f"dashboard revenue delta expected 1511, got {after_cents - before_cents}")
    _, _, r, _ = fn.json("GET", "/api/reports/sales_by_category?from=2026-12-01&to=2026-12-31", expect=200)
    ok(r["total_revenue_cents"] >= 1399, f"report did not include new paid order: {r}")


# ---------------- Performance (benchmark server) ----------------

def measure(client, path, samples=5, warmups=2):
    for _ in range(warmups):
        client.raw("GET", path, timeout=60)
    times, sqls, status, size = [], [], None, 0
    for _ in range(samples):
        status, headers, body, ms = client.raw("GET", path, timeout=60)
        times.append(ms)
        size = len(body)
        raw = header(headers, "X-Sql-Count")
        if raw is not None:
            try:
                sqls.append(int(raw))
            except ValueError:
                pass
    times.sort()
    p95 = times[min(len(times) - 1, int(round(0.95 * (len(times) - 1))))]
    return {"status": status, "p95_ms": p95, "median_ms": times[len(times)//2], "sql_max": max(sqls) if sqls else None, "bytes": size, "raw_times": [round(t, 1) for t in times]}


def assert_perf(client, path, p95_limit=300, sql_limit=10, needle=None, body_check=None):
    r = measure(client, path)
    ok(r["status"] == 200, f"{path} status {r['status']}")
    ok(r["bytes"] > 200, f"{path} returned only {r['bytes']} bytes")
    ok(r["sql_max"] is not None, f"{path} missing X-Sql-Count header")
    ok(r["sql_max"] <= sql_limit, f"{path} SQL count {r['sql_max']} exceeds {sql_limit} (times={r['raw_times']}ms)")
    ok(r["p95_ms"] <= p95_limit, f"{path} p95 {r['p95_ms']:.1f}ms exceeds {p95_limit}ms (times={r['raw_times']}ms)")
    if needle is not None:
        status, headers, body, _ = client.raw("GET", path)
        ok(needle in body.decode("utf-8", "ignore"), f"{path} response missing expected content {needle!r}")
    result = f"{path} p95={r['p95_ms']:.1f}ms sql<={r['sql_max']} bytes={r['bytes']}"
    print("    PERF", result, flush=True)
    return result


@register("25_perf_products_list", "performance", needs_func=False)
def _(fn, bench):
    _, _, all_products, _ = bench.json("GET", "/api/products?per_page=1", expect=200)
    ok(all_products["total"] == 4000, f"benchmark seed product count wrong: {all_products['total']}")
    _, _, all_orders, _ = bench.json("GET", "/api/orders?per_page=1", expect=200)
    ok(all_orders["total"] == 900, f"benchmark seed order count wrong: {all_orders['total']}")
    assert_perf(bench, "/api/products?per_page=20", 300, 8)


@register("26_perf_products_in_stock", "performance", needs_func=False)
def _(fn, bench):
    assert_perf(bench, "/api/products?per_page=20&in_stock=true", 300, 8)


@register("27_perf_orders_filtered", "performance", needs_func=False)
def _(fn, bench):
    assert_perf(bench, "/api/orders?per_page=20&status=paid&from=2026-02-01&to=2026-04-30&q=synthetic", 300, 8)


@register("28_perf_sales_report", "performance", needs_func=False)
def _(fn, bench):
    assert_perf(bench, "/api/reports/sales_by_category?from=2026-01-01&to=2026-06-30", 300, 5)


@register("29_perf_dashboard", "performance", needs_func=False)
def _(fn, bench):
    assert_perf(bench, "/", 300, 12, needle='data-testid="stat-products"')


@register("30_perf_products_html", "performance", needs_func=False)
def _(fn, bench):
    assert_perf(bench, "/products?q=synthetic&category=Fiction", 300, 10, needle='data-testid="product-row"')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default=str(ROOT / "reference_solution"))
    ap.add_argument("--functional-url")
    ap.add_argument("--benchmark-url")
    ap.add_argument("--only", default="", help="comma-separated case-insensitive substrings of check names")
    ap.add_argument("--json-out")
    args = ap.parse_args()
    ensure_image()
    filters = [x.strip().lower() for x in args.only.split(",") if x.strip()]
    selected = [c for c in CHECKS if not filters or any(f in c[0].lower() for f in filters)]
    need_func = any(c[3] for c in selected)
    need_bench = any(not c[3] for c in selected)
    servers = []
    fn_client = Client(args.functional_url) if args.functional_url else None
    bench_client = Client(args.benchmark_url) if args.benchmark_url else None
    try:
        if need_func and fn_client is None:
            s = Server(args.target, "functional"); servers.append(s); fn_client = Client(s.url)
        if need_bench and bench_client is None:
            s = Server(args.target, "benchmark"); servers.append(s); bench_client = Client(s.url)
        results = []
        for name, cat, func, needs_func in selected:
            t0 = time.perf_counter()
            try:
                func(fn_client if needs_func else None, bench_client)
                status, detail = "PASS", ""
            except Exception as e:
                status, detail = "FAIL", f"{type(e).__name__}: {e}"
            ms = (time.perf_counter() - t0) * 1000
            results.append({"name": name, "category": cat, "status": status, "detail": detail, "duration_ms": round(ms, 1)})
            print(f"[{status}] {name} ({cat}, {ms:.0f}ms){' :: ' + detail if detail else ''}", flush=True)
        passed = sum(1 for r in results if r["status"] == "PASS")
        print(f"\nSUMMARY: {passed}/{len(results)} passed")
        if args.json_out:
            Path(args.json_out).write_text(json.dumps({"target": args.target, "results": results, "passed": passed, "total": len(results)}, ensure_ascii=False, indent=2))
        return 0 if passed == len(results) else 1
    finally:
        for s in servers:
            s.close()


if __name__ == "__main__":
    sys.exit(main())
