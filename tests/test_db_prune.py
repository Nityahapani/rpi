"""db.prune_index_history: superseded builds lose their detail, the warehouse and the
total-level vintage history do not. Regression tests for the 2026-12-27 failure where
data/rpi.sqlite crossed GitHub's 100 MB push limit (GH001) and the daily bot could not push.
"""
import subprocess
import sys

import pytest

from rpi import db
from rpi.config import ROOT
from rpi.nowcast_eval import revisions
from rpi.publish import load_run

ITEM_ROWS_PER_RUN = 5
DIAG_ROWS_PER_RUN = 3


def _seed(conn, n_runs: int) -> list[str]:
    """n_runs synthetic builds (oldest first), each with total + item + division rows and diagnostics."""
    conn.execute("INSERT INTO sources VALUES('test', 'synthetic', 'prune test')")
    run_ids = []
    for i in range(n_runs):
        run_id = f"run{i + 1:03d}"
        run_ids.append(run_id)
        conn.execute("INSERT INTO index_runs VALUES(?,?,?,?,?)",
                     (run_id, f"2026-01-{i + 1:02d}T00:00:00+00:00", 0, "test weights", ""))
        conn.execute("INSERT INTO index_results VALUES(?,?,?,?,?,?,?,?)",
                     (run_id, "jevons_chain", "2026-01", "total", "ALL", 100.0 + i, None, None))
        conn.execute("INSERT INTO index_results VALUES(?,?,?,?,?,?,?,?)",
                     (run_id, "jevons_chain", "2026-02", "total", "ALL", 101.0 + i, 99.0, 103.0))
        for j in range(ITEM_ROWS_PER_RUN):
            conn.execute("INSERT INTO index_results VALUES(?,?,?,?,?,?,?,?)",
                         (run_id, "jevons_chain", "2026-01", "item", f"F{j:03d}", 100.0 + j, None, None))
        conn.execute("INSERT INTO index_results VALUES(?,?,?,?,?,?,?,?)",
                     (run_id, "jevons_chain", "2026-01", "division", "01", 100.0, None, None))
        for j in range(DIAG_ROWS_PER_RUN):
            conn.execute("INSERT INTO index_diagnostics VALUES(?,?,?,?,?,?)",
                         (run_id, "jevons_chain", "2026-01", "weight_coverage", "ALL", 0.9))
    conn.commit()
    return run_ids


def _count(conn, sql, params=()):
    return conn.execute(sql, params).fetchone()[0]


def test_prune_keeps_latest_builds_full_and_total_history_for_older_ones(tmp_path):
    conn = db.connect(tmp_path / "t.sqlite")
    run_ids = _seed(conn, 15)

    assert db.prune_index_history(conn, keep_runs=3) == 12

    # index_runs metadata is never deleted
    assert _count(conn, "SELECT COUNT(*) FROM index_runs") == 15
    # latest 3 builds are intact, item/division detail included
    latest = run_ids[-1]
    assert _count(conn, "SELECT COUNT(*) FROM index_results WHERE run_id=? AND level='item'", (run_ids[-3],)) == ITEM_ROWS_PER_RUN
    assert _count(conn, "SELECT COUNT(*) FROM index_results WHERE run_id=? AND level='item'", (latest,)) == ITEM_ROWS_PER_RUN
    assert _count(conn, "SELECT COUNT(*) FROM index_diagnostics WHERE run_id=?", (latest,)) == DIAG_ROWS_PER_RUN
    # older builds: total-level rows survive, detail and diagnostics are gone
    oldest = run_ids[0]
    assert _count(conn, "SELECT COUNT(*) FROM index_results WHERE run_id=? AND level='total'", (oldest,)) == 2
    assert _count(conn, "SELECT COUNT(*) FROM index_results WHERE run_id=? AND level != 'total'", (oldest,)) == 0
    assert _count(conn, "SELECT COUNT(*) FROM index_diagnostics WHERE run_id=?", (oldest,)) == 0
    # the warehouse itself is untouched
    assert _count(conn, "SELECT COUNT(*) FROM sources WHERE source_id='test'") == 1
    # publish still loads the latest build in full ...
    meta, res, diag = load_run(conn)
    assert meta["run_id"] == latest
    assert len(res) > 0 and len(diag) == DIAG_ROWS_PER_RUN
    # ... and the revision analysis still sees every vintage of the published total
    assert revisions(conn)["n_runs"] == 15


def test_prune_is_idempotent_and_noop_when_within_keep(tmp_path):
    conn = db.connect(tmp_path / "t.sqlite")
    _seed(conn, 5)
    assert db.prune_index_history(conn, keep_runs=12) == 0
    assert _count(conn, "SELECT COUNT(*) FROM index_results") == 5 * (2 + ITEM_ROWS_PER_RUN + 1)

    assert db.prune_index_history(conn, keep_runs=2) == 3
    rows_after_first = _count(conn, "SELECT COUNT(*) FROM index_results")
    assert db.prune_index_history(conn, keep_runs=2) == 0
    assert _count(conn, "SELECT COUNT(*) FROM index_results") == rows_after_first


def test_prune_refuses_to_drop_the_latest_build(tmp_path):
    conn = db.connect(tmp_path / "t.sqlite")
    _seed(conn, 3)
    with pytest.raises(ValueError):
        db.prune_index_history(conn, keep_runs=0)


def test_prune_script_prunes_and_enforces_size_limit(tmp_path):
    """scripts/prune_db.py (what the nightly workflow runs) works end-to-end on a file DB."""
    dbp = tmp_path / "t.sqlite"
    conn = db.connect(dbp)
    _seed(conn, 15)
    conn.close()
    script = str(ROOT / "scripts" / "prune_db.py")

    run = subprocess.run([sys.executable, script, str(dbp)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert "pruned superseded build detail for 3 run(s)" in run.stdout  # default keep = 12, so 3 of 15 pruned
    assert "MiB" in run.stdout

    conn = db.connect(dbp)
    assert _count(conn, "SELECT COUNT(*) FROM index_results WHERE level='total'") == 15 * 2
    conn.close()

    # second run is a no-op for the DB but must fail the size guard when the limit is tiny
    run = subprocess.run([sys.executable, script, str(dbp), "--max-mib", "0.0001"],
                         capture_output=True, text=True)
    assert run.returncode == 1
    assert "still" in run.stderr and "MiB after pruning" in run.stderr
