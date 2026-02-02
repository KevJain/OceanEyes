"""Command-line interface for OceanEyes."""

import argparse
import asyncio
import logging
import platform
import signal
import socket
import subprocess
import sys

from bleak.exc import BleakError

from .capture.ble import (
    CHARACTERISTIC_UUID,
    connect_device,
    disconnect_device,
    display_devices,
    prompt_device_selection,
    scan_devices,
    subscribe_to_characteristic,
)
from .capture.parser import parse_impulse_payload
from .capture.session import CaptureSession, prompt_session_name
from .db.repository import Repository
from .web.app import create_app

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def open_chrome(url: str) -> None:
    """Open URL in Google Chrome."""
    system = platform.system()
    try:
        if system == "Darwin":
            subprocess.run(["open", "-a", "Google Chrome", url], check=True)
        elif system == "Linux":
            subprocess.run(["google-chrome", url], check=True)
        elif system == "Windows":
            subprocess.run(["start", "chrome", url], shell=True, check=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        logger.warning("Could not open Chrome. Please open %s manually.", url)


def is_port_in_use(port: int) -> bool:
    """Check if a port is already in use."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("localhost", port)) == 0


async def capture_command() -> int:
    """Handle the capture subcommand."""
    db = Repository()
    stop_event = asyncio.Event()
    capture_session: CaptureSession | None = None
    client = None

    def notification_callback(handle: int, data: bytearray) -> None:
        """Handle BLE notification data."""
        impulses = parse_impulse_payload(bytes(data))
        if impulses and capture_session:
            capture_session.add_impulses(impulses)
            logger.debug("Received %d impulses", len(impulses))

    try:
        print("Scanning for BLE devices...")
        devices = await scan_devices(timeout=10.0)

        if not devices:
            print("Error: No BLE devices found.")
            return 1

        display_devices(devices)
        selected = prompt_device_selection(devices)

        print(f"\nConnecting to {selected.name or selected.address}...")
        client = await connect_device(selected.address)

        try:
            await subscribe_to_characteristic(
                client, CHARACTERISTIC_UUID, notification_callback
            )
        except BleakError as e:
            print(f"Error: Characteristic not found - {e}")
            await disconnect_device(client)
            return 1

        print("Connection established.")

        session_name = prompt_session_name()
        capture_session = CaptureSession(
            db=db,
            name=session_name,
            device_address=selected.address,
            device_name=selected.name,
        )

        print(f"\nRecording session '{session_name}'...")
        print("Press Ctrl+C to stop recording.\n")

        loop = asyncio.get_event_loop()

        def signal_handler():
            stop_event.set()

        loop.add_signal_handler(signal.SIGINT, signal_handler)

        while not stop_event.is_set():
            await asyncio.sleep(0.1)

            if not client.is_connected:
                print("\nWarning: Connection dropped.")
                break

    except BleakError as e:
        if "Bluetooth" in str(e).lower():
            print("Error: Bluetooth is unavailable.")
        else:
            print(f"Error: Connection failed - {e}")
        return 1

    finally:
        if capture_session:
            summary = capture_session.finalize()
            print("\n" + "=" * 40)
            print("Session Summary")
            print("=" * 40)
            print(f"Name: {summary['name']}")
            print(f"Duration: {summary['duration_seconds']:.1f} seconds")
            print(f"Total impulses: {summary['total_impulses']}")
            print("=" * 40)

        if client and client.is_connected:
            await disconnect_device(client)

    return 0


def analyze_command() -> int:
    """Handle the analyze subcommand."""
    port = 5050

    if is_port_in_use(port):
        print(f"Error: Port {port} is already in use.")
        return 1

    app = create_app()
    url = f"http://localhost:{port}"

    print(f"Analysis server running at {url}")
    open_chrome(url)

    try:
        app.run(host="localhost", port=port, debug=False)
    except KeyboardInterrupt:
        print("\nShutting down server...")

    return 0


def main() -> None:
    """Entry point for the CLI."""
    parser = argparse.ArgumentParser(
        prog="oceaneyes",
        description="Fitness data capture and analysis for ergometers",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("capture", help="Connect to BLE device and record session")
    subparsers.add_parser("analyze", help="Launch web interface to view sessions")

    args = parser.parse_args()

    if args.command == "capture":
        exit_code = asyncio.run(capture_command())
    elif args.command == "analyze":
        exit_code = analyze_command()
    else:
        parser.print_help()
        exit_code = 1

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
