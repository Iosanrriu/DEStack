import argparse
from pathlib import Path

import polars as pl


SALES_SCHEMA = {"shop": pl.String, "state": pl.String, "amount_cents": pl.Int64}


def summarize_sales(sales: pl.LazyFrame) -> pl.LazyFrame:
    return (
        sales.filter((pl.col("state") == "settled") & pl.col("amount_cents").is_not_null())
        .group_by("shop")
        .agg(pl.col("amount_cents").sum().alias("net_cents"))
        .sort("shop")
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("inputs", nargs="+", type=Path)
    args = parser.parse_args()
    summarize_sales(pl.scan_parquet(args.inputs, schema=SALES_SCHEMA)).sink_parquet(args.output)
