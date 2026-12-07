"""Turn a coverage.py JSON report into a shields.io endpoint badge.

Usage: python scripts/coverage_badge.py coverage.json badge.json
"""

import json
import sys

COLORS = ((90, "brightgreen"), (80, "green"), (70, "yellow"), (60, "orange"))


def badge_for(percent: float) -> dict:
    """Return the shields.io endpoint JSON for a coverage percentage."""
    color = next((name for limit, name in COLORS if percent >= limit), "red")
    return {"schemaVersion": 1, "label": "coverage", "message": f"{percent:.0f}%", "color": color}


def main(report_path: str, badge_path: str) -> None:
    with open(report_path, encoding="utf-8") as f:
        percent = json.load(f)["totals"]["percent_covered"]
    with open(badge_path, "w", encoding="utf-8") as f:
        json.dump(badge_for(percent), f)


if __name__ == "__main__":
    main(*sys.argv[1:3])
