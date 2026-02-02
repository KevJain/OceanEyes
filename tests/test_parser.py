"""Tests for BLE payload parser."""

import struct

import pytest

from oceaneyes.capture.parser import parse_impulse_payload


class TestParseImpulsePayload:
    """Test cases for parse_impulse_payload function."""

    def test_valid_single_impulse(self):
        """Test parsing a valid 4-byte payload (single impulse)."""
        # 1000000 microseconds = 0x000F4240 in little-endian
        data = struct.pack("<I", 1_000_000)
        result = parse_impulse_payload(data)
        assert result == [1_000_000]

    def test_valid_multiple_impulses(self):
        """Test parsing a valid 20-byte payload (5 impulses)."""
        values = [100_000, 200_000, 300_000, 400_000, 500_000]
        data = struct.pack("<5I", *values)
        result = parse_impulse_payload(data)
        assert result == values

    def test_empty_payload(self):
        """Test that empty payload returns empty list."""
        result = parse_impulse_payload(b"")
        assert result == []

    def test_malformed_payload_trailing_bytes(self):
        """Test that malformed payload (not divisible by 4) truncates trailing bytes."""
        # 5 bytes: one complete impulse + 1 trailing byte
        data = struct.pack("<I", 123_456) + b"\xff"
        result = parse_impulse_payload(data)
        assert result == [123_456]

    def test_malformed_payload_two_trailing_bytes(self):
        """Test payload with 2 trailing bytes."""
        data = struct.pack("<I", 999_999) + b"\xff\xfe"
        result = parse_impulse_payload(data)
        assert result == [999_999]

    def test_malformed_payload_three_trailing_bytes(self):
        """Test payload with 3 trailing bytes (less than one complete impulse)."""
        data = b"\x01\x02\x03"
        result = parse_impulse_payload(data)
        assert result == []

    def test_zero_value_impulse(self):
        """Test that zero-value impulses are included."""
        values = [100_000, 0, 200_000]
        data = struct.pack("<3I", *values)
        result = parse_impulse_payload(data)
        assert result == values

    def test_max_uint32_value(self):
        """Test parsing maximum uint32 value."""
        max_val = 0xFFFFFFFF
        data = struct.pack("<I", max_val)
        result = parse_impulse_payload(data)
        assert result == [max_val]

    def test_typical_rowing_values(self):
        """Test with typical rowing impulse values (around 30-120 RPM range)."""
        # At 60 RPM, impulse = 60_000_000 / 60 = 1_000_000 us
        # At 30 RPM, impulse = 60_000_000 / 30 = 2_000_000 us
        # At 120 RPM, impulse = 60_000_000 / 120 = 500_000 us
        values = [2_000_000, 1_500_000, 1_000_000, 750_000, 500_000]
        data = struct.pack("<5I", *values)
        result = parse_impulse_payload(data)
        assert result == values
