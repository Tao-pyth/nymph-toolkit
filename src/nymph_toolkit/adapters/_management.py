"""Adapter-owned declarations for write-only management fields."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
from pathlib import Path
import re


@dataclass(frozen=True)
class CredentialField:
    """Declare a conf entry without reading its value."""

    id: str
    label: str
    file: Path
    key: str

    def __post_init__(self):
        if (type(self.id) is not str or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", self.id)
                or type(self.label) is not str or not self.label.strip() or len(self.label) > 80
                or not isinstance(self.file, Path) or not self.file.is_absolute() or not self.file.name
                or type(self.key) is not str or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", self.key)):
            raise ValueError("Invalid adapter credential field")

    def transport(self):
        return {"label": self.label, "file": str(self.file), "key": self.key}
