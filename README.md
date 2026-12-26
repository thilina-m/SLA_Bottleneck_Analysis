# SLA Bottleneck Analysis (Olist E-Commerce)

A Python-first ETL, data-quality auditing, and exploratory SLA analysis pipeline built on the Olist Brazilian E-Commerce dataset to identify fulfillment bottlenecks without distorting delivery KPIs.

## Pipeline & Architecture
- `scripts/etl_sla_pipeline.py`: Loads raw CSVs, runs unique-key assertions, converts timestamps, aggregates `order_items` to prevent row multiplication, quarantines invalid/missing delivered dates (`8` orders), performs chained left joins, imputes `0.0` only on unmatched financial totals (`item_price_total`, `freight_total`), computes turnaround/SLA metrics, and flags IQR outliers.
- `scripts/eda_sla_summary.py`: Generates reproducible SLA KPIs, stage comparisons, state/category breach hotspots, outlier impact, and zero-imputation sanity checks into `Data/cleaned/eda_sla_summary.txt`.
- `Data/cleaned/master_dataset.csv`: Cleaned master table (`99,433` unique orders; `96,470` delivered / `97.02%`).
- `Data/quarantine/quarantine_orders.csv`: Isolated records failing delivery-date integrity checks.

## Data Quality Decisions
- **Selective Zero Imputation:** `0.0` is applied solely to financial totals for non-itemized/unmatched orders to prevent `NaN` propagation in `order_total_value`. Sanity check confirmed `0` delivered orders have `order_total_value == 0`.
- **Preserved Missingness:** Timestamps and SLA turnaround durations (`processing_time`, `delivery_time`, `total_time`, `delay_vs_estimate_days`) remain `NaN`/`NaT` so non-delivered orders never masquerade as instant deliveries.

## Key Findings (Delivered Orders: 96,470)
- **SLA Breach Rate:** `8.11%` (`7,820` orders).
- **Stage Bottleneck:** Carrier transit (`delivery_time`: mean `9.33d`, median `7.10d`, p90 `18.90d`) drives the majority of turnaround compared to seller processing (`processing_time`: mean `2.80d`, median `1.82d`, p90 `5.99d`).
- **Outlier Impact:** `total_time` is mean `12.13d` (median `9.85d`). Flagging `5.26%` (`5,074`) IQR outliers lowers mean turnaround to `10.59d` (median `9.34d`).
- **Top States by Breach % (min 500 delivered):** `MA` (`19.67%`), `CE` (`15.32%`), `BA` (`14.00%`), `RJ` (`13.47%`), `PA` (`12.37%`).
- **Top Categories by Breach % (min 500 delivered):** `electronics` (`9.85%`), `baby` (`9.30%`), `office_furniture` (`9.23%`, `20.15d` avg), `construction_tools_construction` (`9.20%`), `Unknown` (`8.98%`).

## How to Run
1. Place the Olist CSV files under `Data/raw/` (ignored in Git).
2. Activate your virtual environment and install dependencies from `requirements.txt`.
3. Run the ETL pipeline:
   ```bash
   python scripts/etl_sla_pipeline.py
