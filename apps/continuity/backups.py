"""État des sauvegardes (T-61, ENF-14) lu dans BACKUP_DIR : fichiers écrits par scripts/backup.sh."""

import datetime as dt
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.utils import timezone


@dataclass
class BackupStatus:
    configured: bool
    last_success: dt.datetime | None = None
    last_restore_test: str = ""

    @property
    def age_hours(self) -> float | None:
        if self.last_success is None:
            return None
        return (timezone.now() - self.last_success).total_seconds() / 3600

    @property
    def is_fresh(self) -> bool:
        age = self.age_hours
        return age is not None and age <= settings.BACKUP_MAX_AGE_HOURS


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def status() -> BackupStatus:
    if not settings.BACKUP_DIR:
        return BackupStatus(configured=False)
    root = Path(settings.BACKUP_DIR)
    raw = _read(root / "last_success")
    try:
        last = dt.datetime.fromisoformat(raw.replace("Z", "+00:00")) if raw else None
    except ValueError:
        last = None
    return BackupStatus(True, last, _read(root / "last_restore_test"))
