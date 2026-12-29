#!/usr/bin/env python3
"""Build a behaviorally equivalent Rails implementation with different internals and run the full verifier."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / "reference_solution"
VERIFIER = ROOT / "verifier" / "run_verifier.py"
LOG = ROOT / "evidence" / "logs" / "equivalence_variant_full.log"


def main():
    base = Path(tempfile.mkdtemp(prefix="rails-equivalence-"))
    target = base / "equivalent"
    try:
        shutil.copytree(REF, target, ignore=shutil.ignore_patterns("storage", "tmp", "log"))
        for d in ("storage", "tmp/pids", "log"):
            (target / d).mkdir(parents=True, exist_ok=True)
        # Different internal SQL/pluck implementation with identical external behavior.
        p = target / "app/models/product.rb"
        s = p.read_text()
        old = """    OrderItem.joins(:order)
             .where(product_id: ids, orders: { status: OPEN_ORDER_STATUSES })
             .group(:product_id)
             .sum(:quantity)"""
        new = """    OrderItem.joins(:order)
             .where(product_id: ids, orders: { status: OPEN_ORDER_STATUSES })
             .group(:product_id)
             .pluck(:product_id, Arel.sql("SUM(order_items.quantity)"))
             .to_h { |pid, qty| [ pid.to_i, qty.to_i ] }"""
        assert old in s
        p.write_text(s.replace(old, new, 1))

        d = target / "app/controllers/dashboard_controller.rb"
        s = d.read_text()
        old2 = "@revenue_cents = Order.where(status: paid_statuses).sum(:total_cents)"
        new2 = "@revenue_cents = Order.where(status: paid_statuses).pluck(:total_cents).sum"
        assert old2 in s
        d.write_text(s.replace(old2, new2, 1))

        pc = target / "app/controllers/products_controller.rb"
        s = pc.read_text()
        old3 = "scope = Product.where(active: true)"
        new3 = 'scope = Product.where("active = 1")'
        assert old3 in s
        pc.write_text(s.replace(old3, new3, 1))

        r = subprocess.run([sys.executable, str(VERIFIER), "--target", str(target)], cwd=ROOT, text=True, capture_output=True, timeout=600)
        LOG.parent.mkdir(parents=True, exist_ok=True)
        LOG.write_text((r.stdout or "") + (r.stderr or ""))
        print(f"equivalence exit={r.returncode} log={LOG}")
        if r.returncode != 0:
            print((r.stdout or "")[-1500:])
            raise SystemExit(1)
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    main()
