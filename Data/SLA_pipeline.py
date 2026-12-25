from pathlib import Path
import pandas as pd

# Repository root directory
BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "Data" / "raw"
CLEAN_DIR = BASE_DIR / "Data" / "cleaned"
QUARANTINE_DIR = BASE_DIR / "Data" / "quarantine"

CLEAN_DIR.mkdir(parents=True, exist_ok=True)
QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)


def load_csv(filename: str) -> pd.DataFrame:
    """Load a CSV file from the raw data folder."""
    path = RAW_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Missing raw data file: {path}")
    return pd.read_csv(path, encoding="utf-8-sig")


def assert_unique_key(df: pd.DataFrame, col: str, name: str) -> None:
    """Raise an error when a lookup key is not unique."""
    if not df[col].is_unique:
        raise ValueError(f"Duplicate keys in {name}.{col}")


def main() -> None:
    # Load the raw data
    orders_df = load_csv("olist_orders_dataset.csv")
    items_df = load_csv("olist_order_items_dataset.csv")
    customers_df = load_csv("olist_customers_dataset.csv")
    products_df = load_csv("olist_products_dataset.csv")
    translations_df = load_csv("product_category_name_translation.csv")

    # Missing-values audit
    audit_rows = []
    for name, df in [
        ("orders", orders_df),
        ("items", items_df),
        ("customers", customers_df),
        ("products", products_df),
        ("translations", translations_df),
    ]:
        missing = int(df.isnull().sum().sum())
        audit_rows.append({"dataset": name, "missing_values": missing})

    missing_df = pd.DataFrame(audit_rows).sort_values(
        "missing_values", ascending=False
    )
    missing_df.to_csv(CLEAN_DIR / "missing_values_summary.csv", index=False)
    print(missing_df.head(10).to_string(index=False))

    # Lookup-key validation
    assert_unique_key(orders_df, "order_id", "orders")
    assert_unique_key(customers_df, "customer_id", "customers")
    assert_unique_key(products_df, "product_id", "products")
    assert_unique_key(
        translations_df, "product_category_name", "translations"
    )

    # Date conversion
    date_cols = [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]
    for col in date_cols:
        orders_df[col] = pd.to_datetime(orders_df[col], errors="coerce")

    # Aggregate items by order to prevent row multiplication
    items_agg = items_df.groupby("order_id", as_index=False).agg(
        item_count=("order_item_id", "count"),
        item_price_total=("price", "sum"),
        freight_total=("freight_value", "sum"),
        primary_product_id=("product_id", "first"),
    )

    # Translate product categories
    products_en = products_df.merge(
        translations_df,
        on="product_category_name",
        how="left",
    )
    products_en["category_en"] = products_en[
        "product_category_name_english"].fillna(products_en["product_category_name"] ).fillna("Unknown")

        #Check delivered orders missing delivery dates
    delivered_mask = orders_df["order_status"] == "delivered"
    missing_delivery_dates = delivered_mask & orders_df["order_delivered_customer_date"].isnull()
    reversed_orders = (
        orders_df["order_delivered_customer_date"].notna()
        & (orders_df["order_delivered_customer_date"] < orders_df["order_purchase_timestamp"])
    )

    quarantine_orders = orders_df[missing_delivery_dates | reversed_orders].copy()
    quarantine_orders["quarantine_reason"] = "Missing or reversed delivery dates"
    quarantine_orders.loc[missing_delivery_dates, "quarantine_reason"] = "Missing delivery date"
    quarantine_orders.loc[reversed_orders, "quarantine_reason"] = "Reversed delivery"
    quarantine_orders.to_csv(QUARANTINE_DIR / "quarantine_orders.csv", index=False)

    clean_orders = orders_df[~(missing_delivery_dates | reversed_orders)].copy() #get clean orders
    # Merge orders with customers and aggregated items
    master = (
        clean_orders
        .merge(customers_df, on="customer_id", how="left")#joining part
        .merge(items_agg, on="order_id", how="left")
        .merge(
            products_en[["product_id", "category_en"]],
            left_on="primary_product_id",
            right_on="product_id",
            how="left",
        )
    )

    master["category_en"] = master["category_en"].fillna("Unknown")#add unknown category for missing values
    master["item_price_total"] = master["item_price_total"].fillna(0.0)#fill missing item price with 0
    master["freight_total"] = master["freight_total"].fillna(0.0)#fill missing freight value with 0
    master["order_total_value"] = master["item_price_total"] + master["freight_total"]#calculate total order value

    #Turnaround & SLA Breach metrics 
    master["processing_time"] = ((master["order_delivered_carrier_date"] - master["order_approved_at"]).dt.total_seconds() / 86400).round(2)  # in days
    master["delivery_time"] = ((master["order_delivered_customer_date"] - master["order_delivered_carrier_date"]).dt.total_seconds() / 86400).round(2)  # in days
    master["total_time"] = ((master["order_delivered_customer_date"] - master["order_approved_at"]).dt.total_seconds() / 86400).round(2)  # in days
    master["delay_vs_estimate_days"] = ((master["order_delivered_customer_date"] - master["order_estimated_delivery_date"]).dt.total_seconds() / 86400).round(2)  # in days
    master["sla_breach"] = master["delay_vs_estimate_days"] > 0 #True or false with due deadline

    #IQR outlier detection for SLA breach
    delivered_days = master.loc[master["order_status"] == "delivered", "total_time"].dropna()
    Q1 = delivered_days.quantile(0.25)
    Q3 = delivered_days.quantile(0.75)
    IQR = Q3 - Q1
    lower_bound = Q1 - 1.5 * IQR
    upper_bound = Q3 + 1.5 * IQR
    master["total_time_outlier"] = (master["total_time"] < lower_bound) | (master["total_time"] > upper_bound)

    #Save the cleaned master dataset
    out_file = CLEAN_DIR / "master_dataset.csv"
    master.to_csv(out_file, index=False, encoding="utf-8-sig")
    print(f"Cleaned master dataset saved to {out_file}")


if __name__ == "__main__":#call main function when script is run directly
    main()#run pipeline