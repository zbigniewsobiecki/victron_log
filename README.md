# victron-scan

A BLE scanner that reads data from Victron solar charge controllers, logs it to CSV, and exposes Prometheus metrics.

## Features

- Passive BLE scanning for Victron SmartSolar devices
- CSV logging of solar power, battery voltage/current, yield, and charge state
- Prometheus metrics endpoint for monitoring and alerting
- Configurable via environment variables

## Requirements

- Python 3.12+
- Bluetooth Low Energy hardware (built-in or USB adapter)
- A Victron device that broadcasts BLE advertisements (e.g. SmartSolar MPPT)

## Quick start

1. Get your device's **advertisement encryption key** from the Victron Connect app:
   *Settings > your device > Product Info > scroll down > BLE advertisement encryption key*

2. Set the key and run:
   ```bash
   export VICTRON_ADVERTISEMENT_KEY=your_key_here
   uv run victron-scan
   ```

## Configuration

All configuration is via environment variables. Copy `.env.example` to `.env` for reference.

| Variable | Required | Default | Description |
|---|---|---|---|
| `VICTRON_ADVERTISEMENT_KEY` | Yes | — | BLE advertisement encryption key from Victron Connect |
| `VICTRON_TIMEZONE` | No | `UTC` | Timezone for CSV timestamps (e.g. `Europe/Warsaw`) |
| `VICTRON_CSV_FILE` | No | `victron_log.csv` | CSV log filename |
| `VICTRON_LOG_INTERVAL` | No | `30` | Seconds between CSV log writes |
| `VICTRON_METRICS_PORT` | No | `9120` | Prometheus metrics HTTP port |
| `VICTRON_DEVICE_FILTER` | No | `SmartSolar` | Only process devices whose model name contains this string |

## Prometheus metrics

Metrics are served at `http://localhost:9120/metrics` (default port).

| Metric | Type | Description |
|---|---|---|
| `victron_solar_power_watts` | Gauge | Solar panel power in watts |
| `victron_solar_battery_voltage_volts` | Gauge | Battery voltage |
| `victron_solar_battery_current_amperes` | Gauge | Battery charging current |
| `victron_solar_yield_today_watt_hours` | Gauge | Solar yield today in Wh |
| `victron_solar_charge_state` | Enum | Charge controller state (OFF, BULK, FLOAT, etc.) |
| `victron_solar_last_update_timestamp_seconds` | Gauge | Unix timestamp of last BLE update |

All metrics are labeled with `device_address` and `device_model`.

## Grafana Cloud

To ship metrics to Grafana Cloud, use Grafana Alloy as a Prometheus scrape agent. See `alloy-config/` and `docker-compose.yml` in this repo for an example setup.
