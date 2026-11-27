"""Baysöz Labs <baysozlabs@proton.me> — exact resource unit normalization."""

from decimal import Decimal, ROUND_HALF_UP
import re

from .errors import InputError

_MAX_MAGNITUDE = Decimal("1e15")
_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_QUANTITY = re.compile(r"^([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*([A-Za-z]*)$")
_BINARY = {
    "Ki": 1024,
    "Mi": 1024**2,
    "Gi": 1024**3,
    "Ti": 1024**4,
    "Pi": 1024**5,
    "Ei": 1024**6,
}
_DECIMAL = {
    "": 1,
    "k": 1000,
    "M": 1000**2,
    "G": 1000**3,
    "T": 1000**4,
    "P": 1000**5,
    "E": 1000**6,
    "m": Decimal("0.001"),
}


def _decimal(value: object, label: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise InputError(f"{label}: expected a finite number, got {value!r}")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, int):
        result = Decimal(value)
    elif isinstance(value, float):
        result = Decimal(str(value))
    elif isinstance(value, str):
        text = value.strip()
        if _NUMBER.fullmatch(text) is None:
            raise InputError(f"{label}: invalid quantity {value!r}")
        result = Decimal(text)
    else:
        raise InputError(f"{label}: unsupported quantity type {type(value).__name__}")
    if not result.is_finite() or abs(result) > _MAX_MAGNITUDE:
        raise InputError(f"{label}: quantity out of supported range")
    return result


def _whole(value: Decimal, label: str) -> int:
    if value < 0:
        raise InputError(f"{label}: negative quantity is not allowed")
    return int(value.to_integral_value(rounding=ROUND_HALF_UP))


def parse_cpu_millis(value: object, label: str = "cpu") -> int:
    """Normalize Kubernetes CPU quantities, core counts and JSON numbers to millicores."""
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        if text.endswith("m"):
            millis = _decimal(text[:-1], label)
        else:
            millis = _decimal(text, label) * 1000
    else:
        millis = _decimal(value, label) * 1000
    return _whole(millis, label)


def parse_nano_cpus(value: object, label: str = "nano_cpus") -> int:
    """Normalize Docker HostConfig.NanoCpus (nanoseconds of CPU per second) to millicores."""
    if value is None:
        return None
    nanos = _decimal(value, label)
    return _whole(nanos / Decimal(1_000_000), label)


def parse_memory_bytes(value: object, label: str = "memory") -> int:
    """Normalize Kubernetes/Docker/Compose memory quantities to exact bytes."""
    if value is None:
        return None
    if isinstance(value, str):
        match = _QUANTITY.fullmatch(value.strip())
        if match is None:
            raise InputError(f"{label}: invalid memory quantity {value!r}")
        number = Decimal(match.group(1))
        suffix = match.group(2)
        if suffix in _BINARY:
            factor = Decimal(_BINARY[suffix])
        elif suffix in _DECIMAL:
            factor = _DECIMAL[suffix]
        else:
            raise InputError(f"{label}: unsupported memory suffix {suffix!r}")
        bytes_value = number * factor
    else:
        bytes_value = _decimal(value, label)
    if not bytes_value.is_finite() or abs(bytes_value) > _MAX_MAGNITUDE:
        raise InputError(f"{label}: memory quantity out of supported range")
    return _whole(bytes_value, label)


def parse_cpu_quota_millis(quota: object, period: object, label: str = "cpu.max") -> int:
    """Convert a cgroup v2 cpu.max quota/period pair to millicores."""
    quota_value = _decimal(quota, f"{label}.quota")
    period_value = _decimal(period, f"{label}.period")
    if period_value <= 0:
        raise InputError(f"{label}: period must be positive")
    return _whole(quota_value * 1000 / period_value, label)


def as_decimal(value: object, label: str = "value") -> Decimal:
    """Parse a policy ratio/percentage without accepting NaN or infinity."""
    result = _decimal(value, label)
    if result < 0:
        raise InputError(f"{label}: negative value is not allowed")
    return result


def format_millis(value: int | None) -> str:
    if value is None:
        return "unlimited"
    if value % 1000 == 0:
        return f"{value // 1000} CPU"
    return f"{value}m"


def format_bytes(value: int | None) -> str:
    if value is None:
        return "unlimited"
    if value % (1024**3) == 0:
        return f"{value // (1024**3)} GiB"
    if value % (1024**2) == 0:
        return f"{value // (1024**2)} MiB"
    if value % 1024 == 0:
        return f"{value // 1024} KiB"
    return f"{value} B"


def format_count(value: int | None) -> str:
    return "unlimited" if value is None else str(value)


__all__ = [
    "as_decimal",
    "format_bytes",
    "format_count",
    "format_millis",
    "parse_cpu_millis",
    "parse_cpu_quota_millis",
    "parse_memory_bytes",
    "parse_nano_cpus",
]
