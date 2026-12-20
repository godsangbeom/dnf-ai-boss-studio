"""Run locally with the backend virtual environment. No network or model calls."""
import json
from pathlib import Path
from statistics import median

from validation import validate

ROOT = Path(__file__).resolve().parents[1]


def benchmark():
    cases = {p.stem: json.loads(p.read_text(encoding="utf8"))
             for p in sorted((ROOT / "shared/examples").glob("*.json"))}
    for i, p in enumerate(json.loads((ROOT / "frontend/src/patterns.json").read_text(encoding="utf8"))):
        cases[f"preset-{i+1}"] = p
    for name, pattern in cases.items():
        validate(pattern)
        runs = [validate(pattern) for _ in range(10)]
        times = [r["elapsedMs"] for r in runs]
        print(name, sorted({r["status"] for r in runs}), runs[0]["cellCount"],
              f"median={median(times):.2f} ms min={min(times):.2f} ms max={max(times):.2f} ms")


if __name__ == "__main__":
    benchmark()
