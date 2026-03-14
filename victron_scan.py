import asyncio
import csv
from datetime import datetime
import os
import time

from prometheus_client import Enum, Gauge, start_http_server
from rich.console import Console
from zoneinfo import ZoneInfo

from bleak import BleakScanner
from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData

from victron_ble.devices import detect_device_type

# --- Configuration ---
VICTRON_ADVERTISEMENT_KEY = os.environ["VICTRON_ADVERTISEMENT_KEY"]
VICTRON_MANUFACTURER_ID = 0x02E1
LOG_INTERVAL_SECONDS = 30
CSV_FILENAME = "victron_log.csv"
FIELDNAMES = [
    "timestamp",
    "device_model",
    "device_address",
    "charge_state",
    "solar_power_w",
    "battery_voltage_v",
    "battery_current_a",
    "yield_today_wh",
]


# --- Prometheus Metrics ---
METRIC_LABELS = ["device_address", "device_model"]
CHARGE_STATES = [
    "OFF", "LOW_POWER", "FAULT", "BULK", "ABSORPTION", "FLOAT", "STORAGE",
    "EQUALIZE_MANUAL", "INVERTING", "POWER_SUPPLY", "STARTING_UP",
    "REPEATED_ABSORPTION", "RECONDITION", "BATTERY_SAFE", "ACTIVE",
    "EXTERNAL_CONTROL", "NOT_AVAILABLE",
]

solar_power = Gauge("victron_solar_power_watts", "Solar panel power in watts", METRIC_LABELS)
battery_voltage = Gauge("victron_solar_battery_voltage_volts", "Battery voltage", METRIC_LABELS)
battery_current = Gauge("victron_solar_battery_current_amperes", "Battery charging current", METRIC_LABELS)
yield_today = Gauge("victron_solar_yield_today_watt_hours", "Solar yield today in Wh", METRIC_LABELS)
charge_state = Enum("victron_solar_charge_state", "Charge controller state", METRIC_LABELS, states=CHARGE_STATES)
last_update = Gauge("victron_solar_last_update_timestamp_seconds", "Unix timestamp of last BLE update", METRIC_LABELS)

PROMETHEUS_PORT = 9120

# --- Script ---

console = Console()
# Dictionary to store the most recent data for each device
latest_device_data = {}


def initialize_csv():
    """Create the CSV file and write the header if it doesn't exist."""
    if not os.path.exists(CSV_FILENAME):
        with open(CSV_FILENAME, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            writer.writeheader()
        console.print(f"[bold green]Created new log file: {CSV_FILENAME}[/bold green]")


def detection_callback(device: BLEDevice, advertisement_data: AdvertisementData):
    """
    Callback for BleakScanner that updates a dictionary with the latest device data.
    """
    manufacturer_data = advertisement_data.manufacturer_data
    if not manufacturer_data:
        return

    victron_payload = manufacturer_data.get(VICTRON_MANUFACTURER_ID)
    if not victron_payload:
        return

    device_parser = detect_device_type(victron_payload)
    if device_parser is None:
        return

    try:
        parser_instance = device_parser(VICTRON_ADVERTISEMENT_KEY)
        parsed_data = parser_instance.parse(victron_payload)
    except Exception:
        # Gracefully ignore any packets that fail to parse
        return

    device_model = parsed_data.get_model_name()

    if "SmartSolar" not in device_model:
        return

    # Update the global dictionary with the latest data for this device
    labels = {"device_address": device.address, "device_model": device_model}
    state_name = parsed_data.get_charge_state().name

    latest_device_data[device.address] = {
        "device_model": device_model,
        "charge_state": state_name,
        "solar_power_w": parsed_data.get_solar_power(),
        "battery_voltage_v": f"{parsed_data.get_battery_voltage():.2f}",
        "battery_current_a": f"{parsed_data.get_battery_charging_current():.1f}",
        "yield_today_wh": parsed_data.get_yield_today(),
    }

    # Update Prometheus metrics
    solar_power.labels(**labels).set(parsed_data.get_solar_power())
    battery_voltage.labels(**labels).set(parsed_data.get_battery_voltage())
    battery_current.labels(**labels).set(parsed_data.get_battery_charging_current())
    yield_today.labels(**labels).set(parsed_data.get_yield_today())
    charge_state.labels(**labels).state(state_name)
    last_update.labels(**labels).set(time.time())

    console.print(f"Received data from [bold cyan]{device_model} ({device.address})[/bold cyan]")


async def log_data_periodically():
    """
    Periodically logs the latest data from all detected devices to a CSV file.
    """
    while True:
        await asyncio.sleep(LOG_INTERVAL_SECONDS)
        
        # --- MODIFIED LINE ---
        # Generate a timestamp with the Polish timezone
        timestamp = datetime.now(ZoneInfo("Europe/Warsaw")).isoformat()
        # --- END MODIFIED LINE ---
        
        # Create a copy of the items to avoid race conditions
        data_to_log = list(latest_device_data.items())

        if not data_to_log:
            console.print(f"[yellow]No data to log at {timestamp}.[/yellow]")
            continue

        with open(CSV_FILENAME, "a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            for address, data in data_to_log:
                row = {
                    "timestamp": timestamp,
                    "device_address": address,
                    **data,
                }
                writer.writerow(row)
        
        console.print(f"[bold green]Successfully logged data for {len(data_to_log)} device(s) at {timestamp}[/bold green]")


async def main():
    """
    Main function to initialize, start the scanner, and run the periodic logger.
    """
    initialize_csv()
    start_http_server(PROMETHEUS_PORT)
    console.print(f"[bold blue]Prometheus metrics server started on port {PROMETHEUS_PORT}[/bold blue]")

    scanner = BleakScanner(detection_callback=detection_callback)
    logging_task = None

    console.print("[bold blue]Scanning for Victron devices and starting logger...[/bold blue]")
    console.print("Press Ctrl+C to stop.")

    try:
        # Start the scanner
        await scanner.start()
        # Start the periodic logging task
        logging_task = asyncio.create_task(log_data_periodically())
        
        # Keep the script running
        while True:
            await asyncio.sleep(1)
            
    except asyncio.CancelledError:
        pass
    finally:
        # Stop the scanner
        await scanner.stop()
        console.print("\n[bold red]Scanner stopped.[/bold red]")
        # Cancel the logging task
        if logging_task:
            logging_task.cancel()
            console.print("[bold red]Logging task stopped.[/bold red]")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass


