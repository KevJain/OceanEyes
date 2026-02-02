"""BLE payload parser for impulse data."""

import logging
import struct

logger = logging.getLogger(__name__)


def parse_impulse_payload(data: bytes) -> list[int]:
    """
    Parse BLE payload into list of impulse values (microseconds).

    Each impulse is a 4-byte unsigned integer, little-endian.
    Handles payloads not divisible by 4 by truncating trailing bytes.

    Args:
        data: Raw bytes from BLE notification

    Returns:
        List of impulse values in microseconds
    """
    byte_count = len(data)
    impulse_count = byte_count // 4

    if byte_count % 4 != 0:
        logger.warning(
            f"Malformed payload: {byte_count} bytes, "
            f"truncating {byte_count % 4} trailing bytes"
        )

    impulses = []
    for i in range(impulse_count):
        offset = i * 4
        value = struct.unpack_from("<I", data, offset)[0]
        impulses.append(value)

    return impulses
