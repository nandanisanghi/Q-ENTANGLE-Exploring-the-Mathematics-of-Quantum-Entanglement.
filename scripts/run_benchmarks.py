"""Run the Q-ENTANGLE benchmark suite and write a Markdown report.

Usage (from the repository root or anywhere):
    python scripts/run_benchmarks.py            # full suite (adds n=6 states and the n=7 LC-class count)
    python scripts/run_benchmarks.py --fast     # fast suite
    python scripts/run_benchmarks.py --out docs/benchmark_results.md

Exit status is 1 if any benchmark mismatches its known baseline.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.quantum.benchmarks.suite import run_all, to_markdown  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fast", action="store_true", help="run the fast suite")
    ap.add_argument("--out", default=str(ROOT / "docs" / "benchmark_results.md"), help="Markdown output path")
    ap.add_argument("--json", default=None, help="optional JSON output path")
    args = ap.parse_args()

    report = run_all(fast=args.fast)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(to_markdown(report), encoding="utf-8")
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    s = report["summary"]
    print(f"{s['match']} match, {s['mismatch']} mismatch, {s['no_baseline']} without baseline "
          f"in {report['runtime_seconds']:.1f} s -> {out}")
    return 1 if s["mismatch"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
