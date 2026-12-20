# Key sensing, second run: four firmwares, a typing corpus and a scored rubric (2026-12-20)

Follow-up to [sensing-comparison.md](sensing-comparison.md) (the first run, which explains the mechanisms of A2.49,
A0.12 and ikarosu-rc1 in detail and is not repeated here). This run adds **ikarosu** on the Hybrid, a 2,000-keystroke
typing corpus, noise and spike sweeps, a cold start, and scores every firmware against a rubric that was fixed before
the results were read. It ends with an updated answer to the user's two questions: why a Realforce feels more
sensitive than the HHKB, and why ikarosu-rc1 feels steadier than the RC1's stock firmware.

Nothing here talks to a real keyboard. Every number comes from running the real firmware image in an emulator, with
inputs from the physical model of the first run (labels as there: **emulated**, **static**, **model**, **guess**).

## What ran

| | Firmware | Image (sha256, first 16) | Emulator | Scan period | Press depth setting |
|---|---|---|---|---|---|
| HHKB stock | PFU A2.49 | `HHKB820_FW_JP_A249.hfb` (4978c4595f8588b6) | `hybrid-emu` | 20.04 ms | factory thresholds (EEPROM) |
| ikarosu | 1.1.2-ac0d8ac, main, unbound | `ikarosu-fw-main-unbound.hfb` (e7ecfbbc8397709f) | `hybrid-emu` + `hybrid_rtos.py` | 1.25 ms | factory thresholds + rest |
| RC1 stock | Topre A0.12 | `C1HJ_verA012.rfb` (c959500a3523ed0d) | `rc1-emu` | 4 ms, and 2 ms (old timing) | APC 3.0 mm, and 2.2 mm (factory default) |
| ikarosu-rc1 | 0.3.3 (55196bb) | `ikarosu-rc1-0.3.3-c1hj.rfb` (2864c47795acb616) | `rc1-emu` | 2 ms | APC 3.0 mm |

- **ikarosu** was built the way its repo documents (`firmware/build.sh`, main variant, no unit file, so "unbound").
  It runs on the stock Hybrid emulator with the same sensor model and EEPROM dump as A2.49, but hybrid-emu was written
  for a bare-metal image. `tools/sensing-compare/hybrid_rtos.py` subclasses it, without editing it, with what a
  FreeRTOS image needs: process stack (PSP), software-pended PendSV and tail-chaining, TIM2 as a free-running counter
  with a compare interrupt, busy-waits that advance virtual time, unmasking at the end of critical sections, and a
  SysTick that freezes for tickless idle. Most of this is ported from rc1-emu's RTOS fixes (fcb482e, 96ed6a2). A2.49
  runs on plain `hybrid_emu.Hybrid` as before.
- **ikarosu-rc1**: the newest image in the build folder when the run started was 0.3.3 (built 06:33, the run
  started 06:43). 0.3.3 changes the learners to 4 ms learner steps and adds a named actuation bias B = 42 to keep
  0.3.2's press point. The first run used 0.3.2. See "0.3.2 against 0.3.3" below.
- **A0.12 at 2 ms**: rc1-emu now runs A0.12 at its 4 ms pass, the rate believed real. The first run's emulator ran
  every A0.12 timer at twice the rate, giving a 2 ms pass. Both are reported, labelled 4ms and 2ms. The 2 ms mode
  doubles *every* A0.12 timer, its learners included, so it is a reproduction of the first run, not a model of A0.12
  scanning faster.
- **Emulator state** (`git rev-parse HEAD` plus sha256 of `git diff tools/<emu>`): openhhkb
  c72c69b62d42940373e44cf2efc80069b03d4467 for both; the diff of `tools/rc1-emu` and of `tools/hybrid-emu` was empty
  (sha256 e3b0c44298fc…, the empty string), with no untracked files. The runner copies both emulators before the run
  and checks they did not change while copying. Full record: `tools/sensing-compare/results/run2/manifest.json`.
- Every configuration ran with both sensor curves (linear, and convex: steeper near the bottom) and five jobs (base,
  corpus, sigma, spike, cold): 7 configurations × 2 curves × 5 jobs = 70 jobs, 0 failed. Fixed seeds (base 1, corpus
  2, sigma 3, spike 4, cold 5; corpus text 20261220). One command: `tools/sensing-compare/runall.py` (README).

## Scenarios

All of the first run's scenarios (S0–S5: slow sweeps, cold and warm keys, keystrokes of different durations and
depths, repeated letters, rolls, a finger hovering in the hysteresis band, baseline drift, isolated spikes), plus:

- **Corpus**: 2,000 keystrokes of English text (common words, with doubled letters and rolls) on the 27 corpus keys,
  mean 90.8 wpm (60–120 per word), 322 s. Inter-key interval 12000/wpm × lognormal(0, 0.35); dwell lognormal, median
  95 ms (45–260 ms), ramps 30 % of it; depth 75 % bottom out, 20 % 0.80–0.97 of travel, 5 % 0.60–0.80. Keystrokes
  overlap when the interval is shorter than the dwell. Home-row fingers rest on their keys between strokes (0.1–0.5 mm,
  ±0.08 mm sway) and every key carries a 0.015 mm, 9 Hz tremor. Slow sweeps before and after give the press-point
  drift over the session.
- **Noise sweep**: a 400-keystroke slice of the corpus at σ ×0.5, ×1, ×2 and ×4.
- **Spike sweep**: the same slice with 1 ms, +2000-count spikes on random corpus keys at 0.1, 1 and 10 per second.
- **Cold start**: power-up, then a partial press (0.9 × travel) before any key's first full press, then a second
  one, then warm. Also a power-up with fingers resting on A S D F (0.6 mm) for 2 s, then lifted.

## Criteria (one number per firmware per criterion)

Definitions:

1. **Press latency**, median / p95: from the moment the noise-free travel crosses the firmware's own static press
   point (from slow sweeps) to the USB report. Corpus keystrokes that pass the point.
2. **Release latency**, median / p95: the same, on the way up, against the static release point.
3. **Jitter**: p95 − p5 of press latency.
4. **Missed** per 1,000 intended keystrokes in the corpus, and in brackets those whose stroke went at least 0.1 mm
   past the static press point. The rest are strokes that never reached the point (shallow strokes), which a deeper
   point "misses" by design.
5. **Extra** presses per 1,000 (chatter on press or release, ghost presses from rest or spikes).
6. **Roll order errors** per 1,000 overlapping pairs: two keys reported in the other order from their crossings.
7. **Shortest tap always reported**: full-travel taps of W ms, 6 random phases each; the smallest W from which every
   tap is reported exactly once.
8. **Press point**: mean ± sd across the 27 keys (mm), and the drift of the mean over the corpus.
9. **Hysteresis**: press point − release point, mean (mm).
10. **Noise margin**: the smallest σ multiplier, and the smallest spike rate, at which extras exceed 1 per 1,000
    (">x4" and ">10/s": never in the sweep).
11. **Cold-start error**: press point of the first partial press after power-up minus the warm press point (mm;
    negative = shallower); and the same for keys with a finger resting on them at power-up.

### Linear sensor curve

| Criterion | HHKB A2.49 | ikarosu | A0.12 3.0/4ms | A0.12 3.0/2ms | A0.12 2.2/4ms | A0.12 2.2/2ms | ikarosu-rc1 3.0 |
|---|---|---|---|---|---|---|---|
| 1 press latency median / p95 (ms) | 11.5 / 20.4 | 2.8 / 3.6 | 3.1 / 5.0 | 1.9 / 3.0 | 3.1 / 5.0 | 1.9 / 3.0 | 4.6 / 6.5 |
| 2 release latency median / p95 (ms) | 30.4 / 39.9 | 21.3 / 22.2 | 6.4 / 8.3 | 2.7 / 3.9 | 6.6 / 8.4 | 3.0 / 4.2 | 4.0 / 6.0 |
| 3 jitter p95−p5 (ms) | 17.9 | 1.6 | 3.9 | 2.3 | 3.9 | 2.3 | 3.6 |
| 4 missed /1000 (past the point) | 2.0 (0.5) | 19.0 (0) | 37.0 (0) | 37.5 (0) | 0 (0) | 0 (0) | 27.0 (0) |
| 5 extra /1000 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 6 roll order errors /1000 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 7 shortest tap always reported (ms) | 25 | 3 | 4 | 2 | 4 | 2 | 4 |
| 8 press point (mm); drift | 2.22 ± 0.19; 0.000 | 2.55 ± 0.17; 0.000 | 3.02 ± 0.00; −0.007 | 3.02 ± 0.00; −0.012 | 2.23 ± 0.01; −0.012 | 2.23 ± 0.01; −0.011 | 2.91 ± 0.01; −0.004 |
| 9 hysteresis (mm) | 0.19 | 0.14 | 0.17 | 0.29 | 0.16 | 0.24 | 0.17 |
| 10 noise margin σ / spikes | >x4 / 10/s | >x4 / >10/s | x4 / 0.1/s | x4 / 0.1/s | >x4 / 0.1/s | >x4 / 0.1/s | x2 / >10/s |
| 11 cold start, first / rested (mm) | 0.01 / 0.01 | 0.00 / **+0.53** | −1.02 / 0.00 | −1.02 / 0.00 | −0.76 / 0.00 | −0.75 / 0.00 | −0.90 / 0.00 |

### Convex sensor curve

| Criterion | HHKB A2.49 | ikarosu | A0.12 3.0/4ms | A0.12 3.0/2ms | A0.12 2.2/4ms | A0.12 2.2/2ms | ikarosu-rc1 3.0 |
|---|---|---|---|---|---|---|---|
| 1 press latency median / p95 (ms) | 11.1 / 20.4 | 2.8 / 3.6 | 3.0 / 5.0 | 1.8 / 2.9 | 3.0 / 4.9 | 1.8 / 2.9 | 4.5 / 6.5 |
| 2 release latency median / p95 (ms) | 30.3 / 39.5 | 21.3 / 22.1 | 6.6 / 8.5 | 3.3 / 4.3 | 6.7 / 8.5 | 3.3 / 4.5 | 4.3 / 6.0 |
| 3 jitter p95−p5 (ms) | 18.4 | 1.6 | 3.9 | 2.3 | 3.9 | 2.2 | 3.6 |
| 4 missed /1000 (past the point) | 34.0 (0.5) | 63.0 (0) | 119.5 (0) | 117.0 (0) | 26.5 (0) | 25.5 (0) | 87.5 (0) |
| 5 extra /1000 | 0 | 0 | 0.5 (1 press chatter) | 0 | 0 | 0 | **2.5 (5 press chatter)** |
| 6 roll order errors /1000 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 7 shortest tap always reported (ms) | 25 | 3 | 4 | 2 | 4 | 2 | 4 |
| 8 press point (mm); drift | 2.81 ± 0.15; 0.009 | 3.05 ± 0.12; 0.001 | 3.44 ± 0.00; 0.009 | 3.44 ± 0.00; 0.004 | 2.88 ± 0.00; 0.000 | 2.88 ± 0.00; 0.000 | 3.37 ± 0.01; 0.005 |
| 9 hysteresis (mm) | 0.16 | 0.11 | 0.10 | 0.14 | 0.12 | 0.15 | 0.11 |
| 10 noise margin σ / spikes | >x4 / 1/s | >x4 / >10/s | x2 / 0.1/s | x4 / 0.1/s | >x4 / 0.1/s | x4 / 0.1/s | **x1** / >10/s |
| 11 cold start, first / rested (mm) | 0.00 / 0.01 | 0.00 / +0.19 | −0.75 / 0.00 | −0.75 / 0.00 | −0.68 / 0.00 | −0.67 / 0.00 | −0.67 / 0.00 |

The convex curve moves every point deeper (a configured 3.0 mm lands at 3.4 mm), so more shallow strokes miss; that
is a property of the sensor curve, the same for every firmware. No firmware missed a stroke that went past its point
except A2.49 (1 of 2,000; most likely a stroke that stayed past the point for less than one 20 ms scan, guess).

### Noise and spike sweeps (extra / missed per 1,000, 400 keystrokes)

| Sweep | HHKB A2.49 | ikarosu | A0.12 3.0/4ms | A0.12 3.0/2ms | A0.12 2.2/4ms | ikarosu-rc1 3.0 |
|---|---|---|---|---|---|---|
| σ ×1, lin / cvx | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / **2.5** |
| σ ×2, lin / cvx | 0 / 0 | 0 / 0 | 0 / 2.5 | 0 / 0 | 0 / 0 | **5.0 / 5.0** |
| σ ×4, lin / cvx | 0 / 0 | 0 / 0 | 2.5 / 5.0 | 10.0 / 12.5 | 0 / 0 | 2.5 / **15.0** |
| spikes 0.1/s, lin / cvx | 0 / 0 | 0 / 0 | 2.5 / 2.5 | 7.5 / 7.5 | 2.5 / 2.5 | 0 / 0 |
| spikes 1/s | 0 / 2.5 | 0 / 0 | 42.5 / 42.5 | 77.5 / 77.5 | 42.5 / 42.5 | 0 / 0 |
| spikes 10/s | 20 / 25 | 0 / 0 | 420 / 420 | 870 / 870 | 420 / 418 | 0 / 0 |

### Hover and spike scenarios (first run's S5, rerun)

A finger held in the middle of each firmware's own hysteresis band for 3 s on each of the 4 sweep keys (A S D F), at σ ×1, ×2,
×4: extra presses in total. Isolated +2000-count spikes of 1, 3 and 10 ms on idle keys: ghost presses out of 40.

| | HHKB A2.49 | ikarosu | A0.12 3.0/4ms | A0.12 3.0/2ms | A0.12 2.2/4ms | ikarosu-rc1 3.0 |
|---|---|---|---|---|---|---|
| hover ×1 / ×2 / ×4, linear | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 2 / 49 | 0 / 0 / 8 | 0 / 6 / 99 | 0 / **27 / 187** |
| hover ×1 / ×2 / ×4, convex | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 8 / 71 | 0 / 3 / 47 | 0 / 21 / 110 | **3 / 77 / 281** |
| spikes 1 / 3 / 10 ms, linear | 0 / 3 / 27 | 0 / 40 / 40 | 14 / 27 / 40 | 20 / 40 / 40 | 14 / 27 / 40 | 0 / 29 / 40 |
| repeated letter, 70 ms apart, reported of 24 (lin / cvx) | 4 / 8 | 12 / 24 | 24 / 24 | 24 / 24 | 19 / 24 | 24 / 24 |

A 3 ms or 10 ms "spike" is as long as a real tap, so every fast firmware reports it; the HHKB's 20 ms scan misses
most of them. Repeated letters: the key rises only to 1.0–2.5 mm between taps; a firmware reports the second tap only
if the key went back above its release point for long enough. No firmware doubled a tap.

## Rubric

Scores 1–5 against anchors written before the results were read (the 1 / 3 / 5 anchors are in the first column;
2 and 4 lie between). Each score cites the numbers it rests on. A0.12 is scored at 3.0 mm and 4 ms, the setting of the user's unit
at the rate believed real; the other stock variants are noted where they differ.

| Dimension (anchors 1 / 3 / 5) | HHKB A2.49 | ikarosu | A0.12 3.0/4ms | ikarosu-rc1 0.3.3 | Confidence |
|---|---|---|---|---|---|
| **Steadiness**: 1 = extras from a resting/hovering finger at σ ×1; 3 = none at ×1, extras at ×2 or with spikes ≤ 1/s; 5 = none up to ×4 and spikes at 10/s | **4**: no extras at any σ or hover; 20–25/1000 at 10 spikes/s | **5**: no extras in any sweep, hover or spike rate | **3**: hover extras from ×2; 14/40 ghost presses from 1 ms spikes, extras from 0.1 spikes/s | **2**: immune to spikes, but hover extras at ×1 (convex) and ×2 (linear, 27), corpus chatter 2.5/1000 on convex | medium: depends on the noise model |
| **Forgivingness**: 1 = misses past the point or doubles; 3 = none missed, short taps only above ~10 ms, doubles on repeats; 5 = none missed, every tap ≥ scan period once, no doubles | **2**: 1 of 2,000 past the point missed; taps under 25 ms not always reported; fast repeated letters merged (4 of 24) | **4**: none missed; taps from 3 ms (2 reads); some fast repeats merged (12 of 24, linear) | **5**: none missed; taps from 4 ms (one pass); all repeats | **4**: none missed; taps from 4 ms (two 2 ms reads); all repeats | high |
| **Predictability**: 1 = spread or drift > 0.2 mm, or cold start off by > 0.5 mm; 3 = spread 0.05–0.2, drift < 0.1, cold 0.2–0.5; 5 = spread < 0.05, drift < 0.05, cold within 0.1 | **3**: spread sd 0.19 mm (factory thresholds per key); no drift; no cold-start effect | **2**: spread 0.17; no drift; a finger resting at power-up moves that key's point 0.53 mm deeper until reset | **2**: spread 0.00, no drift, but a cold key presses 1.02 mm shallower until its first full press | **2**: as A0.12; cold key 0.90 mm shallower | high (emulated rules); the depth in mm depends on the curve |
| **Responsiveness**: 1 = press p95 > 20 ms or jitter > 15; 3 = p95 5–20, jitter 3–15; 5 = p95 < 5 and jitter < 3 | **1**: p95 20.4, jitter 17.9 | **5**: p95 3.6, jitter 1.6 | **4**: p95 5.0, jitter 3.9 (2 ms mode: 3.0 / 2.3) | **4**: p95 6.5, jitter 3.6 | high |
| **Fidelity to hardware intent**: 1 = off the configured depth by > 0.5 mm or ignores the sensor's range; 3 = 0.2–0.5 mm, or depth fixed by factory thresholds; 5 = within 0.1 mm on both curves | **3**: depth from factory thresholds | **3**: factory thresholds, but 0.33 mm deeper than A2.49 on the same keyboard (below) | **4**: 3.02 mm at 3.0 (linear); 3.44 on convex, as any linear mapping | **4**: 2.91 mm at 3.0 (linear, −0.09 by its bias B), 3.37 on convex | medium: the curve is a model |

## Pairwise verdicts

### HHKB: A2.49 → ikarosu. Better for a typist, with one regression

- **Much faster and more even** (emulated): the scan is 1.25 ms instead of 20 ms. Press latency median 2.8 ms
  instead of 11.5, p95 3.6 instead of 20.4, jitter 1.6 instead of 17.9. Taps from 3 ms are reported (A2.49: 25 ms);
  fast repeated letters merge half as often. Release takes 21 ms, by design (20 ms continuously below T − 50), still
  faster than A2.49's 30.
- **Spike-proof**: edge confirmation (two consecutive readings) gives 0 ghost presses at any spike rate; A2.49 turns
  10 spikes/s into 20–25 extras per 1,000. Both are quiet under Gaussian noise up to ×4.
- **Deeper actuation** (emulated, from the image's behaviour): ikarosu presses at 2.55 mm instead of 2.22 (linear),
  3.05 instead of 2.81 (convex). The readings show why: A2.49 actuates at about the factory threshold T1 itself
  (EEPROM 0x08001100; key A: rest 177, press at ≈1783 against T1 1762; key D: ≈1967 against 1937). ikarosu uses
  rest + F1 (A: ≈1945 against 177 + 1762; D: ≈2340 against 396 + 1937). That adds each key's rest, 124–396 counts on
  this keyboard, 0.2–0.55 mm. Shallow strokes that A2.49 counts are missed (19 per 1,000 instead of 2, linear).
  This is ikarosu's own open question 1 ("stock's source of T0 on a normal boot is unknown",
  `archived-docs/20261202/spec/calibration.md`). In the emulator, A2.49's T0 adds nothing.
- **Power-up with fingers on keys**: rest is learned once from the first 16 samples. A finger resting at 0.6 mm
  during power-up makes that key press 0.53 mm deeper (linear; 0.19 convex) until the next reset. A2.49 is
  unaffected. The spec documents this as a consequence.

### RC1: A0.12 → ikarosu-rc1 0.3.3. A trade, not a clear gain

- **Impulsive noise: much better.** Two consecutive reads to press: 0 of 40 ghost presses from 1 ms spikes
  (A0.12: 14), and 0 extras even at 10 spikes/s (A0.12 4ms: 420 per 1,000).
- **Noise near the press line: worse.** A finger hovering in the band chatters more: 27 against 2 extra presses at
  σ ×2 (linear), 77 against 8 (convex); at ×1 on convex it chatters at all (3) and in the corpus 5 times (A0.12: 1).
  The cause is twice as many samples (2 ms against 4 ms) through the same ±20-count band; one extra sample of
  confirmation does not cancel that for slow noise.
- **Latency**: press 4.6 ms median instead of 3.1 (+1.5 ms for the second read), p95 6.5 instead of 5.0; release
  4.0 instead of 6.4 ms, earlier and steadier. Jitter is about the same (3.6 against 3.9).
- **Press point**: 2.91 mm instead of 3.02 at 3.0 mm, the intended 0.1 mm early bias. Cold keys behave like stock
  (until a key's first full press, 0.90 mm shallower against 1.02).

## The user's two questions, updated

**Why a Realforce feels more sensitive than the HHKB.** It is not a much shallower actuation point: at its factory
2.2 mm the RC1 presses at 2.23 mm, the HHKB at 2.22 mm (linear, emulated; the user's 3.0 mm setting is deeper than
both). What differs:

1. **Speed and brevity** (emulated): A0.12 reports a press 3 ms after the crossing (p95 5), A2.49 11.5 ms (p95 20).
   Any tap of 4 ms or more registers on the RC1; the HHKB needs 25 ms. A light, quick touch that the HHKB lets pass
   is a keystroke on the RC1.
2. **Cold keys** (emulated): until a key has been fully pressed once after power-up, A0.12 actuates about 0.75–1.0 mm
   shallower than its setting (3.0 → about 2.0 mm). The HHKB has no such phase.
3. **Spikes** (emulated): A0.12 turns a single 1 ms disturbance into a press (14 of 40); A2.49 (one read every 20 ms)
   almost never does.
4. **Physical** (static): 30 g against 45 g springs. Not emulated, likely the largest single factor.

**Why ikarosu-rc1 feels steadier than stock.** The emulation supports two causes and rejects a third:

- Supported: it ignores 1–2 ms disturbances completely (0 against 14 of 40, 0 against 42.5 per 1,000 at 1 spike/s).
  If the real RC1's noise has short bursts (USB, LED or radio activity; not measured), stock would type the odd stray
  or doubled key and ikarosu-rc1 would not.
- Supported: releases come 2.4 ms earlier and more evenly (4.0 / 6.0 against 6.4 / 8.3 ms), so a key lets go as soon
  as the finger does.
- Not supported: steadier near the press point. Under slow Gaussian noise a hovering finger chatters more on
  ikarosu-rc1 than on stock. This is a known property in ikarosu-rc1's spec ("Chatter near the press point").

Which of these the user feels depends on the real noise of the RC1, which is the main unknown (below).

## 0.3.2 against 0.3.3

The brief named the 0.3.2 image, but by the time of this run the build folder held 0.3.3 (`55196bb`: learners on
4 ms learner steps, actuation bias B = 42), so the tables above use 0.3.3. 0.3.2 was rebuilt from `e804493` in a
scratch copy (ikarosu-rc1 untouched) and run through the base scenarios with the same seeds. The figures below come
from that base job (`compare.run`, seed 1). Hover distance is measured in the emulator at the moment of the hover
scene, with the hover depth set from that firmware's own warm sweep. The hover distances come from a one-off probe of
the firmwares' C3 state during that job; they are not part of `runall.py`. To repeat the 0.3.2 job:
`runall.py --eeprom <dump> --ikarosu-rc1 <0.3.2 image> --cfg ikarosu-rc1 --curve linear --job base --out <file> job`
(see the README).

| Base job, linear / convex | A0.12 4 ms | 0.3.2 | 0.3.3 |
|---|---|---|---|
| Learned span after the sweeps (counts, mean of 4 keys) | 2129 / 2139 | 2039 / 2087 | 2115 / 2128 |
| Warm press point (mm) | 2.95 / 3.42 | 2.85 / 3.38 | 2.85 / 3.34 |
| Hover depth to press line at hover time (counts) | ≈79 / ≈59 | ≈133 / ≈88 | ≈70 / ≈56 |
| Hover chatter, σ ×2 (extra presses) | 2 / 8 | 0 / 7 | 27 / 77 |
| Hover chatter, σ ×4 | 49 / 71 | 29 / 116 | 187 / 281 |
| Ghost presses from 1 ms spikes (of 40) | 14 | 0 | 0 |
| S1 press / release latency, median (ms) | – | 5.7 / 4.5 (lin) | 5.5 / 4.8 (lin) |

- **0.3.3 fixes the span learner.** 0.3.2's learned span sits 4 % below stock's; 0.3.3's is within 1 %. The bias
  B = 42 then pulls the threshold back down, so the warm press point is the same as 0.3.2's (2.85 mm, linear).
- **The jump in hover chatter is mostly not a new defect.** The hover scene puts the finger halfway between the press
  and release points measured in the earlier warm sweep. 0.3.2's span keeps growing after that sweep (2039 → ≈2175
  by the hover), so its threshold moves 0.1 mm deeper and the finger ends up about 130 counts short of the press
  line, where little noise reaches it. 0.3.3's span is already near its final value, so the finger sits about 70
  counts from the line, the same distance as stock's (≈79). At equal distance, 0.3.3 still chatters far more than
  stock (27 against 2, 77 against 8), which is the 2 ms sampling described above, not the 0.3.3 change.
- The same placement effect flatters **A0.12 2 ms** (its span also learns low, so its hover sits ≈143 counts from the
  line), so its low hover counts should not be read as stock being steadier at 2 ms.

## Suspected firmware defects

- **ikarosu (Hybrid)**: the threshold is rest + F1 where A2.49 uses F1 alone (emulated), so ikarosu actuates
  0.2–0.55 mm deeper per key than stock on the same keyboard, and deeper still on a key touched during power-up
  (+0.53 mm, until reset). Whether this is a defect depends on its open question 1; the emulator answers it for
  A2.49's code paths that the emulator exercises (normal boot, no calibration mode).
- **ikarosu-rc1 0.3.3**: more chatter than stock near the press line under slow noise (hover ×2: 27 against 2;
  convex ×1: 3 against 0; corpus convex 2.5 against 0.5 per 1,000). Documented in its spec as known for 0.3.2.
  0.3.3 is not a regression on this point: with the finger at the same distance from the press line as on stock,
  0.3.2 would chatter as 0.3.3 does; its lower hover counts come from its drifting span (see "0.3.2 against 0.3.3").
  A fix would belong in the decision rule (more confirming reads near the line, or a wider band at 2 ms), not the
  learner.

## Caveats

- **Noise model** (model): Gaussian per-key σ from idle dumps (RC1: reads 48 ms apart, so nothing is known below
  that; HHKB: σ 4 counts, a guess), plus synthetic spikes. Every steadiness result rests on it. The real noise
  spectrum of either keyboard is the main unknown, and the steadiness ranking of A0.12 against ikarosu-rc1 flips
  depending on whether it is slow or impulsive.
- **Sensor curves** (model): only two shapes; mm values move with the curve, while counts and ms do not.
- **ikarosu runs on an extended emulator**: `hybrid_rtos.py` is new. It boots ikarosu, enumerates USB and scans every
  1.25 ms, with key reports matching every intended keystroke, but its timing of interrupts and busy-waits is
  approximate (a CNT read costs 1 µs, a SysTick VAL read 8 cycles). It has not been checked against hardware.
  `hybrid_rtos.py`'s docstring was corrected after the run; the code is the same as the run's (the manifest's
  `tree_sha256` predates the docstring edit).
- **A0.12 2 ms** is the first run's emulator timing (every timer doubled), not a firmware option.
- **"Missed"** includes strokes that never reached the press point; a deeper point misses more of them by design.
  The corpus depth distribution (5 % at 0.6–0.8 of travel, 20 % at 0.8–0.97) decides those numbers.
- **Hover placement**: the hover depth comes from each firmware's warm sweep. A learner that drifts after the sweep
  (0.3.2, A0.12 at 2 ms) leaves the finger further from its press line and understates its chatter. A0.12 4 ms and
  0.3.3 hover at similar distances (≈79 and ≈70 counts, linear), so their comparison stands.
- **Latency** stops at the USB report the firmware queues; USB polling and the host are not modelled.
- Rubric scores are judgement against fixed anchors; the numbers they cite are not.
