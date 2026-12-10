"""Generate the unified example campus CSV."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

try:
    from .campus_simulator import CampusConfig, save_dataset, simulate_campus
    from .weather_service import fetch_open_meteo_archive
except ImportError:  # supports running this module directly from simulation/
    from campus_simulator import CampusConfig, save_dataset, simulate_campus
    from weather_service import fetch_open_meteo_archive


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-date", default="2025-01-01")
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", default="campus_dataset.csv")
    parser.add_argument("--weather-csv", help="Use hourly weather CSV with timestamp, outdoor_temperature, humidity")
    parser.add_argument("--open-meteo", action="store_true", help="Fetch historical Open-Meteo archive weather")
    parser.add_argument("--latitude", type=float, default=12.9716, help="Campus latitude (default Bengaluru)")
    parser.add_argument("--longitude", type=float, default=77.5946, help="Campus longitude (default Bengaluru)")
    parser.add_argument("--timezone", default="Asia/Kolkata")
    args = parser.parse_args()
    weather = None
    if args.weather_csv:
        weather = pd.read_csv(args.weather_csv)
    elif args.open_meteo:
        weather = fetch_open_meteo_archive(args.latitude, args.longitude, args.start_date,
            (pd.Timestamp(args.start_date) + pd.Timedelta(days=args.days - 1)).strftime("%Y-%m-%d"),
            timezone=args.timezone)
    config = CampusConfig(start_date=args.start_date, days=args.days, seed=args.seed, timezone=args.timezone)
    data = simulate_campus(config, weather=weather)
    save_dataset(data, args.output)
    print(f"Wrote {len(data):,} simulated room-interval rows to {Path(args.output).resolve()}")
    print(f"Weather source: {data['weather_source'].iloc[0]}; anomaly rows: {int(data['is_anomaly'].sum()):,}")


if __name__ == "__main__":
    main()
