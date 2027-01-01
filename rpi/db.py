from __future__ import annotations
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources(
  source_id TEXT PRIMARY KEY, kind TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS items(
  item_id TEXT PRIMARY KEY, name TEXT, division TEXT, tier TEXT, base_unit TEXT, spec TEXT);
CREATE TABLE IF NOT EXISTS weights(
  item_id TEXT PRIMARY KEY, weight REAL, weight_source TEXT);
CREATE TABLE IF NOT EXISTS raw_snapshots(
  snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT, source_id TEXT, fetched_at TEXT, url TEXT,
  params_json TEXT, http_status INTEGER, sha256 TEXT, path TEXT, n_bytes INTEGER);
CREATE TABLE IF NOT EXISTS products(
  sku_id TEXT PRIMARY KEY, source_id TEXT, source_sku TEXT, item_id TEXT, title TEXT,
  qty_base REAL, base_unit TEXT, first_seen TEXT, last_seen TEXT, match_status TEXT DEFAULT 'auto');
CREATE TABLE IF NOT EXISTS observations(
  obs_date TEXT, sku_id TEXT, pincode TEXT, price REAL, regular_price REAL,
  unit_price REAL, regular_unit_price REAL, in_stock INTEGER, on_promo INTEGER,
  delivery_fee REAL, snapshot_id INTEGER, fetched_at TEXT,
  PRIMARY KEY(obs_date, sku_id, pincode));
CREATE INDEX IF NOT EXISTS ix_obs_sku ON observations(sku_id);
CREATE TABLE IF NOT EXISTS collector_runs(
  run_id INTEGER PRIMARY KEY AUTOINCREMENT, source_id TEXT, started_at TEXT, finished_at TEXT,
  status TEXT, n_records INTEGER, n_accepted INTEGER, n_rejected INTEGER, message TEXT);
CREATE TABLE IF NOT EXISTS index_results(
  run_id TEXT, variant TEXT, period TEXT, level TEXT, key TEXT, value REAL, lo REAL, hi REAL);
CREATE INDEX IF NOT EXISTS ix_res_run ON index_results(run_id, variant);
CREATE TABLE IF NOT EXISTS index_diagnostics(
  run_id TEXT, variant TEXT, period TEXT, metric TEXT, key TEXT, value REAL);
CREATE TABLE IF NOT EXISTS index_runs(
  run_id TEXT PRIMARY KEY, built_at TEXT, is_demo INTEGER, weights_source TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS official_series(
  series_id TEXT, period TEXT, value REAL, source_url TEXT, PRIMARY KEY(series_id, period));
CREATE TABLE IF NOT EXISTS nowcasts(
  series_id TEXT, period TEXT, made_at TEXT, nowcast_mom REAL, PRIMARY KEY(series_id, period, made_at));
"""


def connect(path: str | Path) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


# Index builds are stored in full (every variant/level) in index_results, so the committed
# warehouse grew by ~0.7 MB/day - one whole build per daily refresh - until data/rpi.sqlite
# crossed GitHub's 100 MB per-file push limit (2026-12-27: "File data/rpi.sqlite is 100.23 MB;
# this exceeds GitHub's file size limit"). The last KEEP_FULL_INDEX_RUNS builds are kept in
# full; older builds keep only their level='total' rows (see prune_index_history).
KEEP_FULL_INDEX_RUNS = 12


def prune_index_history(conn: sqlite3.Connection, keep_runs: int = KEEP_FULL_INDEX_RUNS) -> int:
    """Drop superseded index-build detail so the committed DB stays well under 100 MB.

    index_results/index_diagnostics are derived output: the engine re-runs from
    observations/weights every refresh, and every reader except the revision analysis
    (rpi/nowcast_eval.revisions, total level only) reads just the latest build
    (publish.load_run, econ.items). So for all but the most recent `keep_runs` builds:

    * delete index_results rows with level != 'total' (the bulk: item/division detail),
    * delete all index_diagnostics rows,
    * keep the index_runs row and the level='total' rows, so revisions() still sees the
      full vintage history of the published series.

    The warehouse itself (observations, products, ...) is untouched, nothing here needs a
    history rewrite (older DB blobs in git history remain recoverable), and the trailing
    VACUUM reclaims the freed pages - without it the file size would not shrink.
    Idempotent: a second call with the same keep_runs deletes nothing.

    Returns the number of builds whose detail was pruned by this call (0 if there was
    nothing left to prune, e.g. on a second call or a DB already within keep_runs).
    """
    if keep_runs < 1:
        raise ValueError("keep_runs must be >= 1 (the latest build must always be kept in full)")
    runs = [r[0] for r in conn.execute(
        "SELECT run_id FROM index_runs ORDER BY built_at DESC, run_id DESC")]
    if len(runs) <= keep_runs:
        return 0
    keep = runs[:keep_runs]
    placeholders = ", ".join("?" * len(keep))
    # Builds beyond keep_runs stay in index_runs (for their total-level history), so count
    # only those still holding detail rows: an already-pruned DB must be a true no-op
    # (in particular, no VACUUM rewrite when the workflow calls this a second time).
    pending = conn.execute(
        f"SELECT COUNT(*) FROM ("
        f"SELECT run_id FROM index_results WHERE level != 'total' AND run_id NOT IN ({placeholders}) "
        f"UNION SELECT run_id FROM index_diagnostics WHERE run_id NOT IN ({placeholders}))",
        (*keep, *keep)).fetchone()[0]
    if not pending:
        return 0
    conn.execute(f"DELETE FROM index_results WHERE level != 'total' AND run_id NOT IN ({placeholders})", keep)
    conn.execute(f"DELETE FROM index_diagnostics WHERE run_id NOT IN ({placeholders})", keep)
    conn.commit()
    conn.execute("VACUUM")
    return pending
