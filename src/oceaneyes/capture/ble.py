"""BLE device discovery and connection using Bleak."""

import asyncio
import logging
from typing import Callable

from bleak import BleakClient, BleakScanner
from bleak.backends.device import BLEDevice
from bleak.exc import BleakError

logger = logging.getLogger(__name__)

CHARACTERISTIC_UUID = "ae5d11ea-62f6-4789-b809-6fc93fee92b9"


async def scan_devices(timeout: float = 10.0) -> list[BLEDevice]:
    """
    Scan for nearby BLE devices.

    Args:
        timeout: Scan duration in seconds

    Returns:
        List of discovered BLE devices

    Raises:
        BleakError: If Bluetooth is unavailable
    """
    logger.info(f"Scanning for BLE devices ({timeout}s timeout)...")
    devices = await BleakScanner.discover(timeout=timeout)
    return list(devices)


def display_devices(devices: list[BLEDevice]) -> None:
    """Display numbered list of discovered devices."""
    print("\nDiscovered devices:")
    print("-" * 50)
    for i, device in enumerate(devices, 1):
        name = device.name or "Unknown"
        print(f"  {i}. {name} ({device.address})")
    print("-" * 50)


def prompt_device_selection(devices: list[BLEDevice]) -> BLEDevice:
    """
    Prompt user to select a device by number.

    Args:
        devices: List of discovered devices

    Returns:
        Selected BLEDevice
    """
    while True:
        try:
            choice = input("\nEnter device number: ").strip()
            index = int(choice) - 1
            if 0 <= index < len(devices):
                return devices[index]
            print(f"Please enter a number between 1 and {len(devices)}")
        except ValueError:
            print("Please enter a valid number")


async def connect_device(address: str) -> BleakClient:
    """
    Connect to a BLE device by address.

    Args:
        address: BLE device address

    Returns:
        Connected BleakClient

    Raises:
        BleakError: If connection fails
    """
    logger.info(f"Connecting to {address}...")
    client = BleakClient(address)
    await client.connect()
    return client


async def subscribe_to_characteristic(
    client: BleakClient,
    uuid: str,
    callback: Callable[[int, bytearray], None],
) -> None:
    """
    Subscribe to notifications from a characteristic.

    Args:
        client: Connected BleakClient
        uuid: Characteristic UUID
        callback: Function called with (handle, data) for each notification

    Raises:
        BleakError: If characteristic not found or subscription fails
    """
    services = client.services
    characteristic = None

    for service in services:
        for char in service.characteristics:
            if char.uuid.lower() == uuid.lower():
                characteristic = char
                break
        if characteristic:
            break

    if characteristic is None:
        raise BleakError(f"Characteristic {uuid} not found")

    await client.start_notify(uuid, callback)
    logger.info(f"Subscribed to characteristic {uuid}")


async def disconnect_device(client: BleakClient) -> None:
    """Disconnect from a BLE device."""
    if client.is_connected:
        await client.disconnect()
        logger.info("Disconnected from device")
