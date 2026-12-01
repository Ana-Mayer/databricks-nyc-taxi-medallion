"""Build the Tableau sample from the NYC TLC yellow taxi file for January 2025.

Reads the raw parquet and the zone lookup from data/raw, computes ten 0/1
data-quality flags on the full month, prints a profiling report, and writes:

  tableau/data/nyc_taxi_tableau_sample_2025-01.csv   10,000-trip random sample
  tableau/data/dq_flag_summary_2025-01.csv           flag counts on the full month

Download the inputs first (see tableau/README.md), then run:

  python tableau/prepare_tableau_sample.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "tableau" / "data"

SAMPLE_SIZE = 10_000
SEED = 20260101

PAYMENT_LABELS = {
    0: "Unknown",
    1: "Credit card",
    2: "Cash",
    3: "No charge",
    4: "Dispute",
    5: "Unknown",
    6: "Voided trip",
}

FLAGS = {
    "dq_null_passenger": "passenger count not recorded",
    "dq_negative_fare": "fare below $0",
    "dq_zero_distance_with_fare": "0 miles but fare charged",
    "dq_negative_total": "total below $0",
    "dq_suspicious_tip": "tip larger than fare",
    "dq_zero_duration": "dropoff at or before pickup",
    "dq_extreme_distance": "over 100 miles",
    "dq_extreme_fare": "fare over $1,000",
    "dq_null_fare": "fare not recorded",
    "dq_duplicate": "exact duplicate row",
}


def add_flags(df: pd.DataFrame) -> pd.DataFrame:
    fare, tip = df["fare_amount"], df["tip_amount"]
    rules = {
        "dq_null_passenger": df["passenger_count"].isna(),
        "dq_negative_fare": fare < 0,
        "dq_zero_distance_with_fare": (df["trip_distance"] == 0) & (fare > 0),
        "dq_negative_total": df["total_amount"] < 0,
        "dq_suspicious_tip": (fare > 0) & (tip > fare),
        "dq_zero_duration": df["tpep_dropoff_datetime"] <= df["tpep_pickup_datetime"],
        "dq_extreme_distance": df["trip_distance"] > 100,
        "dq_extreme_fare": fare > 1000,
        "dq_null_fare": fare.isna(),
        "dq_duplicate": df.duplicated(keep="first"),
    }
    for name, rule in rules.items():
        df[name] = rule.astype("int8")
    df["dq_issue_count"] = df[list(FLAGS)].sum(axis=1).astype("int8")
    df["has_dq_issue"] = (df["dq_issue_count"] > 0).astype("int8")
    return df


def shape_for_tableau(df: pd.DataFrame, zones: pd.DataFrame) -> pd.DataFrame:
    pu = zones.rename(columns={"LocationID": "PULocationID", "Borough": "pickup_borough", "Zone": "pickup_zone"})
    do = zones.rename(columns={"LocationID": "DOLocationID", "Borough": "dropoff_borough", "Zone": "dropoff_zone"})
    df = df.merge(pu[["PULocationID", "pickup_borough", "pickup_zone"]], on="PULocationID", how="left")
    df = df.merge(do[["DOLocationID", "dropoff_borough", "dropoff_zone"]], on="DOLocationID", how="left")

    duration = (df["tpep_dropoff_datetime"] - df["tpep_pickup_datetime"]).dt.total_seconds() / 60
    speed = df["trip_distance"] / (duration / 60)
    tip_pct = df["tip_amount"] / df["fare_amount"]

    out = pd.DataFrame({
        "trip_id": np.arange(1, len(df) + 1),
        "pickup_datetime": df["tpep_pickup_datetime"].dt.strftime("%Y-%m-%d %H:%M:%S"),
        "dropoff_datetime": df["tpep_dropoff_datetime"].dt.strftime("%Y-%m-%d %H:%M:%S"),
        "pickup_date": df["tpep_pickup_datetime"].dt.strftime("%Y-%m-%d"),
        "pickup_hour": df["tpep_pickup_datetime"].dt.hour,
        "passenger_count": df["passenger_count"].astype("Int64"),
        "trip_distance_mi": df["trip_distance"].round(2),
        "trip_duration_min": duration.round(2),
        "avg_speed_mph": speed.where(duration > 0).round(2),
        "fare_amount": df["fare_amount"].round(2),
        "tip_amount": df["tip_amount"].round(2),
        "total_amount": df["total_amount"].round(2),
        "tip_pct": tip_pct.where(df["fare_amount"] > 0).round(4),
        "payment_type_label": df["payment_type"].map(PAYMENT_LABELS).fillna("Unknown"),
        "pickup_borough": df["pickup_borough"],
        "pickup_zone": df["pickup_zone"],
        "dropoff_borough": df["dropoff_borough"],
        "dropoff_zone": df["dropoff_zone"],
    })
    for col in list(FLAGS) + ["dq_issue_count", "has_dq_issue"]:
        out[col] = df[col].to_numpy()
    return out


def main() -> None:
    trips = pd.read_parquet(RAW / "yellow_tripdata_2025-01.parquet")
    zones = pd.read_csv(RAW / "taxi_zone_lookup.csv")
    trips = add_flags(trips)
    n = len(trips)

    print(f"Full month: {n:,} trips")
    print(f"Trips with at least one flag: {trips['has_dq_issue'].sum():,} ({trips['has_dq_issue'].mean():.1%})\n")

    summary = pd.DataFrame({
        "flag": list(FLAGS),
        "meaning": list(FLAGS.values()),
        "trips": [int(trips[f].sum()) for f in FLAGS],
    })
    summary["share"] = (summary["trips"] / n).round(6)
    summary = summary.sort_values("trips", ascending=False)
    print(summary.to_string(index=False), "\n")

    # The flags cluster by payment type. This is the main finding.
    labels = trips["payment_type"].map(PAYMENT_LABELS).fillna("Unknown")
    by_payment = trips.groupby(labels)[["dq_null_passenger", "dq_negative_fare"]].mean().round(3)
    print("Flag rate by payment type:")
    print(by_payment.to_string(), "\n")

    # Sample from trips that start in January so the date range is clean.
    in_month = trips[(trips["tpep_pickup_datetime"] >= "2025-01-01") & (trips["tpep_pickup_datetime"] < "2025-02-01")]
    sample = in_month.sample(n=SAMPLE_SIZE, random_state=SEED).sort_values("tpep_pickup_datetime")
    sample = shape_for_tableau(sample.reset_index(drop=True), zones)

    OUT.mkdir(parents=True, exist_ok=True)
    sample.to_csv(OUT / "nyc_taxi_tableau_sample_2025-01.csv", index=False)
    summary.to_csv(OUT / "dq_flag_summary_2025-01.csv", index=False)

    print(f"Sample: {len(sample):,} trips, {sample['pickup_date'].min()} to {sample['pickup_date'].max()}")
    print(f"  total fare ${sample['fare_amount'].sum():,.2f}, avg fare ${sample['fare_amount'].mean():.2f}, "
          f"avg tip {sample['tip_pct'].mean():.1%}")
    print(f"  avg distance {sample['trip_distance_mi'].mean():.2f} mi, "
          f"avg duration {sample['trip_duration_min'].mean():.1f} min")
    print(f"  flagged {sample['has_dq_issue'].sum():,} ({sample['has_dq_issue'].mean():.2%})")
    print("  payment mix:", sample["payment_type_label"].value_counts(normalize=True).round(3).to_dict())
    print("  pickup boroughs:", sample["pickup_borough"].value_counts(normalize=True).round(3).head(5).to_dict())


if __name__ == "__main__":
    main()
