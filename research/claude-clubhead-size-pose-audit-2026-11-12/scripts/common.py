"""Shared read-only loaders for this audit. Nothing here writes outside the audit folder.

By default everything points at the one session this audit was built on (harjot-outdoor-test-2, arm6). Setting the
environment variable AUDIT_SESSION to a JSON file {"name": ..., "run_dir": ..., "prefix": ...} points the frame and
replay loaders at another session's run folder (PROTOCOL addendum 15): captures are then found from that session's
own log, and its replays are kept under results/<prefix>shot<N>/."""
import json
import os
from pathlib import Path

import numpy as np

ROOT = Path("F:/Coding/OpenFlight/research/fusion-timing-replay-2026-11-05/run-002/package/sessions/harjot-outdoor-test-2/arm6/paired/run-01")
AUDIT = Path(__file__).resolve().parents[1]
# shot number -> capture folder, from the session log's camera_capture events (results/inventory.out.txt)
CAPTURES = {
    1: "camera_20261027_170649_455_001",
    2: "camera_20261027_170845_065_003",
    3: "camera_20261027_171034_000_004",
    4: "camera_20261027_171231_622_005",
}
ROI_ORIGIN = (97, 107)  # prepared-image origin in the 640x400 frame for shot 1 (ball 282.63 -> 185.63, 202.72 -> 95.72)

SESSION = None
if os.environ.get("AUDIT_SESSION"):
    SESSION = json.loads(Path(os.environ["AUDIT_SESSION"]).read_text())
    ROOT = Path(SESSION["run_dir"])
PREFIX = SESSION["prefix"] if SESSION else ""
_LOG_CAPTURES = None


def session_log():
    logs = sorted(ROOT.glob("session_*.jsonl"))
    if len(logs) != 1:
        raise FileNotFoundError("expected one session_*.jsonl in %s, found %d" % (ROOT, len(logs)))
    return logs[0]


def log_captures():
    """shot number -> capture folder name, read from the session log's camera_capture events."""
    global _LOG_CAPTURES
    if _LOG_CAPTURES is None:
        found = {}
        for line in session_log().read_text().splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if (e.get("type") or e.get("event") or e.get("entry_type")) != "camera_capture":
                continue
            d = e.get("data", e)
            where = d.get("output_dir") or d.get("capture_path") or d.get("path")
            if d.get("shot_number") is not None and where:
                found[int(d["shot_number"])] = str(where).replace("\\", "/").rstrip("/").split("/")[-1]
        _LOG_CAPTURES = found
    return _LOG_CAPTURES


def capture_dir(shot):
    if SESSION is None:
        return ROOT / "arm6/camera" / CAPTURES[shot]
    name = log_captures()[shot]
    hits = sorted(ROOT.glob("*/camera/" + name))
    if len(hits) != 1:
        raise FileNotFoundError("capture %s: %d folders under %s" % (name, len(hits), ROOT))
    return hits[0]


def frames(shot):
    z = np.load(capture_dir(shot) / "frames.npz")
    return z["frames"], z["sensor_timestamp_ns"]


def replay_json(shot):
    """Where the unmodified application replay of this shot is kept."""
    return AUDIT / "results" / ("%sshot%d" % (PREFIX, shot)) / "replay.json"


PRIOR = Path("F:/Coding/OpenFlight/research/claude-clubhead-pose-ml-audit-2026-11-12/results")


def prepared(shot):
    """(replay state, arrays) of the unmodified application replay of one shot: this audit's results/shotN if present,
    else the earlier audit's (application 30f90bdd; prepared pixels do not depend on the fitter change since)."""
    for base in (AUDIT / "results", PRIOR):
        folder = base / ("shot%d" % shot)
        if (folder / "placement.json").exists():
            return json.loads((folder / "placement.json").read_text()), np.load(folder / "arrays.npz")
    raise FileNotFoundError(shot)
