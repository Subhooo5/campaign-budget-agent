"""Write output rows as UTF-8 CSV with LF line endings."""
from __future__ import annotations

import csv
from pathlib import Path

from campaign_agent.render import OUTPUT_COLUMNS


def write_csv(rows: list[dict[str, str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    fieldnames: list[str] = list(OUTPUT_COLUMNS)
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)
