"""The compose file keeps Docker logs small and watches the backup job."""

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit
COMPOSE = (Path(__file__).resolve().parents[2] / "docker-compose.yml").read_text()


def test_every_service_rotates_its_logs() -> None:
    services = re.findall(r"^  (web|backup|caddy):", COMPOSE, flags=re.M)
    assert len(services) == 3
    assert COMPOSE.count("logging: *logging") == 3
    assert 'max-size: "10m"' in COMPOSE


def test_the_backup_service_checks_that_backups_are_fresh() -> None:
    backup = COMPOSE.split("\n  backup:")[1].split("\n  caddy:")[0]
    assert "check_backup" in backup and "disable: true" not in backup
    assert "KH_BACKUP_MAX_AGE_HOURS" in backup
