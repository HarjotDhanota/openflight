"""PROTOCOL addendum 15: the application's own raw replay route, unmodified, for one shot of the session named by
AUDIT_SESSION. Keeps only the replay record (results/<prefix>shot<N>/replay.json). Writes nothing into the session
folder and reads no face photo. This is the step that has to run before system_run.py on a new session.
Run from the application's root with the application and this folder on PYTHONPATH.
Usage: AUDIT_SESSION=<sessions/name.json> replay_any.py <shot> [<shot> ...]"""
import contextlib
import json
import subprocess
import sys
import time
from pathlib import Path

from scripts.analysis import replay_raw_fusion as raw

import common

APP = Path("F:/Coding/OpenFlight/openflight-integration")
if common.SESSION is None:
    raise SystemExit("set AUDIT_SESSION (the four development shots were replayed by replay_capture.py)")
head = subprocess.check_output(["git", "-C", str(APP), "rev-parse", "HEAD"], text=True).strip()
log = common.session_log()
for shot in (int(v) for v in sys.argv[1:]):
    out = common.replay_json(shot).parent
    out.mkdir(parents=True, exist_ok=True)
    args = [str(log), str(shot), "--camera", "--iwr", "--full-shot", "--timing-coverage", "--output", str(out / "replay.json")]
    started = time.perf_counter()
    error, code = None, None
    try:
        with (out / "stdout.txt").open("w") as so, (out / "stderr.txt").open("w") as se:
            with contextlib.redirect_stdout(so), contextlib.redirect_stderr(se):
                code = raw.main(args)
    except Exception as exc:  # recorded, not hidden
        error = {"type": type(exc).__name__, "message": str(exc)}
    (out / "RUN.json").write_text(json.dumps({"application_head": head, "session": common.SESSION["name"], "args": args, "returncode": code, "exception": error,
                                              "elapsed_s": round(time.perf_counter() - started, 2)}, indent=1))
    print("%s shot %d: return %s, error %s, replay.json written: %s" % (common.SESSION["name"], shot, code, error, (out / "replay.json").exists()))
