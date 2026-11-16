"""PROTOCOL addendum 16: how far each input moves the frozen runner's reading. One input at a time, everything
downstream recomputed the runner's own way. Reads no mark. Writes results/BUDGET.txt and results/budget.json.
Usage: budget.py"""
import json
import math

import numpy as np

import common
import setup_free as sf
import system_run as sr
from common import AUDIT

OUT = []


def say(t=""):
    OUT.append(t)
    print(t, flush=True)


WHOLE = (("range +5 %", {"range": 1.05}), ("focal and range +5 %", {"range": 1.05, "focal": 1.05}), ("club speed +5 %", {"club_speed": 1.05}))
PLACE = (("mid-contact +0.2 ms", {"t_mid": 0.2}), ("loft +3 deg", {"loft": 3.0}), ("face +3 deg", {"face": 3.0}), ("roll +2 deg", {"roll": 2.0}),
         ("rim thickness +1 mm", {"rim_mm": 1.0}), ("top edge +1 px", {"top_px": 1.0}), ("ferrule after +1 px", {"ferrule_after_px": 1.0}))


def reading(r):
    return (r["impact"]["from_toe"], r["impact"]["above_le"]) if r["status"] == "read" else None


record = {}
for n in (1, 2, 3, 4):
    rec, ctx = sr.prepare(n)
    base = sr.finish(n, dict(rec), ctx) if ctx is not None else rec
    b = reading(base)
    record[str(n)] = {"base": b, "shifts": {}}
    if b is None:
        say("SHOT %d: no base reading (%s)" % (n, base.get("reason")))
        continue
    replay = json.loads(common.replay_json(n).read_text())
    br = replay["stages"]["full_shot"]["camera_fusion_context"]["ball_range"]
    range_rel = float(br["uncertainty"]) / float(br["value"])
    track = ctx[0]
    say("SHOT %d   base reading %.1f / %.1f mm (from toe / above leading edge); application's range uncertainty %.0f %%" % (n, b[0], b[1], 100.0 * range_rel))
    for label, change in PLACE:
        for k, v in change.items():
            sr.PERTURB[k] = v
        r = reading(sr.finish(n, dict(rec), ctx))
        for k in change:
            sr.PERTURB[k] = 0.0
        d = None if r is None else (r[0] - b[0], r[1] - b[1])
        record[str(n)]["shifts"][label] = d
        say("   %-24s -> %s" % (label, "no reading" if d is None else "%+5.1f mm heel-toe, %+5.1f mm height" % d))
    for label, change in WHOLE:
        for k, v in change.items():
            sf.PERTURB[k] = v
        r = reading(sr.run_shot(n))
        for k in change:
            sf.PERTURB[k] = 1.0
        d = None if r is None else (r[0] - b[0], r[1] - b[1])
        record[str(n)]["shifts"][label] = d
        say("   %-24s -> %s" % (label, "no reading" if d is None else "%+5.1f mm heel-toe, %+5.1f mm height" % d))
    # a budget from stated uncertainties: the application's range sigma, 8 % focal, 0.1 ms contact, 1 px on each edge
    sh = record[str(n)]["shifts"]
    terms = {"range (application's sigma)": ("range +5 %", range_rel / 0.05), "focal 8 %": ("focal and range +5 %", 0.08 / 0.05), "contact time 0.1 ms": ("mid-contact +0.2 ms", 0.5),
             "top edge 1 px": ("top edge +1 px", 1.0), "ferrule 1 px": ("ferrule after +1 px", 1.0), "rim 1 mm": ("rim thickness +1 mm", 1.0), "loft 3 deg": ("loft +3 deg", 1.0), "face 3 deg": ("face +3 deg", 1.0)}
    tot = [0.0, 0.0]
    parts = []
    for name, (key, scale) in terms.items():
        if sh.get(key) is None:
            continue
        a, c = sh[key][0] * scale, sh[key][1] * scale
        tot[0] += a * a
        tot[1] += c * c
        parts.append("%s %.1f/%.1f" % (name, abs(a), abs(c)))
    record[str(n)]["budget"] = [math.sqrt(tot[0]), math.sqrt(tot[1])]
    say("   BUDGET (root sum of squares): +-%.1f mm heel-toe, +-%.1f mm height   [%s]" % (math.sqrt(tot[0]), math.sqrt(tot[1]), "; ".join(parts)))
    say()
    (AUDIT / "results" / "BUDGET.txt").write_text("\n".join(OUT) + "\n")
    (AUDIT / "results" / "budget.json").write_text(json.dumps(record, indent=1, default=float))
say("done")
(AUDIT / "results" / "BUDGET.txt").write_text("\n".join(OUT) + "\n")
