"""Markdown tables from compare.py's result files (one per firmware and curve)."""
import json
import statistics as st

import model


def med(xs):
    return f"{st.median(xs):.1f}" if xs else "–"


def rng(xs):
    return f"{min(xs):.1f}–{max(xs):.1f}" if xs else "–"


APC_MM = {0: "0.8", 1: "1.5", 2: "2.2", 3: "3.0"}   # stock APC maps (calibration notes): map index -> point in mm


def label(r):
    name = r["board"]
    if r.get("apc_map") is not None:
        name = name.replace(f"(APC map {r['apc_map']})", f"(APC {APC_MM[r['apc_map']]} mm)")
    return f"{name} [{r['curve']}]"


def main(files):
    rs = [json.load(open(f)) for f in files]
    keys = ["A", "S", "D", "F"]

    print("### S0: static actuation and release (slow sweep, mm of travel)\n")
    print("| Firmware | cold press | warm press | warm release | hysteresis | noisy sweep downs/ups |")
    print("|---|---|---|---|---|---|")
    for r in rs:
        c = [r["S0_cold"][k]["press_mm"] for k in keys]
        p = [r["S0_warm"][k]["press_mm"] for k in keys]
        u = [r["S0_warm"][k]["release_mm"] for k in keys]
        n = r["S0_noise"]
        print(f"| {label(r)} | {rng(c)} | {rng(p)} | {rng(u)} | {rng([a - b for a, b in zip(p, u)])} | "
              f"{sum(n[k]['downs'] for k in keys)}/{sum(n[k]['ups'] for k in keys)} (4 strokes) |")

    print("\n### S1: keystrokes (registered of 10; latency from crossing the static point to the USB report)\n")
    print("| Firmware | press ms | depth | registered | extra | press latency med (range) | release latency med (range) |")
    print("|---|---|---|---|---|---|---|")
    for r in rs:
        for name, v in r["S1"].items():
            dur, k = name.split("/")
            print(f"| {label(r)} | {v['dur_ms']} | {v['depth_mm']:.2f} | {v['registered']} | "
                  f"{v['downs'] - v['registered']} | {med(v['press_lat_ms'])} ({rng(v['press_lat_ms'])}) | "
                  f"{med(v['release_lat_ms'])} ({rng(v['release_lat_ms'])}) |")

    print("\n### S2: resting finger, 8 s with +-0.2 mm drift and tremor (presses)\n")
    print("| Firmware | cold 0.5 | cold 1.0 | cold 1.5 | cold 2.0 | warm 0.5 | warm 1.0 | warm 1.5 | warm 2.0 |")
    print("|---|---|---|---|---|---|---|---|---|")
    for r in rs:
        c = [r["S2_cold"][k]["presses"] for k in ("G", "H", "J", "K")]
        w = [r["S2_warm"][k]["presses"] for k in keys]
        print(f"| {label(r)} | " + " | ".join(map(str, c + w)) + " |")

    print("\n### S3: repeated letter, key rises only to the residual depth between presses (reported of 6)\n")
    print("| Firmware | period | res 1.0 | res 1.5 | res 2.0 | res 2.5 |")
    print("|---|---|---|---|---|---|")
    for r in rs:
        for period in (70, 100, 140):
            row = [r["S3"][f"{period}ms/{k}"]["reported"] for k in keys]
            print(f"| {label(r)} | {period} ms | " + " | ".join(map(str, row)) + " |")

    print("\n### S4: rolls (5 rolls each)\n")
    print("| Firmware | onset gap | keys | order ok | missed | extra | onset→report med (range) |")
    print("|---|---|---|---|---|---|---|")
    for r in rs:
        for name, v in r["S4"].items():
            print(f"| {label(r)} | {v['gap_ms']} ms | {v['keys']} | {v['order_ok']}/5 | {v['missed']} | {v['extra']} | "
                  f"{med(v['onset_to_report_ms'])} ({rng(v['onset_to_report_ms'])}) |")

    print("\n### S5: noise, drift, spikes\n")
    print("| Firmware | hover x1 | hover x2 | hover x4 | drift +150: A depth first→last | drift −150 | "
          "resting 1 mm under drift | spikes 1 / 3 / 10 ms (ghosts of 40) |")
    print("|---|---|---|---|---|---|---|---|")
    for r in rs:
        h = [sum(r["S5_hover"][f"x{s}/{k}"]["downs"] for k in keys) for s in (1, 2, 4)]
        d = r["S5_drift"]
        f = lambda v: f"{v['A']['depth_first_mm']}→{v['A']['depth_last_mm']} ({v['A']['downs']}/{v['A']['intended']})"  # noqa
        sp = [r["S5_spike"][w]["ghost_presses"] for w in ("1ms", "3ms", "10ms")]
        print(f"| {label(r)} | {h[0]} | {h[1]} | {h[2]} | {f(d['+150'])} | {f(d['-150'])} | "
              f"{d['+150']['D_resting_1mm_presses']}/{d['-150']['D_resting_1mm_presses']} | "
              f"{sp[0]} / {sp[1]} / {sp[2]} |")
