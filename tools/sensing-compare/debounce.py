#!/usr/bin/env python3
"""Shortest press pulse and shortest release dip each firmware reports, without noise.

A pulse: the key jumps from rest to full travel in 0.5 ms, stays there for W ms and jumps back. A dip: the key is held
at full travel and lifts to rest for W ms. Each width is tried at 6 random phases against the scan; the table counts
how many of the 6 were reported (a press for pulses, a release followed by a press for dips).

    python3 debounce.py --fw hhkb --hfb HHKB820_FW_JP_A249.hfb --eeprom eeprom-6k.bin --readings ...txt
    python3 debounce.py --fw a012 --rfb C1HJ_verA012.rfb        (or --fw ikarosu --rfb ikarosu-rc1-0.3.1-c1hj.rfb)
"""
import argparse
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drivers  # noqa: E402
from model import Path, Noise  # noqa: E402

WIDTHS = [0.5, 1, 2, 3, 4, 5, 6, 8, 10, 15, 20, 30, 40]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw", choices=["a012", "ikarosu", "hhkb"], required=True)
    ap.add_argument("--rfb")
    ap.add_argument("--hfb")
    ap.add_argument("--eeprom")
    ap.add_argument("--readings")
    a = ap.parse_args()
    if a.fw == "hhkb":
        b = drivers.HybridBoard(a.hfb, a.eeprom, a.readings, sigma=0.0)
    else:
        b = drivers.RC1Board(a.rfb, a.fw)
    b.boot()
    k = "A"
    T = b.travel
    rng = random.Random(7)
    print(f"{b.name}: key {k}, travel {T} mm, 6 phases per width")
    print("| width ms | pulses reported | dips reported |")
    print("|---|---|---|")
    for w in WIDTHS:
        hits_p = hits_d = 0
        for _ in range(6):
            t0 = 30.0 + rng.uniform(0, 25)
            p = Path().hold(0, t0, 0.0).ramp(t0, t0 + 0.5, 0.0, T).hold(t0 + 0.5, t0 + 0.5 + w, T)
            p.ramp(t0 + 0.5 + w, t0 + 1 + w, T, 0.0).hold(t0 + 1 + w, t0 + 200, 0.0)
            b.scene({k: p}, Noise(seed=rng.randrange(1 << 30), scale=0.0))
            b.run(t0 + 200)
            ev = b.events()
            hits_p += any(e == "down" for _, e, kk in ev if kk == k)
            t1 = 30.0 + rng.uniform(0, 25)
            p = Path().ramp(0, 10, 0.0, T).hold(10, t1, T).ramp(t1, t1 + 0.5, T, 0.0).hold(t1 + 0.5, t1 + 0.5 + w, 0.0)
            p.ramp(t1 + 0.5 + w, t1 + 1 + w, 0.0, T).hold(t1 + 1 + w, t1 + 200, T).ramp(t1 + 200, t1 + 210, T, 0.0)
            p.hold(t1 + 210, t1 + 300, 0.0)
            b.scene({k: p}, Noise(seed=rng.randrange(1 << 30), scale=0.0))
            b.run(t1 + 300)
            ev = [e for _, e, kk in b.events() if kk == k]
            hits_d += ev.count("down") >= 2
        print(f"| {w} | {hits_p}/6 | {hits_d}/6 |", flush=True)


if __name__ == "__main__":
    main()
