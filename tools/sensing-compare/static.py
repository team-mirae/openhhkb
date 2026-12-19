#!/usr/bin/env python3
"""Actuation and release points of every key, computed from the firmwares' rules (no emulation): the HHKB's from
A2.49's factory thresholds (EEPROM 0x08081100) and dmk's rest/bottom-out readings of the same Hybrid, the RC1's from
A0.12's APC rule with the rest and full-travel delta measured on our RC1. Prints medians and ranges only.

    python3 static.py --eeprom eeprom-6k.bin --readings .../2026-11-27-dmk-readings-bottom-out.txt
"""
import argparse
import json
import os
import statistics as st
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import model  # noqa: E402
from drivers import read_hhkb_tables  # noqa: E402


def summary(xs, fmt="{:.1f}"):
    return f"{fmt.format(st.median(xs))} ({fmt.format(min(xs))}–{fmt.format(max(xs))})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eeprom", required=True)
    ap.add_argument("--readings", required=True)
    ap.add_argument("--analog", default=os.path.join(HERE, "..", "rc1-emu", "rc1_analog.json"))
    a = ap.parse_args()
    ee = open(a.eeprom, "rb").read()
    tab = read_hhkb_tables(a.readings)
    rows = {"dmk scale (A2.49 rule, as emulated)": [], "T0 scale (rest = factory T0)": [],
            "rest + T1 (ikarosu's Hybrid rule)": []}
    for leg, (idx, rest, bottom) in tab.items():
        t0 = struct.unpack_from("<h", ee, 0x1000 + 2 * idx)[0]
        t1 = struct.unpack_from("<h", ee, 0x1100 + 2 * idx)[0]
        span = bottom - rest
        rows["dmk scale (A2.49 rule, as emulated)"].append(((t1 + 1 - rest) / span, (t1 - 50 - rest) / span))
        rows["T0 scale (rest = factory T0)"].append(((t1 + 1 - t0) / span, (t1 - 50 - t0) / span))
        rows["rest + T1 (ikarosu's Hybrid rule)"].append(((t1 + 1) / span, (t1 - 50) / span))
    T = model.TRAVEL_HHKB
    print(f"HHKB Hybrid, {len(tab)} keys (signal % of each key's rest→bottom delta; mm on {T} mm travel)\n")
    print("| Reading of A2.49's rule | press % | release % | press mm linear | press mm convex | hysteresis mm (linear) |")
    print("|---|---|---|---|---|---|")
    for name, v in rows.items():
        p = [x[0] for x in v]
        r = [x[1] for x in v]
        print(f"| {name} | {summary([100 * x for x in p])} | {summary([100 * x for x in r])} | "
              f"{summary([model.mm_of_signal(x, T, 'linear') for x in p], '{:.2f}')} | "
              f"{summary([model.mm_of_signal(x, T, 'convex') for x in p], '{:.2f}')} | "
              f"{summary([model.mm_of_signal(x, T) - model.mm_of_signal(y, T) for x, y in v], '{:.2f}')} |")

    d = json.load(open(a.analog))
    T = model.TRAVEL_RC1
    print(f"\nRC1 A0.12 rule (thr = APC/4.0 mm x span, press > thr + 20, release < thr - 20); full-travel delta "
          f"{d['bottom_default']} counts (measured mean), span 1400 before a key is first bottomed out\n")
    print("| APC | state | span | press % | release % | press mm linear | press mm convex |")
    print("|---|---|---|---|---|---|---|")
    full = d["bottom_default"]
    for apc in (80, 150, 220, 300):
        for state, span in (("cold", 1400), ("warm", full)):
            thr = min(span, ((apc * 65536 // 400) * span) >> 16)
            p, r = (thr + 21) / full, (thr - 21) / full
            print(f"| {apc / 100:.1f} mm | {state} | {span} | {100 * p:.1f} | {100 * r:.1f} | "
                  f"{model.mm_of_signal(p, T, 'linear'):.2f} | {model.mm_of_signal(p, T, 'convex'):.2f} |")
    n = [v["noise"] for v in d["keys"].values()]
    print(f"\nRC1 idle noise (sigma, counts): {summary(n)}; hysteresis band 40 counts = "
          f"{100 * 40 / full:.1f} % of travel = {40 / st.median(n):.1f} sigma (median key)")


if __name__ == "__main__":
    main()
