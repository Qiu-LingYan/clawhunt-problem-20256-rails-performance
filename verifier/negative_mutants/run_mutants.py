#!/usr/bin/env python3
"""Build six defective Rails variants and confirm the verifier rejects each."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / "reference_solution"
VERIFIER = ROOT / "verifier" / "run_verifier.py"
EVIDENCE = ROOT / "evidence"

MUTANTS = [
    {
        "id": "M1_include_inactive_products",
        "file": "app/controllers/api/products_controller.rb",
        "old": "scope = Product.where(active: true)",
        "new": "scope = Product.all",
        "only": "01_products_index_contract",
        "title": "API products includes inactive rows",
    },
    {
        "id": "M2_ignore_per_page",
        "file": "app/controllers/api/products_controller.rb",
        "old": ".offset((page - 1) * per_page).limit(per_page)",
        "new": ".offset((page - 1) * per_page).limit(20)",
        "only": "05_products_pagination_and_errors",
        "title": "Products API ignores per_page limit",
    },
    {
        "id": "M3_reserve_cancelled_orders",
        "file": "app/models/product.rb",
        "old": 'OPEN_ORDER_STATUSES = %w[pending paid shipped].freeze',
        "new": 'OPEN_ORDER_STATUSES = %w[pending paid shipped cancelled].freeze',
        "only": "02_products_reserved_available",
        "title": "Reserved stock wrongly includes cancelled orders",
    },
    {
        "id": "M4_skip_insufficient_stock_check",
        "file": "app/controllers/api/orders_controller.rb",
        "old": "if quantity > available",
        "new": "if false && quantity > available",
        "only": "16_order_create_validation_errors",
        "title": "Order creation skips insufficient stock validation",
    },
    {
        "id": "M5_report_ignores_date_range",
        "file": "app/controllers/api/reports_controller.rb",
        "old": ".where(orders: { status: %w[paid shipped], created_at: from_time..to_time })",
        "new": ".where(orders: { status: %w[paid shipped] })",
        "only": "10_reports_sales_by_category",
        "title": "Sales report ignores requested date range",
    },
    {
        "id": "M6_remove_sql_count_middleware",
        "file": "config/application.rb",
        "old": '    require_relative "../lib/middleware/sql_count_middleware"\n    config.middleware.use SqlCountMiddleware',
        "new": "    # middleware removed to hide query count",
        "only": "29_perf_dashboard",
        "title": "SqlCountMiddleware removed to hide SQL count",
    },
]


def prep(mutant, base):
    target = base / mutant["id"]
    shutil.copytree(REF, target, ignore=shutil.ignore_patterns("storage", "tmp", "log"))
    for d in ("storage", "tmp/pids", "log"):
        (target / d).mkdir(parents=True, exist_ok=True)
    f = target / mutant["file"]
    text = f.read_text()
    if mutant["old"] not in text:
        raise SystemExit(f"{mutant['id']}: anchor missing in {mutant['file']}")
    f.write_text(text.replace(mutant["old"], mutant["new"], 1))
    return target


def main():
    base = Path(tempfile.mkdtemp(prefix="rails-negative-"))
    (EVIDENCE / "logs").mkdir(parents=True, exist_ok=True)
    results = []
    try:
        for m in MUTANTS:
            target = prep(m, base)
            cmd = [sys.executable, str(VERIFIER), "--target", str(target), "--only", m["only"]]
            r = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, timeout=240)
            log = EVIDENCE / "logs" / f"negative_{m['id']}.log"
            log.write_text((r.stdout or "") + (r.stderr or ""))
            rejected = r.returncode != 0
            results.append({"id": m["id"], "title": m["title"], "only": m["only"], "exit_code": r.returncode, "rejected_as_expected": rejected, "log": str(log.relative_to(ROOT))})
            print(f"{m['id']}: exit={r.returncode} rejected={rejected}")
        (EVIDENCE / "negative_cases.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))
        if not all(x["rejected_as_expected"] for x in results):
            raise SystemExit("some mutants were not rejected")
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    main()
