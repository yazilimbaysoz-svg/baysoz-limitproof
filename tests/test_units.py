"""Baysöz Labs <baysozlabs@proton.me> — exact unit conversion tests."""

from decimal import Decimal
import pytest

from baysoz_limitproof.errors import InputError
from baysoz_limitproof.units import (
    as_decimal,
    format_bytes,
    format_count,
    format_millis,
    parse_cpu_millis,
    parse_cpu_quota_millis,
    parse_memory_bytes,
    parse_nano_cpus,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [("500m", 500), ("0.5", 500), ("1", 1000), (2, 2000), ("1.25", 1250), ("1e3m", 1000)],
)
def test_parse_cpu_millis(value: object, expected: int) -> None:
    assert parse_cpu_millis(value) == expected


@pytest.mark.parametrize("value", ["abc", "-1", "1Gi", None])
def test_parse_cpu_millis_invalid(value: object) -> None:
    if value is None:
        assert parse_cpu_millis(value) is None
    else:
        with pytest.raises(InputError):
            parse_cpu_millis(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [("256Mi", 268435456), ("512M", 512000000), ("1Gi", 1073741824), (4096, 4096), ("1Ki", 1024)],
)
def test_parse_memory_bytes(value: object, expected: int) -> None:
    assert parse_memory_bytes(value) == expected


@pytest.mark.parametrize("value", ["12Xb", "-5Mi", "abc"])
def test_parse_memory_bytes_invalid(value: str) -> None:
    with pytest.raises(InputError):
        parse_memory_bytes(value)


def test_parse_nano_cpus() -> None:
    assert parse_nano_cpus(500_000_000) == 500
    assert parse_nano_cpus(1_000_000_000) == 1000


def test_parse_cpu_quota_millis() -> None:
    assert parse_cpu_quota_millis(50000, 100000) == 500
    assert parse_cpu_quota_millis("250000", "100000") == 2500
    with pytest.raises(InputError):
        parse_cpu_quota_millis(1000, 0)


def test_decimal_guards() -> None:
    assert as_decimal("0.05") == Decimal("0.05")
    for value in ("NaN", "Infinity", -1, "1e40"):
        with pytest.raises(InputError):
            as_decimal(value, "ratio")


def test_formatters() -> None:
    assert format_millis(None) == "unlimited"
    assert format_millis(1500) == "1500m"
    assert format_millis(2000) == "2 CPU"
    assert format_bytes(268435456) == "256 MiB"
    assert format_bytes(512000000) == "500000 KiB"
    assert format_bytes(None) == "unlimited"
    assert format_count(None) == "unlimited"
