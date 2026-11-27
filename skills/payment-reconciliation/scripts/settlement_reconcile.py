#!/usr/bin/env python3
"""Match a payment gateway settlement report (bKash, Nagad, SSLCommerz, card acquirer...) to orders.

Settlement CSV: one row per transaction with transaction id, order/invoice id, type
(payment / refund / chargeback), gross, fee, net and optional currency. Orders CSV:
order id, amount, status, optional gateway transaction id and refunded amount. Column
names are detected from common variants or set with --col / --order-col.

Findings:
  unmatched_transaction   settlement row that matches no order (by txn id, then order id)
  duplicate_payment       more than one payment for the same order (customer charged twice?)
  duplicate_transaction   same transaction id listed twice
  amount_mismatch         payment gross differs from the order amount
  order_amount_invalid    order amount missing or not a number
  net_math                net != gross - fee
  fee_mismatch            fee differs from --fee-rate x gross (+ --fee-fixed)
  status_mismatch         money received but order not marked paid / refunded order without refund row
  refund_mismatch         refunds in the report differ from the order's refunded amount
  currency_mismatch       currency differs from --currency
  missing_settlement      paid order with no settlement row (check --since/--until window)

Examples:
  settlement_reconcile.py --orders orders.csv --settlement bkash-2026-11.csv --fee-rate 0.015
  settlement_reconcile.py --orders orders.csv --settlement sslcz.csv --col order="Tran ID" --json \
      --bank-deposit 452310.75

Exit codes: 0 = everything matched, 1 = findings, 2 = input error.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from decimal import Decimal, InvalidOperation

SETTLEMENT_ALIASES = {
    "txn": ["trx_id", "trxid", "transaction_id", "txn_id", "bank_tran_id", "payment_ref_id", "reference", "txn"],
    "order": ["merchant_invoice_number", "invoice", "order_id", "tran_id", "merchant_order_id", "invoice_no", "order"],
    "type": ["type", "transaction_type", "txn_type", "trx_type"],
    "gross": ["gross", "amount", "gross_amount", "transaction_amount", "trx_amount"],
    "fee": ["fee", "charge", "commission", "mdr", "service_charge", "gateway_fee"],
    "net": ["net", "net_amount", "settled_amount", "store_amount", "payable"],
    "currency": ["currency", "currency_code"],
    "date": ["date", "transaction_date", "trx_date", "tran_date", "settlement_date", "created_at"],
}
ORDER_ALIASES = {
    "order": ["order_id", "invoice", "order_number", "id"],
    "amount": ["amount", "total", "order_total", "grand_total"],
    "status": ["status", "payment_status", "financial_status"],
    "txn": ["gateway_txn_id", "trx_id", "transaction_id", "payment_reference"],
    "refunded": ["refunded_amount", "refunded", "refund_amount"],
}
PAID = {"paid", "completed", "complete", "processing", "fulfilled", "shipped", "delivered"}
REFUNDED = {"refunded", "partially_refunded", "partial_refund"}
REFUND_TYPES = {"refund", "reversal", "chargeback", "refunded", "dispute"}


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(s or "").strip().lower()).strip("_")


def detect(fields: list[str], aliases: dict, overrides: dict) -> dict:
    by_norm = {norm(f): f for f in fields}
    mapping = {}
    for logical, names in aliases.items():
        if logical in overrides:
            if overrides[logical] not in fields:
                raise ValueError(f"column {overrides[logical]!r} (for {logical}) not found; have {fields}")
            mapping[logical] = overrides[logical]
            continue
        for n in names:
            if n in by_norm:
                mapping[logical] = by_norm[n]
                break
    return mapping


def money(value) -> Decimal | None:
    if value is None:
        return None
    text = str(value).translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")).strip()
    negative = text.startswith("(") and text.endswith(")")
    text = re.sub(r"[^\d.\-]", "", text)
    if text in ("", "-", "."):
        return None
    try:
        d = Decimal(text)
    except InvalidOperation:
        return None
    return -d if negative else d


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
    fee_rate: Decimal | None = None,
    fee_fixed: Decimal = Decimal(0),
    currency: str | None = None,
    tolerance: Decimal = Decimal("0.01"),
    bank_deposit: Decimal | None = None,
) -> tuple[list[dict], dict]:
    for need in ("order", "amount"):
        if need not in omap:
            raise ValueError(f"orders CSV: no column for {need!r}; use --order-col {need}=NAME")
    if "gross" not in smap or ("order" not in smap and "txn" not in smap):
        raise ValueError("settlement CSV: need gross and order or txn columns; use --col")
    by_order = {str(o.get(omap["order"], "")).strip(): o for o in orders}
    by_txn = {}
    if "txn" in omap:
        for o in orders:
            t = str(o.get(omap["txn"], "")).strip()
            if t:
                by_txn[t] = o
    out: list[dict] = []
    payments: dict[str, list[int]] = {}
    refunds: dict[str, Decimal] = {}
    seen_txn: dict[str, int] = {}
    tot = {k: Decimal(0) for k in ("gross_payments", "refunds", "fees", "net")}
    for line, row in enumerate(rows, start=2):
        txn = str(row.get(smap.get("txn", ""), "") or "").strip()
        oid_raw = str(row.get(smap.get("order", ""), "") or "").strip()
        rtype = norm(row.get(smap.get("type", ""), "") or "payment")
        gross = money(row.get(smap["gross"])) or Decimal(0)
        fee = money(row.get(smap.get("fee", ""))) if "fee" in smap else None
        net = money(row.get(smap.get("net", ""))) if "net" in smap else None
        ref = {"line": line, "txn": txn or None}
        is_refund = rtype in REFUND_TYPES or gross < 0
        if txn and txn in seen_txn and not is_refund:
            out.append(
                finding(
                    "duplicate_transaction", "error", oid_raw or "-", f"txn listed again (line {seen_txn[txn]})", **ref
                )
            )
            continue
        if txn:
            seen_txn.setdefault(txn, line)
        order = by_txn.get(txn) if txn else None
        if order is None and oid_raw:
            order = by_order.get(oid_raw)
        oid = str(order.get(omap["order"])).strip() if order else oid_raw
        if fee is not None:
            tot["fees"] += fee
        if net is not None:
            tot["net"] += net
        if fee is not None and net is not None and abs(abs(gross) - abs(fee) - abs(net)) > tolerance:
            out.append(finding("net_math", "error", oid or "-", f"net {net} != gross {gross} - fee {fee}", **ref))
        if currency and "currency" in smap:
            cur = str(row.get(smap["currency"], "")).strip().upper()
            if cur and cur != currency:
                out.append(
                    finding("currency_mismatch", "error", oid or "-", f"currency {cur}, expected {currency}", **ref)
                )
        if order is None:
            out.append(
                finding("unmatched_transaction", "error", oid or "-", f"{rtype} {gross} matches no order", **ref)
            )
            if is_refund:
                tot["refunds"] += abs(gross)
            else:
                tot["gross_payments"] += gross
            continue
        if is_refund:
            refunds[oid] = refunds.get(oid, Decimal(0)) + abs(gross)
            tot["refunds"] += abs(gross)
            continue
        tot["gross_payments"] += gross
        payments.setdefault(oid, []).append(line)
        if len(payments[oid]) > 1:
            out.append(
                finding(
                    "duplicate_payment",
                    "error",
                    oid,
                    f"second payment for this order (first on line {payments[oid][0]}): refund the customer or check",
                    **ref,
                )
            )
        amount = money(order.get(omap["amount"]))
        if amount is None:
            out.append(finding("order_amount_invalid", "error", oid, "order amount is missing or not a number", **ref))
        elif abs(gross - amount) > tolerance:
            out.append(finding("amount_mismatch", "error", oid, f"paid {gross}, order amount {amount}", **ref))
        if fee_rate is not None and fee is not None:
            want = (gross * fee_rate + fee_fixed).quantize(Decimal("0.01"))
            if abs(fee - want) > tolerance:
                out.append(finding("fee_mismatch", "warning", oid, f"fee {fee}, contract gives {want}", **ref))
        if "status" in omap:
            st = norm(order.get(omap["status"], ""))
            if st not in PAID and st not in REFUNDED:
                out.append(
                    finding(
                        "status_mismatch", "error", oid, f"payment received but order status is {st or '-'!r}", **ref
                    )
                )

    for oid, order in by_order.items():
        st = norm(order.get(omap["status"], "")) if "status" in omap else ""
        refunded = money(order.get(omap["refunded"])) if "refunded" in omap else None
        got_refund = refunds.get(oid, Decimal(0))
        if refunded is not None and abs(refunded - got_refund) > tolerance:
            out.append(
                finding("refund_mismatch", "error", oid, f"order shows {refunded} refunded, report shows {got_refund}")
            )
        elif refunded is None and st in REFUNDED and got_refund == 0:
            out.append(finding("status_mismatch", "warning", oid, "order is refunded but the report has no refund row"))
        if st in PAID and oid not in payments:
            out.append(
                finding("missing_settlement", "warning", oid, f"order is {st} but has no payment in this report")
            )

    summary = {k: str(v) for k, v in tot.items()}
    summary["rows"] = len(rows)
    summary["expected_deposit"] = (
        str(tot["net"]) if "net" in smap else str(tot["gross_payments"] - tot["refunds"] - tot["fees"])
    )
    if bank_deposit is not None:
        diff = bank_deposit - Decimal(summary["expected_deposit"])
        summary["bank_deposit"] = str(bank_deposit)
        summary["deposit_difference"] = str(diff)
        if abs(diff) > tolerance:
            out.append(
                finding(
                    "deposit_mismatch",
                    "error",
                    "-",
                    f"bank deposit {bank_deposit} differs from report net {summary['expected_deposit']} by {diff}",
                )
            )
    return out, summary


def parse_cols(values: list[str]) -> dict:
    out = {}
    for v in values:
        if "=" not in v:
            raise ValueError(f"expected logical=Column Name, got {v!r}")
        k, name = v.split("=", 1)
        out[k.strip()] = name
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Reconcile a gateway settlement CSV against an orders CSV (offline).",
        epilog="Logical columns: settlement "
        + ", ".join(SETTLEMENT_ALIASES)
        + "; orders "
        + ", ".join(ORDER_ALIASES)
        + ". Exit 0 = matched, 1 = findings, 2 = error.",
    )
    p.add_argument("--orders", required=True, help="orders CSV")
    p.add_argument("--settlement", required=True, help="gateway settlement / transaction report CSV")
    p.add_argument("--col", action="append", default=[], help="settlement column override, e.g. order='Tran ID'")
    p.add_argument("--order-col", action="append", default=[], help="orders column override, e.g. amount=Total")
    p.add_argument("--fee-rate", help="contract fee rate, e.g. 0.015 for 1.5%%")
    p.add_argument("--fee-fixed", default="0", help="fixed fee per transaction (default 0)")
    p.add_argument("--currency", help="expected currency code, e.g. BDT")
    p.add_argument("--tolerance", default="0.01", help="allowed difference (default 0.01)")
    p.add_argument("--bank-deposit", help="amount actually received in the bank / wallet for this report")
    p.add_argument("--out-csv", help="write findings as CSV")
    p.add_argument("--json", action="store_true", help="print JSON")
    args = p.parse_args(argv)
    try:
        ofields, orders = read_csv(args.orders)
        sfields, rows = read_csv(args.settlement)
        omap = detect(ofields, ORDER_ALIASES, parse_cols(args.order_col))
        smap = detect(sfields, SETTLEMENT_ALIASES, parse_cols(args.col))
        findings, summary = reconcile(
            orders,
            omap,
            rows,
            smap,
            Decimal(args.fee_rate) if args.fee_rate else None,
            Decimal(args.fee_fixed),
            args.currency.upper() if args.currency else None,
            Decimal(args.tolerance),
            Decimal(args.bank_deposit) if args.bank_deposit else None,
        )
    except (OSError, ValueError, InvalidOperation, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.out_csv:
        with open(args.out_csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["severity", "code", "order", "txn", "line", "message"])
            w.writeheader()
            for f in findings:
                w.writerow({k: f.get(k, "") for k in w.fieldnames})
    problems = [f for f in findings if f["severity"] in ("error", "warning")]
    if args.json:
        print(json.dumps({"ok": not problems, "summary": summary, "columns": smap, "findings": findings}, indent=2))
    else:
        for f in findings:
            where = f" (line {f['line']})" if f.get("line") else ""
            print(f"[{f['severity'].upper()}] {f['code']} {f['order']}{where}: {f['message']}")
        s = summary
        print(
            f"\n{s['rows']} rows: payments {s['gross_payments']}, refunds {s['refunds']}, fees {s['fees']}, "
            f"expected deposit {s['expected_deposit']}"
            + (f", bank {s['bank_deposit']} (diff {s['deposit_difference']})" if "bank_deposit" in s else "")
        )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
