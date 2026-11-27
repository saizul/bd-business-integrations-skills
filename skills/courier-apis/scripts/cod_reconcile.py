#!/usr/bin/env python3
"""Reconcile a courier COD (cash on delivery) settlement CSV against your orders CSV.

Works with Pathao, Steadfast, RedX, Paperfly, eCourier or any courier export: column
names are detected from common variants (invoice / merchant_order_id, collected_amount /
cash_collection, delivery_charge / delivery_fee, cod_charge / cod_fee, payout /
net_payable, status) or set with --col. Amounts are compared as decimals.

Findings:
  unknown_order          settlement row whose order id is not in your orders
  duplicate              same order settled more than once
  cod_mismatch           delivered but collected amount differs from the order's COD amount
  partial_delivery       partially delivered: collected less than COD (check returned items)
  returned_with_cash     returned/cancelled but cash was collected
  payout_math            payout != collected - delivery charge - COD charge
  cod_fee_mismatch       COD charge differs from --cod-fee-rate x collected
  delivery_charge_mismatch  charge differs from the order's expected delivery charge
  missing_in_settlement  order shipped/delivered but not in this settlement (maybe next cycle)

Examples:
  cod_reconcile.py --orders orders.csv --settlement steadfast-2026-11-20.csv
  cod_reconcile.py --orders orders.csv --settlement pathao.csv --col order="Merchant Order ID" \
      --cod-fee-rate 0.01 --json --out-csv recon.csv

Exit codes: 0 = everything matched, 1 = findings (errors or warnings), 2 = input error.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from decimal import Decimal, InvalidOperation

SETTLEMENT_ALIASES = {
    "order": [
        "invoice",
        "merchant_order_id",
        "order_id",
        "invoice_id",
        "merchant_invoice_id",
        "merchant_invoice",
        "order",
    ],
    "consignment": ["consignment_id", "tracking_code", "tracking_id", "tracking_number", "parcel_id", "cid"],
    "status": ["status", "delivery_status", "order_status", "parcel_status"],
    "collected": ["collected_amount", "cash_collection", "cod_collected", "collected", "amount_collected"],
    "delivery_charge": ["delivery_charge", "delivery_fee", "shipping_charge", "charge"],
    "cod_charge": ["cod_charge", "cod_fee", "cash_collection_charge", "cod_commission"],
    "payout": ["payout", "net_payable", "payable", "paid_amount", "merchant_payable", "net_amount"],
}
ORDER_ALIASES = {
    "order": ["order_id", "invoice", "order_number", "id"],
    "cod": ["cod_amount", "amount_to_collect", "collect_amount", "total", "order_total"],
    "status": ["status", "order_status", "fulfillment_status"],
    "delivery_charge": ["delivery_charge", "shipping_charge", "shipping"],
}
DELIVERED = {"delivered", "delivered_approval_pending", "completed", "paid"}
PARTIAL = {"partial_delivered", "partially_delivered", "partial", "partial_delivered_approval_pending"}
RETURNED = {"returned", "return", "cancelled", "canceled", "cancelled_approval_pending", "paid_return", "rto"}
SHIPPED_ORDER = {"shipped", "in_transit", "delivered", "completed", "fulfilled", "handed_to_courier"}


def norm_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(h).strip().lower()).strip("_")


def norm_status(s: str) -> str:
    return norm_header(s or "")


def detect(fields: list[str], aliases: dict, overrides: dict) -> dict:
    by_norm = {norm_header(f): f for f in fields}
    mapping = {}
    for logical, names in aliases.items():
        if logical in overrides:
            want = overrides[logical]
            if want not in fields:
                raise ValueError(f"column {want!r} (for {logical}) not found; have {fields}")
            mapping[logical] = want
            continue
        for n in names:
            if n in by_norm:
                mapping[logical] = by_norm[n]
                break
    return mapping


def money(value) -> Decimal | None:
    if value is None:
        return None
    text = re.sub(r"[^\d.\-]", "", str(value).translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")))
    if text in ("", "-", "."):
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def read_csv(path: str) -> tuple[list[str], list[dict]]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError(f"{path}: empty CSV")
        return list(reader.fieldnames), list(reader)


def finding(code, severity, order, message, **extra) -> dict:
    return {"code": code, "severity": severity, "order": order, "message": message, **extra}


def reconcile(
    orders: list[dict],
    omap: dict,
    rows: list[dict],
    smap: dict,
    cod_fee_rate: Decimal | None = None,
    tolerance: Decimal = Decimal("1"),
) -> tuple[list[dict], dict]:
    for need in ("order", "cod"):
        if need not in omap:
            raise ValueError(f"orders CSV: no column for {need!r}; use --order-col {need}=NAME")
    for need in ("order", "collected"):
        if need not in smap:
            raise ValueError(f"settlement CSV: no column for {need!r}; use --col {need}=NAME")
    by_order = {}
    for o in orders:
        oid = str(o.get(omap["order"], "")).strip()
        if oid:
            by_order[oid] = o
    out: list[dict] = []
    seen: dict[str, int] = {}
    totals = {k: Decimal(0) for k in ("expected_cod", "collected", "delivery_charge", "cod_charge", "payout")}
    for line, row in enumerate(rows, start=2):
        oid = str(row.get(smap["order"], "")).strip()
        cid = str(row.get(smap.get("consignment", ""), "") or "").strip()
        status = norm_status(row.get(smap.get("status", ""), "") or "")
        collected = money(row.get(smap["collected"])) or Decimal(0)
        dcharge = money(row.get(smap.get("delivery_charge", ""))) or Decimal(0)
        ccharge = money(row.get(smap.get("cod_charge", ""))) or Decimal(0)
        payout = money(row.get(smap.get("payout", ""))) if "payout" in smap else None
        totals["collected"] += collected
        totals["delivery_charge"] += dcharge
        totals["cod_charge"] += ccharge
        if payout is not None:
            totals["payout"] += payout
        ref = {"line": line, "consignment": cid or None}
        if oid in seen:
            out.append(finding("duplicate", "error", oid, f"settled again (first on line {seen[oid]})", **ref))
            continue
        seen[oid] = line
        order = by_order.get(oid)
        if order is None:
            out.append(finding("unknown_order", "error", oid or "-", "not in orders CSV", **ref))
            continue
        expected = money(order.get(omap["cod"])) or Decimal(0)
        totals["expected_cod"] += expected
        if status in RETURNED:
            if collected > 0:
                out.append(
                    finding("returned_with_cash", "error", oid, f"status {status} but {collected} collected", **ref)
                )
            elif dcharge > 0:
                out.append(finding("return_charge", "info", oid, f"returned; charge {dcharge} deducted", **ref))
        elif status in PARTIAL:
            out.append(
                finding(
                    "partial_delivery",
                    "warning",
                    oid,
                    f"partial delivery: collected {collected} of {expected}; check returned items",
                    **ref,
                )
            )
        elif collected != expected and (status in DELIVERED or not status):
            out.append(finding("cod_mismatch", "error", oid, f"collected {collected}, order COD is {expected}", **ref))
        if payout is not None:
            want = collected - dcharge - ccharge
            if abs(payout - want) > tolerance:
                out.append(
                    finding(
                        "payout_math",
                        "error",
                        oid,
                        f"payout {payout} != collected {collected} - delivery {dcharge} - COD charge {ccharge}"
                        f" = {want}",
                        **ref,
                    )
                )
        if cod_fee_rate is not None and collected > 0 and "cod_charge" in smap:
            want_fee = (collected * cod_fee_rate).quantize(Decimal("0.01"))
            if abs(ccharge - want_fee) > tolerance:
                out.append(
                    finding(
                        "cod_fee_mismatch",
                        "warning",
                        oid,
                        f"COD charge {ccharge}, contract rate gives {want_fee}",
                        **ref,
                    )
                )
        if "delivery_charge" in omap and "delivery_charge" in smap:
            exp_dc = money(order.get(omap["delivery_charge"]))
            if exp_dc is not None and abs(exp_dc - dcharge) > tolerance:
                out.append(
                    finding(
                        "delivery_charge_mismatch",
                        "warning",
                        oid,
                        f"delivery charge {dcharge}, expected {exp_dc}",
                        **ref,
                    )
                )
    if "status" in omap:
        for oid, order in by_order.items():
            if oid not in seen and norm_status(order.get(omap["status"], "")) in SHIPPED_ORDER:
                cod = money(order.get(omap["cod"])) or Decimal(0)
                out.append(
                    finding(
                        "missing_in_settlement",
                        "warning",
                        oid,
                        f"order is {norm_status(order.get(omap['status'], ''))} with COD {cod}"
                        " but not in this settlement",
                    )
                )
    summary = {k: str(v) for k, v in totals.items()}
    summary["rows"] = len(rows)
    summary["expected_payout"] = str(totals["collected"] - totals["delivery_charge"] - totals["cod_charge"])
    return out, summary


def parse_cols(values: list[str]) -> dict:
    out = {}
    for v in values:
        if "=" not in v:
            raise ValueError(f"--col expects logical=Column Name, got {v!r}")
        k, name = v.split("=", 1)
        out[k.strip()] = name
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Reconcile a courier COD settlement CSV against an orders CSV (offline).",
        epilog="Logical columns: settlement "
        + ", ".join(SETTLEMENT_ALIASES)
        + "; orders "
        + ", ".join(ORDER_ALIASES)
        + ". Exit 0 = matched, 1 = findings, 2 = error.",
    )
    p.add_argument("--orders", required=True, help="orders CSV (order id, COD amount, optional status)")
    p.add_argument("--settlement", required=True, help="courier settlement / payment report CSV")
    p.add_argument("--col", action="append", default=[], help="settlement column override, e.g. order=Invoice")
    p.add_argument("--order-col", action="append", default=[], help="orders column override, e.g. cod=Total")
    p.add_argument("--cod-fee-rate", help="contract COD charge rate, e.g. 0.01 for 1%%")
    p.add_argument("--tolerance", default="1", help="allowed difference in Taka (default 1)")
    p.add_argument("--out-csv", help="write findings as CSV")
    p.add_argument("--json", action="store_true", help="print JSON")
    args = p.parse_args(argv)
    try:
        ofields, orders = read_csv(args.orders)
        sfields, rows = read_csv(args.settlement)
        omap = detect(ofields, ORDER_ALIASES, parse_cols(args.order_col))
        smap = detect(sfields, SETTLEMENT_ALIASES, parse_cols(args.col))
        rate = Decimal(args.cod_fee_rate) if args.cod_fee_rate else None
        findings, summary = reconcile(orders, omap, rows, smap, rate, Decimal(args.tolerance))
    except (OSError, ValueError, InvalidOperation, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.out_csv:
        with open(args.out_csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["severity", "code", "order", "consignment", "line", "message"])
            w.writeheader()
            for f in findings:
                w.writerow({k: f.get(k, "") for k in w.fieldnames})
    problems = [f for f in findings if f["severity"] in ("error", "warning")]
    if args.json:
        print(json.dumps({"ok": not problems, "summary": summary, "columns": smap, "findings": findings}, indent=2))
    else:
        for f in findings:
            line = f" (line {f['line']})" if f.get("line") else ""
            print(f"[{f['severity'].upper()}] {f['code']} {f['order']}{line}: {f['message']}")
        s = summary
        print(
            f"\n{s['rows']} settlement rows: expected COD {s['expected_cod']}, collected {s['collected']}, "
            f"delivery {s['delivery_charge']}, COD charge {s['cod_charge']}, payout {s['payout']} "
            f"(computed {s['expected_payout']})"
        )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
