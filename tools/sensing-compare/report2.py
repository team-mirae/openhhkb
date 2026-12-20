#!/usr/bin/env python3
"""Tables of the second sensing comparison from results/run2 (written by runall.py), as Markdown.

    python3 report2.py [results/run2]  ->  prints and writes results/run2/tables.md

One column per configuration, one row per criterion (analysis/sensing-comparison-2.md defines them). Each table
is given once per sensor curve."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ORDER = ["hhkb", "ikarosu", "a012-3.0", "a012-3.0-2ms", "a012-2.2", "a012-2.2-2ms", "ikarosu-rc1"]
SHORT = {"hhkb": "HHKB A2.49", "ikarosu": "ikarosu", "a012-3.0": "A0.12 3.0/4ms", "a012-3.0-2ms": "A0.12 3.0/2ms",
         "a012-2.2": "A0.12 2.2/4ms", "a012-2.2-2ms": "A0.12 2.2/2ms", "ikarosu-rc1": "ikarosu-rc1 3.0"}
CURVES = ["linear", "convex"]
SIGMAS = ["x0.5", "x1", "x2", "x4"]
RATES = ["0.1/s", "1/s", "10/s"]


def load(out):
    R = {}
    for d in sorted(os.listdir(out)):
        p = os.path.join(out, d)
        if not os.path.isdir(p):
            continue
        for f in os.listdir(p):
            if f.endswith(".json"):
                r = json.load(open(os.path.join(p, f)))
                R.setdefault((r["cfg"], r["curve"]), {})[r["job"]] = r
    return R


def g(d, *path):
    for k in path:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


def f(x, n=1):
    if x is None:
        return "–"
    if isinstance(x, float):
        return f"{x:.{n}f}"
    return str(x)


def first_over(levels, keys, limit=1.0):
    """The first level (in the given order) whose extra presses exceed limit per 1,000; '>' the last if none."""
    if not levels:
        return None
    for k in keys:
        v = g(levels, k, "extra_per_1000")
        if v is not None and v > limit:
            return k
    return f">{keys[-1]}"


def criteria(R, curve, cfgs):
    rows = []

    def row(name, fn):
        rows.append([name] + [fn(R.get((c, curve), {})) for c in cfgs])

    c = lambda r: g(r, "corpus", "corpus")
    row("1 press latency median / p95 (ms)", lambda r: f"{f(g(c(r), 'press_lat_ms', 'median'))} / "
                                                     f"{f(g(c(r), 'press_lat_ms', 'p95'))}")
    row("2 release latency median / p95 (ms)", lambda r: f"{f(g(c(r), 'release_lat_ms', 'median'))} / "
                                                       f"{f(g(c(r), 'release_lat_ms', 'p95'))}")
    row("3 jitter p95−p5 (ms)", lambda r: f(g(c(r), "jitter_ms"), 2))
    row("4 missed /1000 (of which past the point)", lambda r: f"{f(g(c(r), 'missed_per_1000'))} "
                                                             f"({f(g(c(r), 'missed_past_per_1000'))})")

    def extra(r):
        e = g(c(r), "extra")
        if e is None:
            return "–"
        parts = [f"{k.replace('chatter_', 'ch-').replace('ghost_', 'gh-')} {v}" for k, v in e.items() if v]
        return f"{f(g(c(r), 'extra_per_1000'))}" + (f" ({', '.join(parts)})" if parts else "")
    row("5 extra /1000 (by cause)", extra)
    row("6 roll order errors /1000", lambda r: f(g(c(r), "order", "errors_per_1000")))
    row("7 shortest tap always reported (ms)", lambda r: f(g(r, "base", "taps", "shortest_always_ms")))
    row("8 press point mean ± sd (mm); drift", lambda r: f"{f(g(r, 'corpus', 'points_before', 'press_mean_mm'), 2)}"
        f" ± {f(g(r, 'corpus', 'points_before', 'press_sd_mm'), 2)}; "
        f"{f(g(r, 'corpus', 'drift_mm', 'mean'), 3)}")
    row("9 hysteresis (mm)", lambda r: f(g(r, "corpus", "points_before", "hysteresis_mean_mm"), 3))
    row("10 noise: σ / spike rate where extra > 1/1000",
        lambda r: f"{f(first_over(g(r, 'sigma', 'levels'), SIGMAS))} / {f(first_over(g(r, 'spike', 'levels'), RATES))}")
    row("11 cold-start error, first / rested (mm)", lambda r: f"{f(g(r, 'cold', 'error_first', 'mean_mm'), 3)} / "
                                                            f"{f(g(r, 'cold', 'error_rested', 'mean_mm'), 3)}")
    row("scan period (ms)", lambda r: f(g(r, "base", "scan_period", "median_ms"), 2))
    return rows


def sweeps(R, curve, cfgs, job, levels):
    rows = []
    for lv in levels:
        rows.append([f"{job} {lv}: extra / missed per 1000"] +
                    [f"{f(g(R.get((c, curve), {}), job, 'levels', lv, 'extra_per_1000'))} / "
                     f"{f(g(R.get((c, curve), {}), job, 'levels', lv, 'missed_per_1000'))}" for c in cfgs])
    return rows


def table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
    return "\n".join(out)


def main(out=None):
    out = out or os.path.join(HERE, "results", "run2")
    R = load(out)
    cfgs = [c for c in ORDER if any((c, cv) in R for cv in CURVES)]
    head = ["criterion"] + [SHORT[c] for c in cfgs]
    md = []
    m = os.path.join(out, "manifest.json")
    if os.path.exists(m):
        man = json.load(open(m))
        md.append("Emulators: " + ", ".join(f"{k} HEAD {v['head'][:12]}, diff sha256 {v['diff_sha256'][:12]}"
                                            for k, v in man["emulators"].items()))
        md.append(f"ikarosu {man['versions']['ikarosu']}, ikarosu-rc1 {man['versions']['ikarosu-rc1']}; "
                  f"failed jobs: {man.get('failed', '?')}\n")
    for cv in CURVES:
        md.append(f"### Criteria, {cv} sensor curve\n")
        md.append(table(head, criteria(R, cv, cfgs)))
        md.append(f"\n### Noise and spike sweeps, {cv}\n")
        md.append(table(head, sweeps(R, cv, cfgs, "sigma", SIGMAS) + sweeps(R, cv, cfgs, "spike", RATES)))
        md.append("")
    text = "\n".join(md)
    print(text)
    open(os.path.join(out, "tables.md"), "w").write(text + "\n")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
