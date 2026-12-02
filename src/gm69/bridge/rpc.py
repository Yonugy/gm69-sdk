"""RPC method table: the ONLY place deciding what the bridge exposes.

Each entry maps a method name to a function(scanner, params) -> JSON-able result.
Enum params travel as lowercase names ("continuous"), so C callers don't need
to know numeric values.
"""
from typing import Any, Callable, Dict

from ..enums import AimingMode, LightingMode, ScanMode

Handler = Callable[[Any, dict], Any]


def _enum(cls, value):
    try:
        return cls[str(value).upper()] if isinstance(value, str) else cls(value)
    except (KeyError, ValueError):
        choices = ", ".join(m.name.lower() for m in cls)
        raise ValueError(f"invalid {cls.__name__} {value!r}; expected one of: {choices}") from None


METHODS: Dict[str, Handler] = {
    "ping":             lambda s, p: "pong",
    "get_settings":     lambda s, p: s.get_settings(),
    "set_scan_mode":    lambda s, p: s.set_scan_mode(_enum(ScanMode, p["mode"])),
    "get_scan_mode":    lambda s, p: s.get_scan_mode().name.lower(),
    "set_lighting":     lambda s, p: s.set_lighting(_enum(LightingMode, p["mode"])),
    "get_lighting":     lambda s, p: s.get_lighting().name.lower(),
    "set_aiming":       lambda s, p: s.set_aiming(_enum(AimingMode, p["mode"])),
    "get_aiming":       lambda s, p: s.get_aiming().name.lower(),
    "set_buzzer":       lambda s, p: s.set_buzzer(bool(p["enabled"])),
    "get_buzzer":       lambda s, p: s.get_buzzer(),
    "set_led":          lambda s, p: s.set_led(bool(p["enabled"])),
    "get_led":          lambda s, p: s.get_led(),
    "set_read_timeout": lambda s, p: s.set_read_timeout(float(p["seconds"])),
    "get_read_timeout": lambda s, p: s.get_read_timeout(),
    "trigger_scan":     lambda s, p: s.trigger_scan(),
    "save_settings":    lambda s, p: s.save_settings(),
    "factory_reset":    lambda s, p: s.factory_reset(),
    "read_register":    lambda s, p: s.read_register(int(p["address"]), int(p.get("count", 1))).hex(),
    "write_register":   lambda s, p: s.write_register(int(p["address"]), bytes.fromhex(p["data"])),
}
