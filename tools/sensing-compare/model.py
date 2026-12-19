"""Physical model shared by every firmware: key travel (mm) of a typing finger, the travel-to-signal curve, sensor
noise and baseline drift. Nothing here knows about a firmware; drivers.py turns signal into ADC counts per board.

Every assumption is labelled in ../../analysis/sensing-comparison.md ("Common physical scale").
"""
import math
import random

# Full travel (mm). RC1: Topre's 4.0 mm stroke (spec sheet). HHKB Hybrid Type-S (PD-KB820*S): 3.8 mm (PFU spec).
TRAVEL_RC1 = 4.0
TRAVEL_HHKB = 3.8


# ---- travel -> signal ------------------------------------------------------------------------------------------
def curve_linear(u):
    """Signal fraction (0 = rest, 1 = bottom-out delta) at travel fraction u. A0.12's own assumption."""
    return min(max(u, 0.0), 1.0)


def make_convex(k=1.5):
    """A curve that rises slowly at first and steeply near the bottom (capacitance ~ 1/gap). Illustrative only."""
    den = math.exp(k) - 1.0

    def f(u):
        u = min(max(u, 0.0), 1.0)
        return (math.exp(k * u) - 1.0) / den

    f.inv = lambda s: math.log(1.0 + min(max(s, 0.0), 1.0) * den) / k
    f.k = k
    return f


curve_linear.inv = lambda s: min(max(s, 0.0), 1.0)
CURVES = {"linear": curve_linear, "convex": make_convex(1.5)}


def mm_of_signal(s, travel, curve="linear"):
    return CURVES[curve].inv(s) * travel


def signal_of_mm(x, travel, curve="linear"):
    return CURVES[curve](x / travel)


# ---- trajectories ----------------------------------------------------------------------------------------------
def _ease(a):
    """Raised-cosine 0..1: a finger accelerates and decelerates the key."""
    a = min(max(a, 0.0), 1.0)
    return 0.5 - 0.5 * math.cos(math.pi * a)


class Path:
    """Travel (mm) of one key against time (ms): a list of segments (t0, t1, x0, x1) joined with eased ramps, plus
    optional wobble (amplitude mm, frequency Hz) during [t0, t1). Outside every segment the key is at the last x."""

    def __init__(self):
        self.seg = []      # (t0, t1, x0, x1) sorted, non-overlapping
        self.wob = []      # (t0, t1, amp_mm, hz, phase)

    def ramp(self, t0, t1, x0, x1):
        self.seg.append((t0, t1, x0, x1))
        self.seg.sort()
        return self

    def hold(self, t0, t1, x):
        return self.ramp(t0, t1, x, x)

    def wobble(self, t0, t1, amp, hz, phase=0.0):
        self.wob.append((t0, t1, amp, hz, phase))
        return self

    def x(self, t):
        x = 0.0
        for t0, t1, x0, x1 in self.seg:
            if t < t0:
                break
            x = x1 if t >= t1 else x0 + (x1 - x0) * _ease((t - t0) / (t1 - t0) if t1 > t0 else 1.0)
        for t0, t1, a, hz, ph in self.wob:
            if t0 <= t < t1:
                x += a * math.sin(2 * math.pi * hz * (t - t0) / 1e3 + ph)
        return max(x, 0.0)

    def end(self):
        return max([s[1] for s in self.seg] + [w[1] for w in self.wob] + [0.0])


def stroke(path, t0, dur, depth, start=0.0, back_to=0.0, ramp=None):
    """One keystroke on `path`: from `start` down to `depth` (mm) and back up to `back_to`. dur (ms) is the time from
    the start of the downstroke to the end of the upstroke; the ramps take 30 % of it each (8-25 ms)."""
    r = ramp if ramp is not None else min(max(0.3 * dur, 8.0), 25.0)
    path.ramp(t0, t0 + r, start, depth)
    path.hold(t0 + r, t0 + dur - r, depth)
    path.ramp(t0 + dur - r, t0 + dur, depth, back_to)
    return t0 + dur


# ---- noise -----------------------------------------------------------------------------------------------------
class Noise:
    """Per-sample Gaussian noise (counts), optional isolated spikes, and a slow baseline drift (counts)."""

    def __init__(self, seed=1, scale=1.0, drift=None, spikes=()):
        self.rng = random.Random(seed)
        self.scale = scale
        self.drift = drift          # function t_ms -> counts added to every key's level, or None
        self.spikes = list(spikes)  # (key, t0_ms, t1_ms, counts)

    def sample(self, key, sigma, t):
        v = self.rng.gauss(0.0, sigma * self.scale) if sigma and self.scale else 0.0
        if self.drift:
            v += self.drift(t)
        for k, t0, t1, c in self.spikes:
            if k == key and t0 <= t < t1:
                v += c
        return v
