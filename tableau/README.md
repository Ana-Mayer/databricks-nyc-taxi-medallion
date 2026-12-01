# Tableau dashboard: data quality and operations monitoring

A Tableau dashboard on a 10,000-trip random sample of NYC TLC yellow taxi trips from January 2025. The medallion pipeline in this repo validates and aggregates the data; this dashboard is the presentation layer on top of it, with a panel that profiles ten data-quality flags.

Personal project on public data.

## Files

| File | What it is |
|---|---|
| `prepare_tableau_sample.py` | Reads the raw January 2025 file, computes ten 0/1 data-quality flags on the full month, prints a profiling report, and writes the sample |
| `data/nyc_taxi_tableau_sample_2025-01.csv` | 10,000 trips, random sample (seed 20260101) of trips that start in January 2025 |
| `data/dq_flag_summary_2025-01.csv` | Flag counts and shares on the full month (3,475,226 trips) |
| `nyc_taxi_dq_dashboard.twb` | The workbook. Opens the CSV from `data/` next to it |

## Rebuild the sample

```
mkdir -p data/raw
curl -L -o data/raw/yellow_tripdata_2025-01.parquet https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2025-01.parquet
curl -L -o data/raw/taxi_zone_lookup.csv "https://d37ci6vzurychx.cloudfront.net/misc/taxi+_zone_lookup.csv"
pip install pandas pyarrow
python tableau/prepare_tableau_sample.py
```

`data/raw/` is gitignored. The raw parquet file is about 56 MB.

## Data-quality flags

Computed in pandas on the full month, before sampling. Tableau only aggregates them.

| Flag | Rule | Trips (full month) | Share |
|---|---|---|---|
| `dq_null_passenger` | passenger count not recorded | 540,149 | 15.5% |
| `dq_negative_fare` | fare below $0 | 144,118 | 4.1% |
| `dq_zero_distance_with_fare` | 0 miles but a fare was charged | 75,846 | 2.2% |
| `dq_negative_total` | total below $0 | 63,037 | 1.8% |
| `dq_suspicious_tip` | tip larger than a positive fare | 4,289 | 0.12% |
| `dq_zero_duration` | dropoff at or before pickup | 2,051 | 0.06% |
| `dq_extreme_distance` | over 100 miles | 162 | 0.005% |
| `dq_extreme_fare` | fare over $1,000 | 3 | 0.000% |
| `dq_null_fare` | fare not recorded | 0 | 0% |
| `dq_duplicate` | exact duplicate row | 0 | 0% |

638,518 trips (18.4%) carry at least one flag. In the sample it is 1,782 of 10,000 (17.8%).

The flags cluster by payment type:

- Every trip with payment type 0 (Unknown) has a missing passenger count, and no other payment type has any. That is a capture gap in one channel, not random noise.
- Negative fares: Dispute 48.9%, No charge 34.0%, Unknown 15.7%, Cash 3.5%, Credit card almost never. These look like refunds and voids, so they belong in an exception category rather than being deleted.

## Dashboard

Calculated fields: `Trips`, `Total Fare`, `Avg Fare`, `Avg Tip %`, `Fare per Mile`, `DQ Issue Rate`, `Avg Trip Duration`, `Null Passenger Rate`, `Negative Fare Rate`.

Layout, top to bottom:

1. KPI tiles: trips, share of trips flagged, average fare
2. Data-quality panel: flag rate by day, and trips carrying each flag
3. Trips (bars) and total fare (line) by day, dual axis
4. Average fare, tip % and share of negative fares by payment type; trip distance histogram (0.5-mile bins, up to 30 miles); average fare by distance
5. Trips by pickup borough; top 10 pickup zones

Filters for pickup date, payment type and pickup borough apply to every sheet.

## Publish

Open `nyc_taxi_dq_dashboard.twb` in Tableau, then Server > Tableau Public > Save to Tableau Public. Tableau Public packages the CSV with the workbook.
