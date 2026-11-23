import csv
import subprocess
import sys
from pathlib import Path


def test_fake_practitioners_are_generated() -> None:
    backend = Path(__file__).resolve().parents[1]
    subprocess.run(
        [sys.executable, "scripts/generate_practitioners.py"],
        cwd=backend,
        check=True,
    )
    with (backend / "data" / "practitioners.fake.csv").open(
        "r",
        encoding="utf-8",
        newline="",
    ) as source:
        rows = list(csv.DictReader(source))
    assert len(rows) >= 80
    assert len({row["city"] for row in rows}) >= 6
    assert {"pt-1", "pt-2", "pt-3"} <= {row["id"] for row in rows}
