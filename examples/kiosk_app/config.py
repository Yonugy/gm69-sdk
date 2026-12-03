"""App settings saved between runs (JSON). Scanner settings live in the scanner
itself; a copy is kept here so the settings screen can show the last known
values when the scanner can't be read."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import typing
from dataclasses import asdict, dataclass, field, fields
from enum import Enum
from pathlib import Path

from gm69 import ScannerSettings

from theme import DEFAULT_THEME


def default_path() -> Path:
    base = os.environ.get("APPDATA") if sys.platform == "win32" else None
    base = Path(base) if base else Path.home() / ".config"
    return base / "gm69-kiosk" / "settings.json"


@dataclass
class AppConfig:
    theme: str = DEFAULT_THEME
    text_size: int = 0           # px of the scanned code, 0 = Auto (as big as fits)
    hold_seconds: int = 4        # how long a result stays on screen, 0 = until the next scan
    baudrate: int = 9600         # follows the scanner when the baud rate is changed in Settings
    scanner: dict = field(default_factory=dict)   # last known ScannerSettings (see below)

    # ---------------------------------------------------------------- scanner cache
    def scanner_settings(self) -> ScannerSettings:
        result = ScannerSettings()
        for f in fields(ScannerSettings):
            if f.name in self.scanner:
                setattr(result, f.name, _from_json(f.type, self.scanner[f.name]))
        return result

    def remember_scanner(self, settings: ScannerSettings) -> None:
        self.scanner.update({k: _to_json(v) for k, v in settings.known().items()})

    # ---------------------------------------------------------------- file
    @classmethod
    def load(cls, path: Path) -> "AppConfig":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            names = {f.name for f in fields(cls)}
            return cls(**{k: v for k, v in data.items() if k in names})
        except (OSError, ValueError, TypeError):
            return cls()

    def save(self, path: Path) -> None:
        """Atomic write: a crash never leaves a half-written file."""
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".settings-")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)
        os.replace(tmp, path)


def _to_json(value):
    return value.name if isinstance(value, Enum) else value


def _from_json(type_hint, value):
    """Turn a saved enum name back into the enum, e.g. "CONTINUOUS" -> ReadMode.CONTINUOUS."""
    for cls in typing.get_args(type_hint):            # Optional[ReadMode] -> (ReadMode, None)
        if isinstance(cls, type) and issubclass(cls, Enum):
            return cls.__members__.get(value)
    return value
