#!/usr/bin/env python3
"""Check rc1-emu against what we measured on our real RC1 (C1HJ53, A0.12; live-reads-20261220.md, the three idle
dumps), and run any firmware image through the same typing test.

    python3 validate.py --rfb C1HJ_verA012.rfb --dump ../../firmware/rc1-dump-20261220-004522.json
    python3 validate.py --rfb some-other-image.rfb --typing-only

--dump seeds the emulated flash from a local dump (seed.py: model, calibration, APC maps, keymap; never block 2) so
A0.12 runs with the unit's own APC map (3.0 mm). Further dumps given with --idle are only used for their C3 rest
levels. Prints statistics only.

Checks (A0.12):
  1. thresholds: on slow presses of A, state flips where raw - rest crosses thr + 20 (press) and thr - 20 (release),
     thr = the key's APC depth scaled by its span (calibration.md). Hardware: within a few counts.
  2. span learning: 1400 at start-up, about 2100-2260 after the first full press (hardware 2092-2260).
  3. half presses (the recorded ones, peak about 1300 above rest) never actuate. Hardware: never.
  4. release lag while typing Space, E and A with one C3 read of each every 48 ms: hardware 23 of about 400
     releases read pressed 18-215 counts below the release line (median 89), always released on the next read; no
     press lagged.
  5. idle C3 rest of every populated key against the dumps' rest, within 4 sigma of the key's noise.
Typing test (any image): every stroke gives exactly one key down and one key up in the HID reports, no doubles, no
misses; latency from the moment the key crosses A0.12's press/release line (noiseless travel) to the report.
"""
import argparse
import collections
import glob
import json
import os
import random
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rc1_emu as E  # noqa: E402
from rc1_matrix import Keyboard, key, thr, KEYS  # noqa: E402
import seed  # noqa: E402

USAGE = {"Space": 0x2C, "E": 0x08, "A": 0x04}
P3 = 20   # A0.12's hysteresis half-width (calibration.md)


def mean(x):
    return statistics.mean(x) if x else float("nan")


def apc_depth(kb, k):
    """Depth (0.01 mm) of key k's APC point in the active map, from the keyboard's own C1 blocks."""
    c1 = lambda n: kb.request(0xC1, 0, bytes([n]))[0][6:38]
    e = c1(48)[0] & 3
    q, j = divmod(k.no - 1, 32)
    point = c1((56, 60, 138, 142)[e] + q)[j]
    b5 = c1(5)
    return (b5[2 * point] << 8) | b5[2 * point + 1]


def poll(kb, keys, period_ms, until_us):
    """C3 reads round robin, one every period_ms (as rflive.py: 16 ms a read); returns {key no: [reads]}."""
    out = collections.defaultdict(list)
    i = 0
    nxt = kb.now
    while kb.now < until_us:
        k = keys[i % len(keys)]
        out[k.no].append(kb.c3(k))
        i += 1
        nxt += period_ms * 1e3
        if nxt > kb.now:
            kb.run(nxt - kb.now)
    return out


def check_thresholds(kb, k, depth, n=4):
    """Slow presses with back-to-back C3 reads: the d = raw - rest on each side of every state change."""
    res = {"press": [], "release": [], "lag_reads": 0}
    for _ in range(n):
        s = kb.press(k, profile="slow", wait=False)
        reads = poll(kb, [k], 0.0, s.end + 20000)[k.no]
        for a, b in zip(reads, reads[1:]):
            line_p, line_r = thr(b["span"], depth) + P3, thr(b["span"], depth) - P3
            if a["st"] == 0 and b["st"] == 1:
                res["press"].append((a["raw"] - a["rest"] - line_p, b["raw"] - b["rest"] - line_p))
            if a["st"] == 1 and b["st"] == 0:
                res["release"].append((a["raw"] - a["rest"] - line_r, b["raw"] - b["rest"] - line_r))
        res["lag_reads"] += sum(1 for r in reads if r["st"] == 1 and r["raw"] - r["rest"] < thr(r["span"], depth) - P3)
        kb.wait(200)
    return res


def typing_strokes(kb, names, n, rng, start_us):
    """n taps of random keys among names, onsets 120-400 ms apart. Strokes of different keys may overlap; a key is
    only chosen again once its previous stroke has ended (a finger cannot press a key that is still going down)."""
    t = start_us
    strokes = []
    busy = {}
    for _ in range(n):
        free = [x for x in names if busy.get(x, 0) + 20e3 <= t]
        name = rng.choice(free or names)
        k = key(name)
        s = kb.add_stroke(k, kb.stroke_knots(t))
        busy[name] = s.end
        strokes.append((k, s))
        t += max(120.0, rng.gauss(260.0, 70.0)) * 1e3
    return strokes


def crossing(s, line, rising):
    """First time (us) the stroke's noiseless delta crosses line, going down into the key (rising) or back up."""
    t0, t1 = s.start, s.end
    top = max(range(len(s.knots)), key=lambda i: s.knots[i][1])
    lo, hi = (t0, s.knots[top][0]) if rising else (s.knots[top][0], t1)
    if (s.frac(hi) * s.bottom > line) != rising:
        return None
    for _ in range(40):
        mid = (lo + hi) / 2
        if (s.frac(mid) * s.bottom > line) == rising:
            hi = mid
        else:
            lo = mid
    return hi


def hid_check(kb, strokes, depth):
    """Match HID down/up events to strokes, per key, in time order."""
    ev = kb.key_events()
    by_usage = collections.defaultdict(list)
    for t, kind, u in ev:
        by_usage[u].append((t * 1e3, kind))
    res = {"strokes": len(strokes), "downs": 0, "ups": 0, "doubles": 0, "missed": 0, "press_ms": [], "release_ms": []}
    for name, u in USAGE.items():
        evs = by_usage.get(u, [])
        res["downs"] += sum(1 for _, k in evs if k == "down")
        res["ups"] += sum(1 for _, k in evs if k == "up")
        mine = sorted((s for k, s in strokes if k.legend == name), key=lambda s: s.start)
        downs = [t for t, k in evs if k == "down"]
        ups = [t for t, k in evs if k == "up"]
        for i, s in enumerate(mine):
            nxt = mine[i + 1].start if i + 1 < len(mine) else float("inf")
            line = thr(int(s.bottom), depth)
            tp = crossing(s, line + P3, True)
            tr = crossing(s, line - P3, False)
            if tp is None:
                continue
            d = [t for t in downs if s.start <= t <= min(s.end + 50e3, nxt)]
            if not d:
                res["missed"] += 1
                continue
            res["doubles"] += len(d) - 1
            res["press_ms"].append((d[0] - tp) / 1e3)
            u_ = [t for t in ups if t >= d[0]]
            if u_ and tr is not None:
                res["release_ms"].append((u_[0] - tr) / 1e3)
    return res


def summary(x):
    if not x:
        return "none"
    x = sorted(x)
    return f"median {statistics.median(x):.1f}, min {x[0]:.1f}, max {x[-1]:.1f} ms (n={len(x)})"


def lag_stats(reads_by_key, depth):
    rel = lag = plag = 0
    mags = []
    for reads in reads_by_key.values():
        for a, b in zip(reads, reads[1:]):
            d = b["raw"] - b["rest"]
            t = thr(b["span"], depth)
            rel += a["st"] == 1 and b["st"] == 0
            if b["st"] == 1 and d < t - P3:
                lag += 1
                mags.append(t - P3 - d)
            plag += b["st"] == 0 and d > t + P3
    return rel, lag, plag, sorted(mags)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rfb", required=True)
    ap.add_argument("--dump", help="local read-only dump to seed the flash from (never committed)")
    ap.add_argument("--idle", nargs="*", default=None, help="dumps for the idle rest check (default: firmware/rc1-dump-*.json)")
    ap.add_argument("--strokes", type=int, default=400)
    ap.add_argument("--typing-only", action="store_true", help="only the HID typing test (any firmware)")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()

    app = E.load_app(open(a.rfb, "rb").read())
    flash = seed.seeded_flash(app, a.dump) if a.dump else app
    rng = random.Random(a.seed)
    kb = Keyboard(flash, seed=a.seed).boot()
    kb.wait(1500)
    names = list(USAGE)
    fails = []

    if a.typing_only:
        depth = 300
        strokes = typing_strokes(kb, names, a.strokes, rng, kb.now + 100e3)
        kb.run(max(s.end for _, s in strokes) - kb.now + 300e3)
        h = hid_check(kb, strokes, depth)
        print(f"typing: {h['strokes']} strokes -> {h['downs']} downs, {h['ups']} ups; doubles {h['doubles']}, "
              f"missed {h['missed']}")
        print(f"  press latency (from crossing A0.12's 3.0 mm press line): {summary(h['press_ms'])}")
        print(f"  release latency (from crossing its release line): {summary(h['release_ms'])}")
        return 0

    A = key("A")
    depth = apc_depth(kb, A)
    print(f"APC of A: {depth / 100:.2f} mm (active map from C1 48)")

    # 2. span learning
    s0 = kb.c3(A)["span"]
    kb.press(A)
    kb.wait(100)
    s1 = kb.c3(A)["span"]
    ok = s0 == 1400 and 2050 <= s1 <= 2300
    print(f"span learning: {s0} at start-up -> {s1} after one full press (hardware 1400 -> 2092-2260): "
          f"{'ok' if ok else 'DIFF'}")
    fails += [] if ok else ["span"]

    # 1. thresholds
    r = check_thresholds(kb, A, depth)
    pr = [x for x in r["press"]]
    rl = [x for x in r["release"]]
    ok = pr and all(b0 <= 0 < b1 for b0, b1 in pr) and rl and all(b1 < 0 for _, b1 in rl)
    print(f"thresholds (slow presses of A, d - line on each side of the change): press {pr}, release {rl}: "
          f"{'ok' if ok else 'DIFF'}")
    fails += [] if ok else ["thresholds"]

    # 3. half presses
    kb.key_events()   # drop the events of the presses above
    k_half = 0
    for _ in range(4):
        s = kb.press(A, profile="half", wait=False)
        reads = poll(kb, [A], 0.0, s.end + 20000)[A.no]
        k_half += sum(1 for x in reads if x["st"])
        peak = max(x["raw"] - x["rest"] for x in reads)
        kb.wait(100)
    ev = kb.key_events()
    ok = k_half == 0 and not any(u == USAGE["A"] for _, _, u in ev)
    print(f"half presses: peak {peak} above rest (hardware about 1300), pressed reads {k_half}, HID events "
          f"{len(ev)}: {'ok' if ok else 'DIFF'}")
    fails += [] if ok else ["half"]

    # 5. idle rest against the dumps
    paths = a.idle if a.idle is not None else sorted(glob.glob(os.path.join(HERE, "../../firmware/rc1-dump-*.json")))
    if paths:
        rest = collections.defaultdict(list)
        for p in paths:
            ram = json.load(open(p))["ram"]
            for k in KEYS:
                b = bytes.fromhex(ram.get(str(k.slot), ""))
                if len(b) >= 12:
                    rest[k.no].append(int.from_bytes(b[10:12], "big"))
        kb.wait(500)
        far = []
        for k in KEYS:
            if rest.get(k.no):
                c = kb.c3(k)
                lim = max(4 * kb.analog.noise(k), 3)
                if abs(c["rest"] - mean(rest[k.no])) > lim:
                    far.append((k.legend, c["rest"], round(mean(rest[k.no]))))
        print(f"idle C3 rest vs {len(paths)} dumps: {len(rest) - len(far)}/{len(rest)} keys within 4 sigma"
              + (f"; off: {far}" if far else ""))
        fails += [] if not far else ["idle"]

    # 4. typing with reads, release lag
    start = kb.now + 100e3
    strokes = typing_strokes(kb, names, a.strokes, rng, start)
    reads = poll(kb, [key(n) for n in names], 16.0, max(s.end for _, s in strokes) + 300e3)
    rel, lag, plag, mags = lag_stats(reads, depth)
    print(f"release lag: {lag} of {rel} releases read pressed below the release line "
          f"(hardware 23 of ~400), {mags[0] if mags else '-'}-{mags[-1] if mags else '-'} counts below "
          f"(median {statistics.median(mags) if mags else '-'}; hardware 18-215, median 89); press lags {plag} "
          f"(hardware 0)")
    fails += [] if plag == 0 else ["press lag"]
    h = hid_check(kb, strokes, depth)
    print(f"typing: {h['strokes']} strokes -> {h['downs']} downs, {h['ups']} ups; doubles {h['doubles']}, "
          f"missed {h['missed']}")
    print(f"  press latency (from crossing the press line): {summary(h['press_ms'])}")
    print(f"  release latency (from crossing the release line): {summary(h['release_ms'])}")
    fails += [] if h["doubles"] == 0 and h["missed"] == 0 else ["typing"]
    print("ALL OK" if not fails else f"DIFF: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
