"""Scenario jobs of the second sensing comparison (analysis/sensing-comparison-2.md) and the metrics they report.

Every job boots its own emulated keyboard, so jobs run in parallel and each one is reproducible from its seed. The
same seeds give every firmware the same text, timing, depths and noise settings (the noise draws themselves differ,
because each firmware samples in its own order).

Jobs:
- base:   the first comparison's scenarios (compare.run), a tap-width scan and the scan period.
- corpus: warm-up taps, slow sweeps of the 27 corpus keys (static press and release points), a 2,000-keystroke
          typing corpus, then the sweeps again (drift over the session).
- sigma:  a 400-keystroke corpus at noise sigma x0.5, x1, x2, x4.
- spike:  the same corpus with 1 ms, +2000-count spikes on random corpus keys at 0.1, 1 and 10 per second.
- cold:   press points before a key's first full press after power-up, and after a power-up with fingers resting
          on the home row.
"""
import math
import random
import statistics as st
import time

import model
from model import Path, Noise, stroke

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
CORPUS_KEYS = list(LETTERS) + ["Space"]
HOME = ["A", "S", "D", "F", "J", "K", "L"]
COLD_KEYS = ["Z", "X", "C", "V", "B", "N", "M", "W", "E", "R", "T", "Y"]
CORPUS_SEED = 20261220      # text, timing and depths: the same for every firmware
DEPTH_MARGIN = 0.1          # mm: a stroke counts as "past the point" when it reaches the static point + this

# Common English words (with doubled letters and rolls such as "th", "ing", "ould").
WORDS = """the of and to in is you that it he was for on are as with his they at be this have from or one had by
word but not what all were we when your can said there use an each which she do how their if will up other about out
many then them these so some her would make like him into time has look two more write go see number no way could
people my than first water been call who oil its now find long down day did get come made may part over new sound take
only little work know place year live me back give most very after thing our just name good sentence man think say
great where help through much before line right too mean old any same tell boy follow came want show also around form
three small set put end does another well large must big even such because turn here why ask went men read need land
different home us move try kind hand picture again change off play spell air away animal house point page letter
mother answer found study still learn should world high every near add food between own below country plant last
school father keep tree never start city earth eye light thought head under story saw left few while along might close
something seem next hard open example begin life always those both paper together got group often run important until
children side feet car mile night walk white sea began grow took river four carry state once book hear stop without
second later miss idea enough eat face watch far really almost let above girl sometimes mountain cut young talk soon
list song being leave family quick question quite jump zero lazy fox box size puzzle quiz""".split()


# ---- typing corpus ----------------------------------------------------------------------------------------------
def make_corpus(seed, n, travel, t_start=500.0):
    """n keystrokes of English words at 60-120 wpm (redrawn every 4-12 words, with a 0.3-0.9 s pause).

    Inter-key interval: 12000/wpm ms x lognormal(0, 0.35), 25-900 ms. Dwell (start of the downstroke to the end of
    the upstroke): lognormal, median 95 ms, sigma 0.3, 45-260 ms; ramps take 30 % of it each (8-25 ms). Depth: 75 %
    bottom out, 20 % 0.80-0.97 of travel, 5 % 0.60-0.80 of travel. Keystrokes overlap whenever the interval is shorter
    than the dwell (rollover). A key is never struck again before its previous stroke has ended + 15 ms."""
    rng = random.Random(seed)
    out, t, last_end = [], t_start, {}
    wpm, left = rng.uniform(60, 120), rng.randint(4, 12)
    while len(out) < n:
        for ch in rng.choice(WORDS) + " ":
            if len(out) >= n:
                break
            key = "Space" if ch == " " else ch.upper()
            t += min(max(12000.0 / wpm * rng.lognormvariate(0.0, 0.35), 25.0), 900.0)
            dur = min(max(rng.lognormvariate(math.log(95.0), 0.3), 45.0), 260.0)
            r = rng.random()
            frac = 1.0 if r < 0.75 else rng.uniform(0.80, 0.97) if r < 0.95 else rng.uniform(0.60, 0.80)
            if key in last_end and t < last_end[key] + 15.0:
                t = last_end[key] + 15.0
            out.append({"key": key, "t0": t, "dur": dur, "depth": frac * travel, "frac": frac, "wpm": wpm})
            last_end[key] = t + dur
        left -= 1
        if left == 0:
            t += rng.uniform(300, 900)
            wpm, left = rng.uniform(60, 120), rng.randint(4, 12)
    return out


def corpus_paths(strokes, seed, t_end):
    """Key paths for a corpus. Home-row fingers rest on their keys between strokes (0.1-0.5 mm, slow +-0.08 mm
    sway); every key carries a 0.015 mm, 9 Hz tremor."""
    rng = random.Random(seed + 1)
    rest = {k: rng.uniform(0.1, 0.5) for k in HOME}
    paths = {k: Path() for k in CORPUS_KEYS}
    for k, r in rest.items():
        paths[k].ramp(0.0, 200.0, 0.0, r)
    for s in strokes:
        r = rest.get(s["key"], 0.0)
        stroke(paths[s["key"]], s["t0"], s["dur"], s["depth"], start=r, back_to=r)
    for k, r in rest.items():
        paths[k].ramp(t_end, t_end + 200.0, r, 0.0)
        paths[k].wobble(200.0, t_end, 0.08, rng.uniform(0.3, 0.6), rng.uniform(0, 6.28))
    for k in CORPUS_KEYS:
        paths[k].wobble(0.0, t_end, 0.015, 9.0, rng.uniform(0, 6.28))
    return paths, rest


def cross(path, x, t0, t1, rising=True, step=0.05):
    t = t0
    while t < t1:
        v = path.x(t)
        if (v >= x) if rising else (v < x):
            return t
        t += step
    return None


def pct(xs, q):
    if not xs:
        return None
    xs = sorted(xs)
    i = (len(xs) - 1) * q
    lo, hi = int(math.floor(i)), int(math.ceil(i))
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)


def score_typing(strokes, ev, paths, press_x, rel_x, spikes=(), window_ms=80.0):
    """Match reported presses to intended keystrokes and count what went wrong. Returns a dict of metrics."""
    by_key = {}
    for i, s in enumerate(strokes):
        s = dict(s, i=i, downs=[], ups=[])
        strokes[i] = s
        by_key.setdefault(s["key"], []).append(s)
    ghosts = {"spike": 0, "rest": 0}
    ghost_t = []
    order = {}       # stroke index -> position of its first down in the event list
    for pos, (t, e, k) in enumerate(ev):
        cands = [s for s in by_key.get(k, []) if s["t0"] <= t <= s["t0"] + s["dur"] + window_ms]
        s = max(cands, key=lambda s: s["t0"]) if cands else None
        if e == "down":
            if s is None:
                hit = any(kk == k and t0 - 1 <= t <= t1 + 30 for kk, t0, t1, c in spikes)
                ghosts["spike" if hit else "rest"] += 1
                ghost_t.append((round(t, 2), k))
            else:
                if not s["downs"]:
                    order[s["i"]] = (t, pos)
                s["downs"].append(t)
        elif s is not None:
            s["ups"].append(t)
    n = len(strokes)
    lat_p, lat_r, depth_rep = [], [], []
    miss = {"past": 0, "near": 0, "short": 0}
    cls_n = {"past": 0, "near": 0, "short": 0}
    chatter = {"press": 0, "release": 0}
    for s in strokes:
        k, px, rx = s["key"], press_x.get(s["key"]), rel_x.get(s["key"])
        cls = "past" if px is None or s["depth"] >= px + DEPTH_MARGIN else \
            "near" if s["depth"] > px - DEPTH_MARGIN else "short"
        s["cls"] = cls
        cls_n[cls] += 1
        p = paths[k]
        if not s["downs"]:
            miss[cls] += 1
            continue
        d0 = s["downs"][0]
        depth_rep.append(p.x(d0))
        for extra in s["downs"][1:]:      # a second press within one physical keystroke
            chatter["release" if extra > s["t0"] + s["dur"] - min(max(0.3 * s["dur"], 8.0), 25.0) else "press"] += 1
        if cls == "past" and px is not None:
            tc = cross(p, px, s["t0"] - 1, s["t0"] + s["dur"], True)
            if tc is not None:
                lat_p.append(d0 - tc)
            if rx is not None and s["ups"]:
                tr = cross(p, rx, s["t0"] + s["dur"] * 0.5, s["t0"] + s["dur"] + 30, False)
                up = s["ups"][-1]
                if tr is not None:
                    lat_r.append(up - tr)
    # order: consecutive keystrokes on different keys, both reported
    inv = tie = pairs = roll_pairs = roll_err = 0
    srt = sorted(strokes, key=lambda s: s["t0"])
    for a, b in zip(srt, srt[1:]):
        if a["key"] == b["key"] or a["i"] not in order or b["i"] not in order:
            continue
        pairs += 1
        ta, tb = order[a["i"]][0], order[b["i"]][0]
        err = 1.0 if tb < ta else 0.5 if tb == ta else 0.0
        inv += tb < ta
        tie += tb == ta
        if b["t0"] < a["t0"] + a["dur"]:
            roll_pairs += 1
            roll_err += err
    per_k = 1000.0 / n
    extras = sum(chatter.values()) + sum(ghosts.values())
    return {
        "n": n, "classes": cls_n,
        "registered": sum(1 for s in strokes if s["downs"]),
        "missed": miss, "missed_per_1000": round(sum(miss.values()) * per_k, 2),
        "missed_past_per_1000": round(miss["past"] * per_k, 2),
        "extra": {"chatter_press": chatter["press"], "chatter_release": chatter["release"],
                  "ghost_rest": ghosts["rest"], "ghost_spike": ghosts["spike"]},
        "extra_per_1000": round(extras * per_k, 2),
        "ghosts": ghost_t[:50],
        "press_lat_ms": {"median": r2(pct(lat_p, 0.5)), "p5": r2(pct(lat_p, 0.05)), "p95": r2(pct(lat_p, 0.95)),
                         "n": len(lat_p), "mean": r2(st.mean(lat_p) if lat_p else None)},
        "release_lat_ms": {"median": r2(pct(lat_r, 0.5)), "p5": r2(pct(lat_r, 0.05)),
                           "p95": r2(pct(lat_r, 0.95)), "n": len(lat_r)},
        "jitter_ms": r2(pct(lat_p, 0.95) - pct(lat_p, 0.05)) if lat_p else None,
        "order": {"pairs": pairs, "inversions": inv, "ties": tie,
                  "errors_per_1000": round((inv + 0.5 * tie) * per_k, 2),
                  "roll_pairs": roll_pairs, "roll_errors": roll_err},
        "depth_at_report_mm": {"mean": r3(st.mean(depth_rep) if depth_rep else None),
                               "sd": r3(st.pstdev(depth_rep) if len(depth_rep) > 1 else None)},
        "lat_hist": hist(lat_p), "rel_hist": hist(lat_r),
    }


def r2(x):
    return None if x is None else round(x, 2)


def r3(x):
    return None if x is None else round(x, 3)


def hist(xs, w=1.0):
    h = {}
    for x in xs:
        b = math.floor(x / w) * w
        h[b] = h.get(b, 0) + 1
    return sorted(h.items())


# ---- building blocks ----------------------------------------------------------------------------------------------
def warm_up(b, keys):
    """One full-travel 150 ms tap per key, one key every 200 ms (RC1: every key learns its full-travel span)."""
    paths, t = {k: Path() for k in keys}, 50.0
    for k in keys:
        stroke(paths[k], t, 150, b.travel)
        t += 200.0
    b.scene(paths, None)
    b.run(t + 200)
    b.events()


def sweeps(b, keys, depth=None, noise_seed=None):
    """Slow sweeps (0 -> depth in 2 s, 0.3 s hold, back in 2 s), four keys at a time, no noise. Static points."""
    depth = depth or b.travel
    out = {}
    for g in range(0, len(keys), 4):
        grp = keys[g:g + 4]
        paths = {k: Path().ramp(50, 2050, 0, depth).hold(2050, 2350, depth).ramp(2350, 4350, depth, 0) for k in grp}
        b.scene(paths, Noise(seed=noise_seed, scale=1.0) if noise_seed is not None else None)
        b.run(4600)
        ev = b.events()
        for k in grp:
            dn = [t for t, e, kk in ev if e == "down" and kk == k]
            up = [t for t, e, kk in ev if e == "up" and kk == k]
            out[k] = {"downs": len(dn), "ups": len(up),
                      "press_mm": round(paths[k].x(dn[0]), 3) if dn else None,
                      "release_mm": round(paths[k].x(up[-1]), 3) if up else None}
    return out


def run_corpus(b, strokes, seed, scale=1.0, spikes=()):
    t_end = strokes[-1]["t0"] + strokes[-1]["dur"] + 400.0
    paths, rest = corpus_paths(strokes, seed, t_end)
    b.scene(paths, Noise(seed=seed + 7, scale=scale, spikes=spikes))
    b.run(t_end + 300.0)
    return b.events(), paths, rest


def points_of(sw):
    return ({k: v["press_mm"] for k, v in sw.items()}, {k: v["release_mm"] for k, v in sw.items()})


def summarize_points(sw):
    px = [v["press_mm"] for v in sw.values() if v["press_mm"] is not None]
    hy = [v["press_mm"] - v["release_mm"] for v in sw.values()
          if v["press_mm"] is not None and v["release_mm"] is not None]
    return {"press_mean_mm": r3(st.mean(px)) if px else None, "press_sd_mm": r3(st.pstdev(px)) if len(px) > 1 else None,
            "press_min_mm": r3(min(px)) if px else None, "press_max_mm": r3(max(px)) if px else None,
            "hysteresis_mean_mm": r3(st.mean(hy)) if hy else None,
            "hysteresis_min_mm": r3(min(hy)) if hy else None, "hysteresis_max_mm": r3(max(hy)) if hy else None,
            "keys": len(sw), "pressed": len(px),
            "multi_press_keys": sum(1 for v in sw.values() if v["downs"] > 1)}


# ---- jobs -----------------------------------------------------------------------------------------------------------
def job_corpus(b, seed, n=2000):
    R = {}
    warm_up(b, CORPUS_KEYS)
    sw0 = sweeps(b, CORPUS_KEYS)
    R["sweeps_before"], R["points_before"] = sw0, summarize_points(sw0)
    px, rx = points_of(sw0)
    strokes = make_corpus(CORPUS_SEED, n, b.travel)
    t = time.time()
    ev, paths, rest = run_corpus(b, strokes, seed)
    R["corpus_wall_s"] = round(time.time() - t, 1)
    R["rest_mm"] = {k: round(v, 3) for k, v in rest.items()}
    R["corpus"] = score_typing(strokes, ev, paths, px, rx)
    R["corpus"]["duration_s"] = round((strokes[-1]["t0"] + strokes[-1]["dur"]) / 1e3, 1)
    R["corpus"]["mean_wpm"] = round(st.mean(s["wpm"] for s in strokes), 1)
    sw1 = sweeps(b, CORPUS_KEYS)
    R["sweeps_after"], R["points_after"] = sw1, summarize_points(sw1)
    d = [sw1[k]["press_mm"] - sw0[k]["press_mm"] for k in CORPUS_KEYS
         if sw1[k]["press_mm"] is not None and sw0[k]["press_mm"] is not None]
    R["drift_mm"] = {"mean": r3(st.mean(d)) if d else None, "max_abs": r3(max(abs(x) for x in d)) if d else None}
    return R


def _noise_setup(b):
    warm_up(b, CORPUS_KEYS)
    sw = sweeps(b, CORPUS_KEYS)
    return sw, make_corpus(CORPUS_SEED + 1, 400, b.travel)


def job_sigma(b, seed):
    sw, strokes = _noise_setup(b)
    px, rx = points_of(sw)
    R = {"points": summarize_points(sw), "levels": {}}
    for scale in (0.5, 1.0, 2.0, 4.0):
        s2 = [dict(s) for s in strokes]
        ev, paths, _ = run_corpus(b, s2, seed, scale=scale)
        m = score_typing(s2, ev, paths, px, rx)
        R["levels"][f"x{scale:g}"] = {k: m[k] for k in ("n", "missed_per_1000", "missed_past_per_1000", "extra",
                                                          "extra_per_1000", "press_lat_ms", "ghosts")}
    return R


def job_spike(b, seed, width=1.0, counts=2000):
    sw, strokes = _noise_setup(b)
    px, rx = points_of(sw)
    R = {"points": summarize_points(sw), "width_ms": width, "counts": counts, "levels": {}}
    t_end = strokes[-1]["t0"] + strokes[-1]["dur"] + 400.0
    for rate in (0.1, 1.0, 10.0):
        rng = random.Random(seed * 31 + int(rate * 10))
        spikes, t = [], 0.0
        while True:
            t += rng.expovariate(rate / 1000.0)
            if t > t_end:
                break
            spikes.append((rng.choice(CORPUS_KEYS), t, t + width, counts))
        s2 = [dict(s) for s in strokes]
        ev, paths, _ = run_corpus(b, s2, seed, spikes=spikes)
        m = score_typing(s2, ev, paths, px, rx, spikes=spikes)
        R["levels"][f"{rate:g}/s"] = {"spikes": len(spikes), "duration_s": round(t_end / 1e3, 1),
                                      **{k: m[k] for k in ("n", "missed_per_1000", "extra", "extra_per_1000",
                                                           "ghosts")}}
    return R


def job_cold(make_board):
    """make_board(pre_paths) boots a fresh board whose keys follow pre_paths from power-up (ms since reset)."""
    R = {}
    b = make_board(None)
    keys = COLD_KEYS
    sw1 = sweeps(b, keys, depth=0.9 * b.travel)       # before any full press
    sw2 = sweeps(b, keys, depth=0.9 * b.travel)
    warm_up(b, keys + ["A", "S", "D", "F"])
    sw3 = sweeps(b, keys + ["A", "S", "D", "F"], depth=0.9 * b.travel)
    R["first_partial"], R["second_partial"], R["warm"] = sw1, sw2, sw3

    def err(a):
        d = [a[k]["press_mm"] - sw3[k]["press_mm"] for k in keys
             if a[k]["press_mm"] is not None and sw3[k]["press_mm"] is not None]
        return {"mean_mm": r3(st.mean(d)) if d else None, "min_mm": r3(min(d)) if d else None,
                "max_mm": r3(max(d)) if d else None, "missing": sum(1 for k in keys if a[k]["press_mm"] is None)}
    R["error_first"], R["error_second"] = err(sw1), err(sw2)
    # power-up with fingers resting on A S D F (0.6 mm) for 1 s after reset, then lifted
    pre = {k: Path().hold(0, 1000, 0.6).ramp(1000, 1100, 0.6, 0.0) for k in ("A", "S", "D", "F")}
    b2 = make_board(pre)
    warm_up(b2, ["A", "S", "D", "F"])
    sw4 = sweeps(b2, ["A", "S", "D", "F"], depth=0.9 * b2.travel)
    R["rested_at_power_up"] = sw4
    d = [sw4[k]["press_mm"] - sw3[k]["press_mm"] for k in ("A", "S", "D", "F")
         if sw4[k]["press_mm"] is not None and sw3[k]["press_mm"] is not None]
    R["error_rested"] = {"mean_mm": r3(st.mean(d)) if d else None, "per_key": d}
    return R


TAP_WIDTHS = [1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40]


def tap_scan(b, seed, trials=2):
    """Full-travel taps of W ms (0.5 ms edges) on A S D F at random phases, 4 x trials per width, no noise."""
    rng = random.Random(seed)
    T, out = b.travel, {}
    for w in TAP_WIDTHS:
        hit = dbl = 0
        for _ in range(trials):
            paths, t0s = {}, {}
            for k in ("A", "S", "D", "F"):
                t0 = 30.0 + rng.uniform(0, 25)
                p = Path().hold(0, t0, 0.0).ramp(t0, t0 + 0.5, 0.0, T).hold(t0 + 0.5, t0 + 0.5 + w, T)
                p.ramp(t0 + 0.5 + w, t0 + 1 + w, T, 0.0)
                paths[k] = p
            b.scene(paths, None)
            b.run(260.0)
            ev = b.events()
            for k in paths:
                n = sum(1 for _, e, kk in ev if e == "down" and kk == k)
                hit += n >= 1
                dbl += n > 1
        out[str(w)] = {"reported": hit, "of": 4 * trials, "doubles": dbl}
    always = None
    for w in reversed(TAP_WIDTHS):
        if out[str(w)]["reported"] == out[str(w)]["of"]:
            always = w
        else:
            break
    return {"widths": out, "shortest_always_ms": always}


def scan_period(b):
    b.record = True
    b.scene({}, None)
    b.run(300)
    ts = [t for t, v in b.samples("A")]
    b.record = False
    b.slog.clear()
    d = [y - x for x, y in zip(ts, ts[1:])]
    return {"median_ms": r3(st.median(d)) if d else None, "samples_300ms": len(ts)}


def job_base(b, seed):
    import compare
    R = {"scan_period": scan_period(b)}
    R.update(compare.run(b, seed))
    R["taps"] = tap_scan(b, seed + 5)
    return R
