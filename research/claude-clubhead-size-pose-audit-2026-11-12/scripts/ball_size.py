"""PROTOCOL addendum 17: the resting ball's diameter by the steepest radial fall of brightness on the upper arc of the
median reference image, beside the application's rim fit and the half-level routine; three truth-free checks.
Reads no face photo and no mark. Writes results/BALL-SIZE.txt, results/ball-size.json, figures/ball-size.png.
Usage: ball_size.py"""
import json
import math

import cv2
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import least_squares

import ball_flight_lib as bf
import common
import observe
from common import AUDIT

OUT = []
BALL_MM, FOCAL = 42.67, 1000.0001
ARC = (-20.0, 200.0)


def say(t=""):
    OUT.append(t)
    print(t)


def sample(img, x, y):
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - x0, y - y0
    return img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x0 + 1] * fx * (1 - fy) + img[y0 + 1, x0] * (1 - fx) * fy + img[y0 + 1, x0 + 1] * fx * fy


def edges(img, centre, radius, arc):
    """Steepest outward fall of brightness on each ray: (N, 3) of x, y, ray angle in degrees."""
    out = []
    rs = np.arange(0.55 * radius, 1.6 * radius, 0.1)
    for ang in np.arange(arc[0], arc[1] + 0.01, 3.0):
        d = np.array([math.cos(math.radians(ang)), -math.sin(math.radians(ang))])
        prof = sample(img, centre[0] + rs * d[0], centre[1] + rs * d[1])
        prof = cv2.GaussianBlur(prof.reshape(1, -1).astype(np.float32), (0, 0), 5.0).ravel()      # 0.5 px at 0.1 px steps
        g = np.gradient(prof, 0.1)
        lo, hi = int(np.searchsorted(rs, 0.75 * radius)), int(np.searchsorted(rs, 1.35 * radius))
        i = lo + int(np.argmin(g[lo:hi]))
        if g[i] > -3.0 or i <= lo or i >= hi - 1:
            continue
        den = g[i - 1] - 2 * g[i] + g[i + 1]
        sub = 0.5 * (g[i - 1] - g[i + 1]) / den if den > 1e-9 else 0.0
        r = rs[i] + sub * 0.1
        out.append((centre[0] + r * d[0], centre[1] + r * d[1], ang))
    return np.asarray(out).reshape(-1, 3)


def circle(pts, guess):
    sol = least_squares(lambda p: np.hypot(pts[:, 0] - p[0], pts[:, 1] - p[1]) - p[2], guess, loss="soft_l1", f_scale=0.3)
    r = np.hypot(pts[:, 0] - sol.x[0], pts[:, 1] - sol.x[1]) - sol.x[2]
    return sol.x, float(np.sqrt(np.mean(r ** 2)))


def gradient_ball(img, guess_xy, guess_r):
    c, r = np.array(guess_xy, dtype=float), float(guess_r)
    pts, rms = None, math.nan
    for _ in range(4):
        pts = edges(img, c, r, ARC)
        if len(pts) < 12:
            return None
        p, rms = circle(pts, [c[0], c[1], r])
        c, r = p[:2], float(p[2])
    left = pts[pts[:, 2] >= 90.0]
    right = pts[pts[:, 2] <= 90.0]
    r_left = circle(left, [c[0], c[1], r])[0][2] if len(left) >= 8 else math.nan
    r_right = circle(right, [c[0], c[1], r])[0][2] if len(right) >= 8 else math.nan
    return {"centre": c, "radius": r, "rms": rms, "n": len(pts), "r_left": float(r_left), "r_right": float(r_right), "points": pts}


def plane_misfit(ranges, betas):
    """rms of ln(range / model) after fitting one pitch and one height H: range = H / sin(pitch + beta)."""
    def res(p):
        return [math.log(r / (p[0] / math.sin(math.radians(p[1] + b)))) for r, b in zip(ranges, betas)]
    best = None
    for h0 in (40.0, 60.0, 80.0):
        for p0 in (1.2, 2.0, 3.0):
            sol = least_squares(res, [h0, p0], bounds=([5.0, 0.5], [300.0, 8.0]))
            if best is None or sol.cost < best.cost:
                best = sol
    return float(np.sqrt(np.mean(np.asarray(res(best.x)) ** 2))), float(best.x[0]), float(best.x[1])


record = {}
fig, axs = plt.subplots(1, 4, figsize=(26, 7))
for ax, n in zip(axs, (1, 2, 3, 4)):
    replay = json.loads(common.replay_json(n).read_text())
    ctx = replay["stages"]["full_shot"]["camera_fusion_context"]
    box, det = ctx["box_resting_ball"], ctx["ball_range"]["details"]
    full, _ts = common.frames(n)
    ref, _sigma = observe.reference(full)
    g = gradient_ball(ref, (box["x_px"], box["y_px"]), box["diameter_px"] / 2.0)
    h = bf.measure(ref, np.array([box["x_px"], box["y_px"]]), box["diameter_px"] / 2.0, (-10.0, 190.0))
    d_app = box["diameter_px"]
    lens = 1000.0 * det["lens_distance_m"]
    beta = math.degrees(math.atan2(box["y_px"] - (full.shape[1] / 2.0 - 0.5), FOCAL))
    say("SHOT %d   application: diameter %.2f px (%s, +-%.2f), lens distance %.0f mm" % (n, d_app, box["diameter_support"], box["diameter_sigma_px"], lens))
    say("   half-level arc (my earlier routine): diameter %s" % ("not found" if h is None else "%.2f px = %+.1f %% against the application's" % (2 * h["radius"], 100 * (2 * h["radius"] / d_app - 1))))
    if g is None:
        say("   steepest-fall arc: NOT FOUND")
        record[str(n)] = {"d_app": d_app, "lens_mm": lens, "beta": beta, "d_grad": None}
        continue
    d_new = 2 * g["radius"]
    say("   steepest-fall arc: diameter %.2f px = %+.1f %% against the application's; %d rays, circle rms %.2f px; left arc %.2f px, right arc %.2f px (differ %.1f %%); distance %.0f mm" % (
        d_new, 100 * (d_new / d_app - 1), g["n"], g["rms"], 2 * g["r_left"], 2 * g["r_right"], 100 * abs(g["r_left"] - g["r_right"]) / g["radius"], lens * d_app / d_new))
    record[str(n)] = {"d_app": d_app, "lens_mm": lens, "beta": beta, "d_grad": d_new, "d_half": None if h is None else 2 * h["radius"], "left_right_pct": 100 * abs(g["r_left"] - g["r_right"]) / g["radius"],
                      "range_new_mm": lens * d_app / d_new, "centre": g["centre"].tolist()}
    c = g["centre"]
    x0, y0 = int(c[0]) - 22, int(c[1]) - 22
    ax.imshow(ref[y0:y0 + 44, x0:x0 + 44], cmap="gray", interpolation="nearest", extent=(x0 - .5, x0 + 43.5, y0 + 43.5, y0 - .5))
    ax.scatter(g["points"][:, 0], g["points"][:, 1], s=14, c="#39ff14", label="steepest fall")
    ax.add_patch(plt.Circle(tuple(c), g["radius"], fill=False, color="#39ff14", linewidth=1.0))
    ax.add_patch(plt.Circle((box["x_px"], box["y_px"]), d_app / 2.0, fill=False, color="#ff8c00", linewidth=1.0, linestyle="--"))
    if h is not None:
        ax.add_patch(plt.Circle(tuple(h["centre"]), h["radius"], fill=False, color="#00e5ff", linewidth=0.8, linestyle=":"))
    ax.set_title("shot %d: new %.2f px (green), application %.2f (orange), half-level (cyan)" % (n, d_new, d_app), fontsize=9)
    ax.tick_params(labelsize=6)
fig.tight_layout()
fig.savefig(AUDIT / "figures" / "ball-size.png", dpi=70)

ok_all = all(record[str(n)].get("d_grad") is not None for n in (1, 2, 3, 4))
say()
if not ok_all:
    say("RULES: not evaluable, the ball was not measured on every shot.")
else:
    a = abs(record["1"]["d_grad"] / record["1"]["d_app"] - 1) * 100
    b = max(record[str(n)]["left_right_pct"] for n in (1, 2, 3, 4))
    betas = [record[str(n)]["beta"] for n in (1, 2, 3, 4)]
    mis_app, h_app, p_app = plane_misfit([record[str(n)]["lens_mm"] for n in (1, 2, 3, 4)], betas)
    mis_new, h_new, p_new = plane_misfit([record[str(n)]["range_new_mm"] for n in (1, 2, 3, 4)], betas)
    say("RULE (a) shot 1 within 2 %% of the application's all-round rim: %.1f %% -> %s" % (a, "pass" if a <= 2.0 else "FAIL"))
    say("RULE (b) left and right arcs within 3 %% on every shot: worst %.1f %% -> %s" % (b, "pass" if b <= 3.0 else "FAIL"))
    say("RULE (c) one pitch and one height for all four: misfit %.1f %% with the application's distances (height %.0f mm, pitch %.2f deg), %.1f %% with the new (height %.0f mm, pitch %.2f deg) -> %s" % (
        100 * mis_app, h_app, p_app, 100 * mis_new, h_new, p_new, "pass" if mis_new < mis_app else "FAIL"))
    record["rules"] = {"a_pct": a, "b_pct": b, "c_app_pct": 100 * mis_app, "c_new_pct": 100 * mis_new, "run_the_runner": bool(a <= 2.0 and b <= 3.0)}
    say("-> %s" % ("(a) and (b) hold: the runner may be run once with the new distances." if a <= 2.0 and b <= 3.0 else "the runner is NOT run with these distances."))
(AUDIT / "results" / "BALL-SIZE.txt").write_text("\n".join(OUT) + "\n")
(AUDIT / "results" / "ball-size.json").write_text(json.dumps(record, indent=1, default=float))
