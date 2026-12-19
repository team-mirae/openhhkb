#!/usr/bin/env python3
"""Build rc1_analog.json, the analog model of rc1_matrix.py, from our RC1's read-only C3 data.

    python3 make_analog.py            # reads the local (git-ignored) dumps and live captures, writes rc1_analog.json

Inputs (never committed): firmware/rc1-dump-*.json (three idle dumps, C3 blocks 0-127) and
analysis/realforce-rc1-jis/captures/live-20261220-{rate,keyA,typing}.jsonl (C3 reads while idle, while pressing A,
and while typing Space, E and A; live-reads-20261220.md). Only analog statistics come out: per-key idle level and
noise, full-travel delta, and the time shape of key strokes. No settings, no identity data (C1 blocks are not read).

How each number is derived:
- rest: mean raw count of the key at idle over every idle sample we have (dumps, rate capture, the long captures).
- noise: A0.12's rest learner settles about one sigma below the mean of white noise (simulated: mean(raw - rest) is
  1.0-1.2 sigma for sigma 5-20), so sigma = mean(raw - rest) over the idle samples, or the standard deviation of the
  idle raw counts where a key has thousands of samples (Space, E, A).
- bottom: mean peak delta (raw - rest) of the typing strokes; keys we never pressed get the mean of the three.
- rise/fall: time spent in each 5 % band of travel while a key goes down/up, from the share of 48 ms reads that
  caught a stroke in that band (time in band = reads in band / strokes x read interval), cumulated into
  time-versus-fraction tables.
- hold: time at the bottom per tap, from the number of reads above half travel per stroke.
- slow/half: the slowest full press and a half press of A, as fraction of travel against time.
"""
import collections, glob, json, math, pathlib, statistics as S

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CAP = ROOT / "analysis/realforce-rc1-jis/captures"
BAND = 0.05


def lines(path):
    rows = [json.loads(x) for x in open(path)]
    return [r for r in rows if "slot" in r]


def c3(hexstr):
    b = bytes.fromhex(hexstr)[6:]
    w = [int.from_bytes(b[i:i + 2], "big") for i in range(0, len(b) - 1, 2)]
    return {"st": w[0] >> 8, "raw": w[1], "rest": w[2], "span": w[3]}


def idle_samples(rows, guard_s=0.4):
    """Reads of a key with no stroke within guard_s: (raw, rest)."""
    busy = [r["t"] for r in rows if r["raw"] - r["rest"] > 60 or r["st"]]
    out, j = [], 0
    for r in rows:
        while j < len(busy) and busy[j] < r["t"] - guard_s:
            j += 1
        if j < len(busy) and abs(busy[j] - r["t"]) <= guard_s:
            continue
        out.append((r["raw"], r["rest"]))
    return out


def strokes(rows):
    """Runs of reads more than half way down (one per press)."""
    out, run = [], []
    for r in rows:
        if r["raw"] - r["rest"] > 0.5 * r["span"]:
            run.append(r)
        elif run:
            out.append(run)
            run = []
    return out


def shape(rows_by_key, bottoms, floor=0.03):
    """Time (ms) a stroke spends in each 5 % band going down and coming up. The reads between the last one near rest
    and the first one past half travel are on the way down; those after the last one past half travel, until the
    first one near rest again, are on the way up. Below 3 % of travel a stroke is lost in the noise."""
    down, up = collections.Counter(), collections.Counter()
    n_strokes, t_read = 0, []
    nb = int(1 / BAND)
    for k, rows in rows_by_key.items():
        t_read.append((rows[-1]["t"] - rows[0]["t"]) / (len(rows) - 1) * 1e3)
        frac = [(r["raw"] - r["rest"]) / bottoms[k] for r in rows]
        i = 0
        while i < len(rows):
            if frac[i] <= 0.5:
                i += 1
                continue
            j = i
            while j + 1 < len(rows) and frac[j + 1] > 0.5:
                j += 1
            n_strokes += 1
            a = i - 1
            while a >= 0 and frac[a] >= floor and frac[a] <= 0.5:
                down[min(int(frac[a] / BAND), nb - 1)] += 1
                a -= 1
            b = j + 1
            while b < len(rows) and frac[b] >= floor and frac[b] <= 0.5:
                up[min(int(frac[b] / BAND), nb - 1)] += 1
                b += 1
            for x in range(i, j + 1):   # the top half: first and last read of the run may be mid-transition
                f = frac[x]
                if f < 0.95:
                    if x == i:
                        down[min(int(f / BAND), nb - 1)] += 1
                    elif x == j:
                        up[min(int(f / BAND), nb - 1)] += 1
            i = j + 1
    tr = S.mean(t_read)
    per = lambda cnt: [cnt[i] / n_strokes * tr for i in range(nb)]
    return per(down), per(up), tr, n_strokes


def cumulate(per_band, rising):
    """Time-versus-fraction table: [[fraction, ms since the stroke phase began], ...]."""
    nb = len(per_band)
    t, table = 0.0, []
    order = range(nb) if rising else range(nb - 1, -1, -1)
    table.append([0.0 if rising else 1.0, 0.0])
    for i in order:
        t += max(per_band[i], 0.05)
        table.append([round((i + 1) * BAND if rising else i * BAND, 3), round(t, 2)])
    return table


def profile(rows, t0, t1, rest, bottom, step=4):
    seg = [r for r in rows if t0 <= r["t"] <= t1]
    out = [[round((r["t"] - seg[0]["t"]) * 1e3, 1), round(max(0.0, (r["raw"] - rest) / bottom), 4)] for r in seg]
    return out[::step] + [out[-1]]


def main():
    dumps = [json.load(open(p)) for p in sorted(glob.glob(str(ROOT / "firmware/rc1-dump-*.json")))]
    rate = lines(CAP / "live-20261220-rate.jsonl")
    typing = lines(CAP / "live-20261220-typing.jsonl")
    key_a = lines(CAP / "live-20261220-keyA.jsonl")

    idle = collections.defaultdict(list)
    for d in dumps:
        for slot in range(128):
            r = c3(d["ram"][str(slot)])
            if r["raw"]:
                idle[slot].append((r["raw"], r["rest"]))
    for r in rate:
        idle[r["slot"]].append((r["raw"], r["rest"]))
    typing_by = collections.defaultdict(list)   # the keyA capture starts with a finger resting on A: not idle
    for r in typing:
        typing_by[r["slot"]].append(r)
    long_rows = typing_by

    keys = {}
    for slot, samples in sorted(idle.items()):
        raws = [s[0] for s in samples]
        noise = S.mean(s[0] - s[1] for s in samples)
        e = {"rest": round(S.mean(raws), 1), "noise": round(min(max(noise, 3.0), 25.0), 1), "n_idle": len(samples)}
        if slot in long_rows:
            quiet = idle_samples(long_rows[slot])
            e["rest"] = round(S.mean(s[0] for s in quiet), 1)
            e["noise"] = round(S.pstdev(s[0] for s in quiet), 1)
            e["n_idle"] = len(quiet)
        keys[slot + 1] = e

    bottoms = {}
    jitter = []
    for slot, rows in typing_by.items():
        peaks = [max(r["raw"] - r["rest"] for r in run) for run in strokes(rows)]
        bottoms[slot] = S.mean(peaks)
        jitter.append(S.pstdev(peaks))
        keys[slot + 1]["bottom"] = round(bottoms[slot])
        keys[slot + 1]["strokes"] = len(peaks)
    default_bottom = round(S.mean(bottoms.values()))

    down, up, t_read, n = shape(typing_by, bottoms)
    reads_above_half = [len(run) for rows in typing_by.values() for run in strokes(rows)]
    down[0] *= BAND / (BAND - 0.03)   # band 0 is only seen from 3 %
    up[0] *= BAND / (BAND - 0.03)
    rise, fall = cumulate(down, True), cumulate(up, False)
    t_above_half = S.mean(reads_above_half) * t_read
    edge = lambda tab, f: next(t for ff, t in tab if (ff >= f if tab[0][0] == 0.0 else ff <= f))
    rise_top = rise[-1][1] - edge(rise, 0.5)
    fall_top = edge(fall, 0.5)
    hold_mean = max(t_above_half - rise_top - fall_top, 10.0)
    hold_sd = S.pstdev(reads_above_half) * t_read

    a_rest = keys[31]["rest"]
    a_bottom = keys[31]["bottom"]
    out = {
        "source": "our RC1 (C1HJ53, A0.12), read-only C3 reads 2026-12-19/20: three idle dumps, rate, keyA and "
                  "typing captures (live-reads-20261220.md). Built by make_analog.py; analog statistics only.",
        "keys": {str(k): v for k, v in sorted(keys.items())},
        "bottom_default": default_bottom,
        "bottom_jitter": round(S.mean(jitter), 1),
        "read_interval_ms": round(t_read, 2),
        "strokes_used": n,
        "rise": rise,
        "fall": fall,
        "hold_ms": {"mean": round(hold_mean, 1), "sd": round(hold_sd, 1)},
        "slow": profile(key_a, 12.03, 16.45, a_rest, a_bottom),
        "half": profile(key_a, 21.80, 25.62, a_rest, a_bottom),
    }
    (HERE / "rc1_analog.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"keys {len(keys)}, bottom default {default_bottom}, rise to full {rise[-1][1]:.1f} ms, "
          f"fall to rest {fall[-1][1]:.1f} ms, hold {hold_mean:.0f}±{hold_sd:.0f} ms, read interval {t_read:.1f} ms")


if __name__ == "__main__":
    main()
