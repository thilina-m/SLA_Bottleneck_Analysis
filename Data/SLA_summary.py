from pathlib import Path  # Handle file paths in a cross-platform way
import pandas as pd  # Read and manipulate CSV files with pandas

BASE_DIR = Path(__file__).resolve().parent.parent  # Get the root directory of the repository
CLEAN_DIR = BASE_DIR / "Data" / "cleaned"  # Folder path for cleaned CSV files
QUARANTINE_DIR = BASE_DIR / "Data" / "quarantine"  
MASTER_PATH = CLEAN_DIR / "master_dataset.csv"  
QUARANTINE_PATH = QUARANTINE_DIR / "quarantine_orders.csv"  
REPORT_PATH = CLEAN_DIR / "eda_sla_summary.txt"  #Save the EDA report to this file


def main() -> None:  # Start of the main function that generates the EDA summary report
    if not MASTER_PATH.exists():  # check if master_dataset.csv exists, if not raise an error
        raise FileNotFoundError(f"Missing {MASTER_PATH}. Run etl_sla_pipeline.py first.")  

    df = pd.read_csv(MASTER_PATH)  # Load the master dataset into a pandas DataFrame
    lines: list[str] = []  #The List of details for the EDA report

    def log(msg: str = "") -> None:  # Helper function to log messages to both terminal and report list
        print(msg)  # Show the output in terminal
        lines.append(msg)  # Save that msg to text

    log("=== SLA BOTTLENECK EDA SUMMARY ===")  # Report heading
    log(f"Total rows in master_dataset: {len(df):,}")  # Numbur of rows with commas for readability
    log(f"Unique orders: {df['order_id'].nunique():,}")  #Number of unique orders in the dataset

    if QUARANTINE_PATH.exists():  # Check the exist or not
        q_df = pd.read_csv(QUARANTINE_PATH)  # Load the quarantinne
        log(f"Quarantined orders: {len(q_df):,}")  # Number of orders that are quarantine
        if "quarantine_reason" in q_df.columns:  # Check have the column quantine reason
            log("Quarantine breakdown:")  # sub handling
            for reason, cnt in q_df["quarantine_reason"].value_counts().items():  # Loop the count one by one reason
                log(f"  - {reason}: {cnt:,}")  #print count and reason

    log("\n--- Order Status Distribution ---")  # Order status breakdown heading 
    status_counts = df["order_status"].value_counts(dropna=False)  # Count the number of orders for each status, including NaN values
    for status, cnt in status_counts.items():  # loop Status and count one by one
        pct = cnt / len(df) * 100  # Percebtage of that count
        log(f"  - {status}: {cnt:,} ({pct:.2f}%)")  

    delivered = df[df["order_status"] == "delivered"].copy()  # Collect only delivered orders for further analysis
    log("\n--- Delivered SLA KPIs ---")  # Delivered KPIs heading 
    log(f"Delivered orders: {len(delivered):,}")  # Delivered orders 
    breach_rate = delivered["sla_breach"].mean() * 100  
    log(f"SLA breach rate: {breach_rate:.2f}% ({int(delivered['sla_breach'].sum()):,})")  # Breach % සහ breached count 

    for col in ["processing_time", "delivery_time", "total_time", "delay_vs_estimate_days"]:  # Loop the duration columns
        s = delivered[col].dropna()  # Remove Nan And get valid values
        log( 
            f"{col}: mean={s.mean():.2f}d | median={s.median():.2f}d | "  # Mean and Median days
            f"p90={s.quantile(0.90):.2f}d | max={s.max():.2f}d"  # 90th percentile and Maximum days
        )

    outlier_rate = delivered["total_time_outlier"].mean() * 100  # IQR and Outlier %
    log(f"IQR outlier rate (delivered): {outlier_rate:.2f}% ({int(delivered['total_time_outlier'].sum()):,})")  # Outlier and count

    no_outlier = delivered[~delivered["total_time_outlier"]]["total_time"].dropna()  # Total time without outliers
    log( 
        f"Total time WITHOUT outliers: mean={no_outlier.mean():.2f}d | "  # Mean without outliers
        f"median={no_outlier.median():.2f}d"  # Median without outliers
    )

    log("\n--- Top 5 Customer States by SLA Breach Rate (min 500 delivered orders) ---")  # State hotspots heading 
    state_grp = (  # Grouping and create KPIs with customaer state
        delivered.groupby("customer_state", as_index=False)  # Grouped by customer state stay in column name
        .agg(  # aggregations  for each state
            orders=("order_id", "count"),  # delivered orders 
            breach_pct=("sla_breach", lambda x: x.mean() * 100),  # State  SLA breach %
            avg_processing=("processing_time", "mean"),  # Average processing days
            avg_delivery=("delivery_time", "mean"),  # Average carrier transit days
        )
    )
    state_grp = state_grp[state_grp["orders"] >= 500].sort_values("breach_pct", ascending=False).head(5)  #Top 5 of minimum 500 orders
    log(state_grp.to_string(index=False, float_format=lambda x: f"{x:.2f}"))  # print with 2 decimal

    log("\n--- Top 5 Categories by SLA Breach Rate (min 500 delivered orders) ---")  # Category hotspots heading
    cat_grp = (  # Grouping and create KPIs with product category
        delivered.groupby("category_en", as_index=False)  #Group by Category
        .agg(  # Aggregations each category
            orders=("order_id", "count"),  # Number of delivered orders in that category
            breach_pct=("sla_breach", lambda x: x.mean() * 100),  # SLA breach % of that category
            avg_total_days=("total_time", "mean"),  # average total delivery days of that category
        )
    )
    cat_grp = cat_grp[cat_grp["orders"] >= 500].sort_values("breach_pct", ascending=False).head(5)  #Top 5 of minimum 500 orders
    log(cat_grp.to_string(index=False, float_format=lambda x: f"{x:.2f}"))  # print with 2 decimal

    log("\n--- Zero-Imputation Sanity Check (Delivered orders with 0.0 total value) ---")  # 0.0 imputation verify heading 
    zero_delivered = delivered[delivered["order_total_value"] == 0]  # Total value 0 after delevered
    log(f"Delivered orders with order_total_value == 0: {len(zero_delivered):,}")  

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")  # Save to txt
    print(f"\nSaved EDA report to {REPORT_PATH}")  # confirmation message 


if __name__ == "__main__":  # Call main() only direct run
    main()  # Run  EDA script