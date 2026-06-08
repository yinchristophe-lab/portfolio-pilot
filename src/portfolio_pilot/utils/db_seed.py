"""Database seeding utilities."""

import subprocess
import sys
from pathlib import Path

from portfolio_pilot.utils.config import PROJECT_ROOT


def seed_if_empty(session):
    """Run seed script if the database is empty."""
    seed_path = PROJECT_ROOT / "seed_real.py"
    if not seed_path.exists():
        return
    try:
        result = subprocess.run(
            [sys.executable, str(seed_path)],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=60,
        )
        if result.returncode != 0:
            print(f"[seed] Warning: seed script returned {result.returncode}")
            print(f"[seed] stderr: {result.stderr[:500]}")
    except Exception as e:
        print(f"[seed] Error running seed: {e}")
