"""Runs the sync daily with launchd, which catches up after sleep, unlike cron."""

import os
import plistlib
import subprocess
import sys
from pathlib import Path
from typing import Any

from fitness_dashboard import config

LABEL = "local.fitness-dashboard.sync"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def job(hour: int) -> dict[str, Any]:
    log = str(config.DATA / "sync.log")
    return {
        "Label": LABEL,
        "ProgramArguments": [sys.executable, "-m", "fitness_dashboard.cli", "sync"],
        "WorkingDirectory": str(config.ROOT),
        "StartCalendarInterval": {"Hour": hour, "Minute": 0},
        "StandardOutPath": log,
        "StandardErrorPath": log,
    }


def turn_on(hour: int) -> None:
    turn_off()
    config.DATA.mkdir(mode=0o700, exist_ok=True)  # launchd will not create it for the log.
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    PLIST.write_bytes(plistlib.dumps(job(hour)))
    _launchctl("bootstrap", f"gui/{os.getuid()}", str(PLIST))


def turn_off() -> None:
    if PLIST.exists():
        _launchctl("bootout", f"gui/{os.getuid()}/{LABEL}", check=False)
        PLIST.unlink()


def _launchctl(*args: str, check: bool = True) -> None:
    subprocess.run(["launchctl", *args], check=check, capture_output=True, text=True)
