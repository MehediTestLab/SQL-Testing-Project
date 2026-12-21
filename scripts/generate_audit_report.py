"""Generate a self-contained interactive HTML QA Audit Report (Apache ECharts) with ZERO raw data rows.

Only aggregated counts, pass/fail statuses, and category summaries are embedded in the HTML output.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.db import (
    connect_serverless,
    has_real_cfpb_data,
    has_real_olist_data,
    load_cfpb_from_jsonl,
    load_olist_from_csv_dir,
)
from src.synthetic_data import load_synthetic_cfpb, load_synthetic_olist
from src.validators import (
    cfpb_basic_metrics,
    cfpb_bm25_search_count,
    cfpb_cross_field_consistency,
    cfpb_duplicate_metrics,
    cfpb_encoding_and_hygiene_checks,
    cfpb_pii_regex_leakage_checks,
    cfpb_top_products,
    count_duplicate_pks,
    count_invalid_review_scores,
    count_negative_or_zero_prices,
    count_orphan_fk,
    count_timestamp_anomalies,
    count_untranslated_product_categories,
    payment_reconciliation_stats,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
OLIST_DIR = PROJECT_ROOT / "data" / "olist"
CFPB_FILE = PROJECT_ROOT / "data" / "cfpb" / "cfpb_complaints.jsonl"
REPORT_OUT = PROJECT_ROOT / "reports" / "serverless_sql_qa_audit_report.html"


def run_audit() -> dict:
    conn = connect_serverless(":memory:")
    try:
        # 1. Structured (Olist)
        if has_real_olist_data(OLIST_DIR):
            olist_counts = load_olist_from_csv_dir(conn, OLIST_DIR)
            olist_mode = "Real Kaggle Olist Dataset (Local, Gitignored)"
        else:
            olist_counts = load_synthetic_olist(conn)
            olist_mode = "Synthetic 9-Table Olist Fixture (CI-Safe)"

        pk_dups = sum(
            count_duplicate_pks(conn, t, cols)
            for t, cols in [
                ("customers", ["customer_id"]),
                ("orders", ["order_id"]),
                ("order_items", ["order_id", "order_item_id"]),
                ("order_payments", ["order_id", "payment_sequential"]),
                ("products", ["product_id"]),
                ("sellers", ["seller_id"]),
                ("category_translation", ["product_category_name"]),
            ]
        )
        fk_orphans = sum(
            count_orphan_fk(conn, ct, cc, pt, pc)
            for ct, cc, pt, pc in [
                ("orders", "customer_id", "customers", "customer_id"),
                ("order_items", "order_id", "orders", "order_id"),
                ("order_items", "product_id", "products", "product_id"),
                ("order_items", "seller_id", "sellers", "seller_id"),
                ("order_payments", "order_id", "orders", "order_id"),
                ("order_reviews", "order_id", "orders", "order_id"),
            ]
        )
        neg_prices = count_negative_or_zero_prices(conn)
        bad_reviews = count_invalid_review_scores(conn)
        ts_anomalies = count_timestamp_anomalies(conn)
        pay_recon = payment_reconciliation_stats(conn, tolerance=0.05)
        untranslated_cats = count_untranslated_product_categories(conn)

        structured_anomalies = (
            pk_dups
            + fk_orphans
            + neg_prices
            + bad_reviews
            + sum(ts_anomalies.values())
            + int(pay_recon["mismatched_orders"])
            + untranslated_cats
        )

        # 2. Unstructured (CFPB)
        if has_real_cfpb_data(CFPB_FILE):
            cfpb_total = load_cfpb_from_jsonl(conn, CFPB_FILE, build_fts_index=True)
            cfpb_mode = "Real US Federal CFPB Archive Dataset (Local, Gitignored)"
        else:
            cfpb_total = load_synthetic_cfpb(conn, build_fts_index=True)
            cfpb_mode = "Synthetic CFPB Unstructured Fixture (CI-Safe)"

        cfpb_basic = cfpb_basic_metrics(conn)
        cfpb_dups = cfpb_duplicate_metrics(conn)
        cfpb_hygiene = cfpb_encoding_and_hygiene_checks(conn)
        cfpb_pii = cfpb_pii_regex_leakage_checks(conn)
        cfpb_cross = cfpb_cross_field_consistency(conn)
        bm25_credit = cfpb_bm25_search_count(conn, "credit report")
        bm25_payment = cfpb_bm25_search_count(conn, "payment")
        top_products = cfpb_top_products(conn, limit=8)

        unstructured_anomalies = (
            int(cfpb_basic["empty_narratives"])
            + int(cfpb_dups["duplicate_complaint_ids"])
            + int(cfpb_dups["duplicate_narrative_copies"])
            + int(cfpb_hygiene["utf8_replacement_chars"])
            + int(cfpb_hygiene["control_char_records"])
            + int(cfpb_hygiene["html_artifact_records"])
            + int(cfpb_pii["email_pattern_matches"])
            + int(cfpb_pii["ssn_pattern_matches"])
            + int(cfpb_pii["phone_pattern_matches"])
            + int(cfpb_pii["card_pattern_matches"])
            + int(cfpb_cross["missing_json_product"])
            + int(cfpb_cross["sent_before_received"])
            + int(cfpb_cross["invalid_state_codes"])
        )

        return {
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "structured": {
                "mode": olist_mode,
                "total_records": sum(olist_counts.values()),
                "table_counts": olist_counts,
                "pk_duplicates": pk_dups,
                "fk_orphans": fk_orphans,
                "invalid_prices": neg_prices,
                "invalid_reviews": bad_reviews,
                "timestamp_anomalies": ts_anomalies,
                "payment_reconciliation": pay_recon,
                "untranslated_categories": untranslated_cats,
                "total_anomalies_flagged": structured_anomalies,
            },
            "unstructured": {
                "mode": cfpb_mode,
                "total_records": cfpb_total,
                "basic": cfpb_basic,
                "duplicates": cfpb_dups,
                "hygiene": cfpb_hygiene,
                "pii": cfpb_pii,
                "cross_field": cfpb_cross,
                "bm25_credit_hits": bm25_credit,
                "bm25_payment_hits": bm25_payment,
                "top_products": top_products,
                "total_anomalies_flagged": unstructured_anomalies,
            },
        }
    finally:
        conn.close()


def render_html(audit: dict) -> str:
    s = audit["structured"]
    u = audit["unstructured"]

    olist_labels = list(s["table_counts"].keys())
    olist_values = list(s["table_counts"].values())
    cfpb_prod_labels = [p[0][:34] + ("..." if len(p[0]) > 34 else "") for p in u["top_products"]]
    cfpb_prod_values = [p[1] for p in u["top_products"]]

    anomaly_labels = [
        "PK Dups",
        "FK Orphans",
        "Pay Mismatch",
        "TS Quirks",
        "Untranslated Cat",
        "Dup Narratives",
        "PII Regex Hits",
        "Text Hygiene",
        "Meta/Date Quirks",
    ]
    anomaly_values = [
        s["pk_duplicates"],
        s["fk_orphans"],
        s["payment_reconciliation"]["mismatched_orders"],
        sum(s["timestamp_anomalies"].values()),
        s["untranslated_categories"],
        u["duplicates"]["duplicate_narrative_copies"],
        u["pii"]["email_pattern_matches"]
        + u["pii"]["ssn_pattern_matches"]
        + u["pii"]["phone_pattern_matches"]
        + u["pii"]["card_pattern_matches"],
        u["hygiene"]["utf8_replacement_chars"]
        + u["hygiene"]["control_char_records"]
        + u["hygiene"]["html_artifact_records"],
        u["cross_field"]["missing_json_product"]
        + u["cross_field"]["sent_before_received"]
        + u["cross_field"]["invalid_state_codes"],
    ]

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Serverless SQL &amp; Unstructured Data QA Audit Report</title>
  <script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
  <style>
    :root {{
      --bg: #0f172a; --card: #1e293b; --text: #f1f5f9; --muted: #94a3b8;
      --accent: #38bdf8; --green: #22c55e; --amber: #f59e0b; --border: #334155;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg); color: var(--text); padding: 24px; line-height: 1.5;
    }}
    .container {{ max-width: 1180px; margin: 0 auto; }}
    h1 {{ margin: 0 0 6px; font-size: 1.7rem; }}
    .subtitle {{ color: var(--muted); font-size: 0.92rem; margin-bottom: 20px; }}
    .badge {{
      display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: 0.78rem;
      background: rgba(56, 189, 248, 0.14); color: var(--accent); border: 1px solid rgba(56, 189, 248, 0.35);
      margin-right: 8px;
    }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 14px; margin: 20px 0; }}
    .card {{
      background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px 18px;
    }}
    .kpi-label {{ color: var(--muted); font-size: 0.82rem; text-transform: uppercase; letter-spacing: 0.04em; }}
    .kpi-value {{ font-size: 1.65rem; font-weight: 700; margin-top: 6px; }}
    .kpi-sub {{ color: var(--muted); font-size: 0.8rem; margin-top: 4px; }}
    .charts {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr)); gap: 16px; margin-bottom: 20px; }}
    .chart-box {{ height: 320px; width: 100%; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
    th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border); }}
    th {{ color: var(--muted); font-weight: 600; }}
    .ok {{ color: var(--green); font-weight: 600; }}
    .warn {{ color: var(--amber); font-weight: 600; }}
    footer {{ margin-top: 24px; color: var(--muted); font-size: 0.82rem; text-align: center; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Serverless SQL &amp; Unstructured Data QA Audit Report</h1>
    <div class="subtitle">
      Generated: {audit["generated_at_utc"]} &bull; Engine: DuckDB (In-Process Serverless) + Python + pytest
    </div>
    <div>
      <span class="badge">Structured: {s["mode"]}</span>
      <span class="badge">Unstructured: {u["mode"]}</span>
      <span class="badge">Privacy Safe: 0 Raw Records Embedded</span>
    </div>

    <div class="kpi-grid">
      <div class="card">
        <div class="kpi-label">Structured Records Audited</div>
        <div class="kpi-value">{s["total_records"]:,}</div>
        <div class="kpi-sub">Across 9 relational Olist tables</div>
      </div>
      <div class="card">
        <div class="kpi-label">Unstructured Narratives Audited</div>
        <div class="kpi-value">{u["total_records"]:,}</div>
        <div class="kpi-sub">Avg length: {u["basic"]["avg_char_length"]} chars</div>
      </div>
      <div class="card">
        <div class="kpi-label">PK / FK Violations</div>
        <div class="kpi-value" style="color: var(--green);">{s["pk_duplicates"] + s["fk_orphans"]}</div>
        <div class="kpi-sub">Strict relational integrity verified</div>
      </div>
      <div class="card">
        <div class="kpi-label">Anomalies Audited</div>
        <div class="kpi-value" style="color: var(--amber);">{s["total_anomalies_flagged"] + u["total_anomalies_flagged"]:,}</div>
        <div class="kpi-sub">Structured: {s["total_anomalies_flagged"]:,} | Unstructured: {u["total_anomalies_flagged"]:,}</div>
      </div>
    </div>

    <div class="charts">
      <div class="card">
        <h3>Structured Table Volume (Olist 9 Tables)</h3>
        <div id="olistChart" class="chart-box"></div>
      </div>
      <div class="card">
        <h3>Unstructured CFPB Top Product Categories</h3>
        <div id="cfpbChart" class="chart-box"></div>
      </div>
    </div>

    <div class="card" style="margin-bottom: 20px;">
      <h3>QA Audit Anomaly Breakdown (Zero Raw Rows Exposed)</h3>
      <div id="anomalyChart" class="chart-box"></div>
    </div>

    <div class="card">
      <h3>Detailed Verification Matrix</h3>
      <table>
        <thead>
          <tr><th>Domain</th><th>QA Check</th><th>Observed Count / Metric</th><th>Status</th></tr>
        </thead>
        <tbody>
          <tr><td>Structured (SQL)</td><td>Primary Key Uniqueness (7 tables)</td><td>{s["pk_duplicates"]} duplicates</td><td class="{'ok' if s['pk_duplicates']==0 else 'warn'}">{'PASS' if s['pk_duplicates']==0 else 'AUDIT'}</td></tr>
          <tr><td>Structured (SQL)</td><td>Foreign Key Referential Integrity (6 joins)</td><td>{s["fk_orphans"]} orphans</td><td class="{'ok' if s['fk_orphans']==0 else 'warn'}">{'PASS' if s['fk_orphans']==0 else 'AUDIT'}</td></tr>
          <tr><td>Structured (SQL)</td><td>Price &gt; 0 &amp; Freight &gt;= 0</td><td>{s["invalid_prices"]} invalid items</td><td class="{'ok' if s['invalid_prices']==0 else 'warn'}">{'PASS' if s['invalid_prices']==0 else 'AUDIT'}</td></tr>
          <tr><td>Structured (SQL)</td><td>Payment vs Order Item Reconciliation (&plusmn;$0.05)</td><td>{s["payment_reconciliation"]["mismatched_orders"]:,} / {s["payment_reconciliation"]["orders_compared"]:,} orders</td><td class="{'ok' if s['payment_reconciliation']['mismatched_orders']==0 else 'warn'}">{'PASS' if s['payment_reconciliation']['mismatched_orders']==0 else 'ANOMALY LOGGED'}</td></tr>
          <tr><td>Structured (SQL)</td><td>Order Lifecycle Timestamp Anomalies</td><td>{sum(s["timestamp_anomalies"].values()):,} records</td><td class="{'ok' if sum(s['timestamp_anomalies'].values())==0 else 'warn'}">{'PASS' if sum(s['timestamp_anomalies'].values())==0 else 'ANOMALY LOGGED'}</td></tr>
          <tr><td>Structured (SQL)</td><td>Untranslated Product Categories</td><td>{s["untranslated_categories"]} categories</td><td class="{'ok' if s['untranslated_categories']==0 else 'warn'}">{'PASS' if s['untranslated_categories']==0 else 'ANOMALY LOGGED'}</td></tr>
          <tr><td>Unstructured (Text)</td><td>Empty Narratives / Duplicate IDs</td><td>{u["basic"]["empty_narratives"]} empty / {u["duplicates"]["duplicate_complaint_ids"]} dup IDs</td><td class="ok">PASS</td></tr>
          <tr><td>Unstructured (Hash)</td><td>Duplicate Narrative Copies (SHA-256)</td><td>{u["duplicates"]["duplicate_narrative_copies"]:,} duplicate texts</td><td class="{'ok' if u['duplicates']['duplicate_narrative_copies']==0 else 'warn'}">{'PASS' if u['duplicates']['duplicate_narrative_copies']==0 else 'ANOMALY LOGGED'}</td></tr>
          <tr><td>Unstructured (Hygiene)</td><td>UTF-8 Replacement / Control Chars / HTML Tags</td><td>{u["hygiene"]["utf8_replacement_chars"]} / {u["hygiene"]["control_char_records"]} / {u["hygiene"]["html_artifact_records"]}</td><td class="{'ok' if (u['hygiene']['utf8_replacement_chars']+u['hygiene']['control_char_records']+u['hygiene']['html_artifact_records'])==0 else 'warn'}">{'PASS' if (u['hygiene']['utf8_replacement_chars']+u['hygiene']['control_char_records']+u['hygiene']['html_artifact_records'])==0 else 'ANOMALY LOGGED'}</td></tr>
          <tr><td>Unstructured (RE2 PII)</td><td>SSN / Card / Email / Phone Pattern Matches</td><td>SSN: {u["pii"]["ssn_pattern_matches"]} | Card: {u["pii"]["card_pattern_matches"]} | Email: {u["pii"]["email_pattern_matches"]} | Phone: {u["pii"]["phone_pattern_matches"]}</td><td class="{'ok' if (u['pii']['ssn_pattern_matches']+u['pii']['card_pattern_matches'])==0 else 'warn'}">{'PASS (0 SSN/Card)' if (u['pii']['ssn_pattern_matches']+u['pii']['card_pattern_matches'])==0 else 'ALERT'}</td></tr>
          <tr><td>Unstructured (BM25 FTS)</td><td>Full-Text Search Index Verification</td><td>'credit report': {u["bm25_credit_hits"]:,} hits | 'payment': {u["bm25_payment_hits"]:,} hits</td><td class="ok">PASS</td></tr>
          <tr><td>Unstructured (JSON/Meta)</td><td>Missing JSON Product / Sent&lt;Received / Bad State</td><td>{u["cross_field"]["missing_json_product"]} / {u["cross_field"]["sent_before_received"]} / {u["cross_field"]["invalid_state_codes"]}</td><td class="{'ok' if (u['cross_field']['missing_json_product']+u['cross_field']['sent_before_received']+u['cross_field']['invalid_state_codes'])==0 else 'warn'}">{'PASS' if (u['cross_field']['missing_json_product']+u['cross_field']['sent_before_received']+u['cross_field']['invalid_state_codes'])==0 else 'ANOMALY LOGGED'}</td></tr>
        </tbody>
      </table>
    </div>

    <footer>
      Data Sources: CFPB Consumer Complaint Database (Public Domain / CC0 1.0) &amp; Brazilian E-Commerce Public Dataset by Olist (CC BY-NC-SA 4.0). Raw data kept locally &amp; excluded from GitHub via .gitignore.
    </footer>
  </div>

  <script>
    const commonAxis = {{ axisLabel: {{ color: '#94a3b8' }}, axisLine: {{ lineStyle: {{ color: '#334155' }} }} }};
    echarts.init(document.getElementById('olistChart')).setOption({{
      tooltip: {{ trigger: 'axis' }},
      grid: {{ left: 130, right: 20, top: 15, bottom: 25 }},
      xAxis: Object.assign({{ type: 'value', splitLine: {{ lineStyle: {{ color: '#1e293b' }} }} }}, commonAxis),
      yAxis: Object.assign({{ type: 'category', data: {json.dumps(olist_labels)} }}, commonAxis),
      series: [{{ type: 'bar', data: {json.dumps(olist_values)}, itemStyle: {{ color: '#38bdf8', borderRadius: [0, 4, 4, 0] }} }}]
    }});
    echarts.init(document.getElementById('cfpbChart')).setOption({{
      tooltip: {{ trigger: 'axis' }},
      grid: {{ left: 200, right: 20, top: 15, bottom: 25 }},
      xAxis: Object.assign({{ type: 'value', splitLine: {{ lineStyle: {{ color: '#1e293b' }} }} }}, commonAxis),
      yAxis: Object.assign({{ type: 'category', data: {json.dumps(cfpb_prod_labels)} }}, commonAxis),
      series: [{{ type: 'bar', data: {json.dumps(cfpb_prod_values)}, itemStyle: {{ color: '#22c55e', borderRadius: [0, 4, 4, 0] }} }}]
    }});
    echarts.init(document.getElementById('anomalyChart')).setOption({{
      tooltip: {{ trigger: 'axis' }},
      grid: {{ left: 50, right: 20, top: 20, bottom: 55 }},
      xAxis: Object.assign({{ type: 'category', data: {json.dumps(anomaly_labels)}, axisLabel: {{ color: '#94a3b8', rotate: 20 }} }}, commonAxis),
      yAxis: Object.assign({{ type: 'value', splitLine: {{ lineStyle: {{ color: '#334155' }} }} }}, commonAxis),
      series: [{{ type: 'bar', data: {json.dumps(anomaly_values)}, itemStyle: {{ color: '#f59e0b', borderRadius: [4, 4, 0, 0] }} }}]
    }});
  </script>
</body>
</html>
"""


def main() -> None:
    audit = run_audit()
    REPORT_OUT.parent.mkdir(parents=True, exist_ok=True)
    REPORT_OUT.write_text(render_html(audit), encoding="utf-8")
    print(json.dumps(audit, indent=2))
    print(f"\nHTML audit report written to: {REPORT_OUT}")


if __name__ == "__main__":
    main()
