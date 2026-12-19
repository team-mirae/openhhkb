#!/usr/bin/env python3
"""Drive each firmware's key sensing with the same synthetic human typing and measure what it reports.

    v/bin/python compare.py run --fw a012 --rfb C1HJ_verA012.rfb --curve linear --out results/a012-linear.json
    v/bin/python compare.py run --fw ikarosu --rfb ikarosu-rc1-0.3.x-c1hj.rfb --out results/ikarosu-linear.json
    v/bin/python compare.py run --fw hhkb --hfb HHKB820_FW_JP_A249.hfb --eeprom eeprom-6k.bin \
        --readings ../../../ikarosu/docs/data/2026-11-27-dmk-readings-bottom-out.txt --out results/hhkb-linear.json
    python3 compare.py report results/*.json            # the tables in analysis/sensing-comparison.md

RC1 images boot with the stored APC map given by --apc (default 3 = APC4, 3.0 mm, as on our RC1). Scenarios run in
one boot, in this order, so "cold" keys (never pressed since power-up) and "warm" keys (bottomed out at least once)
are both seen: usage check, S2 cold, S0 sweeps, S2 warm, S1, S3, S4, S5.
"""
import argparse
import json
import os
import random
import statistics as st
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import model  # noqa: E402
from model import Path, stroke, Noise  # noqa: E402

SWEEP_KEYS = ["A", "S", "D", "F"]
COLD_KEYS = ["G", "H", "J", "K"]


def downs(ev, k=None):
    return [t for t, e, kk in ev if e == "down" and (k is None or kk == k)]


def ups(ev, k=None):
    return [t for t, e, kk in ev if e == "up" and (k is None or kk == k)]


def cross(path, x, t0, t1, rising=True, step=0.05):
    """First time in [t0, t1) where the noise-free travel crosses x (mm), or None."""
    t = t0
    while t < t1:
        v = path.x(t)
        if (v >= x) if rising else (v < x):
            return t
        t += step
    return None


def run(b, seed=1):
    rng = random.Random(seed)
    R = {"board": b.name, "travel": b.travel, "curve": b.curve, "period_ms": b.period_ms}
    full = b.travel
    t_start = time.time()

    # ---- S2 cold: resting fingers on keys never pressed since power-up ------------------------------------------
    def resting(keys, label):
        paths = {}
        for k, d in zip(keys, (0.5, 1.0, 1.5, 2.0)):
            p = Path().ramp(0, 150, 0, d).hold(150, 8150, d).ramp(8150, 8300, d, 0)
            p.wobble(150, 8150, 0.2, 0.4).wobble(150, 8150, 0.03, 9.0, 1.0)   # slow drift +-0.2 mm, tremor
            paths[k] = p
        b.scene(paths, Noise(seed=rng.randrange(1 << 30)))
        b.run(8600)
        ev = b.events()
        return {k: {"rest_mm": d, "presses": len(downs(ev, k)),
                    "first_press_ms": (downs(ev, k) or [None])[0]} for k, d in zip(keys, (0.5, 1.0, 1.5, 2.0))}

    R["S2_cold"] = resting(COLD_KEYS, "cold")

    # ---- S0: slow sweeps -> static actuation and release points --------------------------------------------------
    def sweep(noise):
        paths = {k: Path().ramp(50, 2050, 0, full).hold(2050, 2350, full).ramp(2350, 4350, full, 0)
                 for k in SWEEP_KEYS}
        b.scene(paths, noise)
        b.run(4600)
        ev = b.events()
        out = {}
        for k in SWEEP_KEYS:
            dn, up = downs(ev, k), ups(ev, k)
            p = paths[k]
            out[k] = {"downs": len(dn), "ups": len(up),
                      "press_mm": round(p.x(dn[0]), 3) if dn else None,
                      "release_mm": round(p.x(up[-1]), 3) if up else None,
                      "press_ms": dn[:6], "release_ms": up[:6]}
        return out

    R["S0_cold"] = sweep(None)
    R["S0_warm"] = sweep(None)
    R["S0_noise"] = sweep(Noise(seed=rng.randrange(1 << 30)))
    press_x = {k: R["S0_warm"][k]["press_mm"] for k in SWEEP_KEYS}
    rel_x = {k: R["S0_warm"][k]["release_mm"] for k in SWEEP_KEYS}
    if hasattr(b, "key_state"):
        R["c3_after_sweeps"] = {k: {f: b.key_state(k)[f] for f in ("rest", "span")} for k in SWEEP_KEYS}

    R["S2_warm"] = resting(SWEEP_KEYS, "warm")

    # ---- S1: keystrokes of different durations and depths ------------------------------------------------------
    depths = {"A": full, "S": 2.5, "D": 2.25, "F": 2.0}
    R["S1"] = {}
    for dur in (40, 80, 120, 200):
        paths = {k: Path() for k in SWEEP_KEYS}
        onsets = []
        t = 30.0
        for i in range(10):
            onsets.append(t)
            for k in SWEEP_KEYS:
                stroke(paths[k], t, dur, depths[k])
            t += dur + 220 + rng.uniform(0, 20)       # random phase against the scan
        b.scene(paths, Noise(seed=rng.randrange(1 << 30)))
        b.run(t + 150)
        ev = b.events()
        for k in SWEEP_KEYS:
            dn, up = downs(ev, k), ups(ev, k)
            lat_p, lat_r, depth_at = [], [], []
            hit = 0
            for t0 in onsets:
                win_d = [x for x in dn if t0 <= x < t0 + dur + 120]
                if win_d:
                    hit += 1
                    tc = cross(paths[k], press_x[k], t0, t0 + dur, True) if press_x[k] else None
                    if tc is not None:
                        lat_p.append(win_d[0] - tc)
                    depth_at.append(paths[k].x(win_d[0]))
                    win_u = [x for x in up if win_d[0] < x < t0 + dur + 200]
                    tr = cross(paths[k], rel_x[k], t0 + dur / 2, t0 + dur + 50, False) if rel_x[k] else None
                    if win_u and tr is not None:
                        lat_r.append(win_u[0] - tr)
            R["S1"][f"{dur}ms/{k}"] = {
                "dur_ms": dur, "depth_mm": depths[k], "intended": 10, "registered": hit, "downs": len(dn),
                "press_lat_ms": [round(x, 2) for x in lat_p], "release_lat_ms": [round(x, 2) for x in lat_r],
                "depth_at_report_mm": [round(x, 2) for x in depth_at]}

    # ---- S3: partial releases (fast repeated letters) ----------------------------------------------------------
    R["S3"] = {}
    residual = {"A": 1.0, "S": 1.5, "D": 2.0, "F": 2.5}
    for period in (70, 100, 140):
        paths = {k: Path() for k in SWEEP_KEYS}
        t = 30.0
        for k in SWEEP_KEYS:
            tt = t
            start = 0.0
            for i in range(6):
                back = residual[k] if i < 5 else 0.0
                stroke(paths[k], tt, period, full, start=start, back_to=back, ramp=0.35 * period)
                start = back
                tt += period
        b.scene(paths, Noise(seed=rng.randrange(1 << 30)))
        b.run(30 + 6 * period + 250)
        ev = b.events()
        for k in SWEEP_KEYS:
            R["S3"][f"{period}ms/{k}"] = {"period_ms": period, "residual_mm": residual[k], "intended": 6,
                                          "reported": len(downs(ev, k))}

    # ---- S4: rolls -----------------------------------------------------------------------------------------------
    R["S4"] = {}
    rolls = {"2": ["J", "K"], "3": ["J", "K", "L"], "4": ["A", "S", "D", "F"]}
    for gap in (35, 15):
        for name, keys in rolls.items():
            paths = {k: Path() for k in keys}
            t = 30.0
            seqs = []
            for rep in range(5):
                seqs.append(t)
                for i, k in enumerate(keys):
                    stroke(paths[k], t + i * gap, 100, full)
                t += len(keys) * gap + 100 + 250 + rng.uniform(0, 20)
            b.scene(paths, Noise(seed=rng.randrange(1 << 30)))
            b.run(t + 100)
            ev = b.events()
            ok_order, missed, extra, spread = 0, 0, 0, []
            for t0 in seqs:
                d = [(x, kk) for x, e, kk in ev if e == "down" and t0 <= x < t0 + len(keys) * gap + 200]
                got = [kk for x, kk in sorted(d)]
                ok_order += got == keys
                missed += sum(1 for k in keys if k not in got)
                extra += max(0, len(got) - len(keys))
                for i, k in enumerate(keys):
                    xs = [x for x, kk in d if kk == k]
                    if xs:
                        spread.append(xs[0] - (t0 + i * gap))
            R["S4"][f"gap{gap}/{name}keys"] = {"gap_ms": gap, "keys": len(keys), "reps": 5, "order_ok": ok_order,
                                               "missed": missed, "extra": extra,
                                               "onset_to_report_ms": [round(x, 2) for x in spread]}

    # ---- S5a: a key held right in each firmware's hysteresis band, with noise ----------------------------------
    R["S5_hover"] = {}
    for scale in (1, 2, 4):
        paths = {}
        for k in SWEEP_KEYS:
            mid = (press_x[k] + rel_x[k]) / 2 if press_x[k] and rel_x[k] else full / 2
            paths[k] = Path().ramp(0, 100, 0, mid).hold(100, 3100, mid).ramp(3100, 3200, mid, 0)
            paths[k].wobble(100, 3100, 0.01, 9.0)
        b.scene(paths, Noise(seed=rng.randrange(1 << 30), scale=scale))
        b.run(3400)
        ev = b.events()
        for k in SWEEP_KEYS:
            R["S5_hover"][f"x{scale}/{k}"] = {"noise_scale": scale, "downs": len(downs(ev, k)),
                                              "ups": len(ups(ev, k))}

    # ---- S5b: baseline drift while typing ----------------------------------------------------------------------
    R["S5_drift"] = {}
    for amp in (150, -150):
        drift = (lambda a: (lambda t: a * min(t, 12000) / 12000))(amp)
        paths = {"A": Path(), "S": Path(), "D": Path()}
        onsets = []
        t = 200.0
        while t < 14000:
            onsets.append(t)
            stroke(paths["A"], t, 100, full)
            stroke(paths["S"], t + 200, 100, 2.5)
            t += 700 + rng.uniform(0, 20)
        paths["D"].ramp(0, 200, 0, 1.0).hold(200, 14000, 1.0).ramp(14000, 14200, 1.0, 0)
        b.scene(paths, Noise(seed=rng.randrange(1 << 30), drift=drift))
        b.run(14500)
        ev = b.events()
        depth = {}
        for k, off in (("A", 0), ("S", 200)):
            first, last = [], []
            for t0 in onsets:
                xs = [x for x in downs(ev, k) if t0 + off <= x < t0 + off + 220]
                if xs:
                    (first if t0 < 3000 else last if t0 > 11000 else []).append(paths[k].x(xs[0]))
            depth[k] = {"intended": len(onsets), "downs": len(downs(ev, k)),
                        "depth_first_mm": round(st.mean(first), 3) if first else None,
                        "depth_last_mm": round(st.mean(last), 3) if last else None}
        depth["D_resting_1mm_presses"] = len(downs(ev, "D"))
        R["S5_drift"][f"{amp:+d}"] = depth
        b.run(1500)

    # ---- S5c: isolated spikes on idle keys -----------------------------------------------------------------------
    R["S5_spike"] = {}
    for width in (1.0, 3.0, 10.0):
        spikes, t = [], 50.0
        for i in range(20):
            for k in ("G", "H"):
                spikes.append((k, t, t + width, 2000))
            t += 97 + rng.uniform(0, 10)
        b.scene({}, Noise(seed=rng.randrange(1 << 30), spikes=spikes))
        b.run(t + 100)
        ev = b.events()
        R["S5_spike"][f"{width:g}ms"] = {"spikes": 40, "ghost_presses": len(downs(ev))}

    R["wall_s"] = round(time.time() - t_start, 1)
    return R


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--fw", choices=["a012", "ikarosu", "hhkb"], required=True)
    r.add_argument("--rfb")
    r.add_argument("--apc", type=int, default=3)
    r.add_argument("--stock-rfb", help="A0.12 .rfb that writes the settings pages (default: --rfb)")
    r.add_argument("--hfb")
    r.add_argument("--eeprom")
    r.add_argument("--readings")
    r.add_argument("--hhkb-sigma", type=float, default=4.0)
    r.add_argument("--curve", choices=list(model.CURVES), default="linear")
    r.add_argument("--seed", type=int, default=1)
    r.add_argument("--out", required=True)
    p = sub.add_parser("report")
    p.add_argument("files", nargs="+")
    a = ap.parse_args()
    if a.cmd == "report":
        import report
        report.main(a.files)
        return
    import drivers
    if a.fw == "hhkb":
        b = drivers.HybridBoard(a.hfb, a.eeprom, a.readings, curve=a.curve, sigma=a.hhkb_sigma).boot()
        b.name = "HHKB Hybrid A2.49"
    else:
        settings = drivers.rc1_settings_with_apc(a.stock_rfb or a.rfb, a.apc)
        name = {"a012": "RC1 A0.12", "ikarosu": "RC1 ikarosu-rc1"}[a.fw] + f" (APC map {a.apc})"
        b = drivers.RC1Board(a.rfb, name, curve=a.curve, settings=settings).boot()
        b.learn_usage_offset("Q")
    res = run(b, a.seed)
    res["fw"], res["apc_map"] = a.fw, a.apc if a.fw != "hhkb" else None
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(res, open(a.out, "w"), indent=1)
    print(f"{a.out}: {res['wall_s']} s")


if __name__ == "__main__":
    main()
