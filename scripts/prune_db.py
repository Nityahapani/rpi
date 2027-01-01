"""Trim superseded index builds out of data/rpi.sqlite (nightly maintenance).

Every index build stores its full series in index_results, so the committed warehouse
grew by ~0.7 MB/day until it crossed GitHub's 100 MB per-file push limit on 2026-12-27
(the daily refresh could collect and publish, but its final push was rejected: GH001).
This script only deletes derived detail - the item/division rows and diagnostics of
builds older than the latest KEEP_FULL_INDEX_RUNS, whose total-level rows (the vintage
history revisions() reads) are kept, and VACUUMs. The warehouse tables (observations,
products, ...) are untouched; detail of older builds remains recoverable from the
pre-prune DB blobs in git history.

Run by .github/workflows/prune-db.yml every night after the daily refresh, and safe to
run by hand before committing a locally refreshed DB:

    python3 scripts/prune_db.py [DB_PATH] [--keep N] [--max-mib N]

Exits non-zero if the DB is still larger than --max-mib (default 50) after pruning,
which would mean the warehouse itself - not superseded builds - is driving the size
and needs investigation rather than a bigger prune.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rpi import db  # noqa: E402

DEFAULT_MAX_MIB = 50.0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("path", nargs="?", default=str(ROOT / "data/rpi.sqlite"),
                    help="database to prune (default: data/rpi.sqlite under the repo root)")
    ap.add_argument("--keep", type=int, default=db.KEEP_FULL_INDEX_RUNS,
                    help=f"most recent index builds to keep in full (default: {db.KEEP_FULL_INDEX_RUNS})")
    ap.add_argument("--max-mib", type=float, default=DEFAULT_MAX_MIB,
                    help=f"fail if the pruned DB is still larger than this many MiB (default: {DEFAULT_MAX_MIB:.0f})")
    args = ap.parse_args(argv)

    path = Path(args.path)
    before = path.stat().st_size / 1048576 if path.exists() else 0.0
    conn = db.connect(path)
    try:
        n = db.prune_index_history(conn, keep_runs=args.keep)
    finally:
        conn.close()
    after = path.stat().st_size / 1048576 if path.exists() else 0.0
    print(f"pruned superseded build detail for {n} run(s); "
          f"kept latest {args.keep} builds in full + total-level history for every build")
    print(f"{path}: {before:.1f} -> {after:.1f} MiB")
    if after > args.max_mib:
        print(f"ERROR: {path} is still {after:.1f} MiB after pruning (limit {args.max_mib:.0f} MiB) - "
              "the warehouse itself is driving the size; investigate before pushing.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
