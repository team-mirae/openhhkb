# Key sensing: HHKB Hybrid A2.49, REALFORCE RC1 A0.12 and ikarosu-rc1 (2026-12-20)

This note answers two questions. Why does a Realforce feel more sensitive than an HHKB? And why does ikarosu-rc1 feel
steadier than the RC1's stock firmware? To find out, each firmware ran in its emulator, and every key-sensing input
got the same synthetic typing. Tools: [tools/sensing-compare](../tools/sensing-compare/). Raw results:
`tools/sensing-compare/results/`.

Firmwares: PFU **A2.49** (`HHKB820_FW_JP_A249.hfb`, the user's HHKB Hybrid Type-S, EEPROM factory calibration from
its 2026-11-27 dump) in `hybrid-emu`. Topre **A0.12** (`C1HJ_verA012.rfb`) in `rc1-emu`. **ikarosu-rc1** in
`rc1-emu`, using the 0.3.2 image. The 0.3.1 image was not in the build folder. From 0.3.1 to 0.3.2 (`eba11d7..e804493`)
only the Vial drawing, the docs and the version change; `firmware/core` and `firmware/platform` are identical. Both
RC1 images booted with the stored APC map of our RC1, 3.0 mm (APC4). A0.12 also ran with the factory default, 2.2 mm.

Confidence labels: **hardware**: measured on a real keyboard. **emulated**: observed while running the real image in
an emulator. **static**: read from code or data. **model**: an input assumption of this study. **guess**: inferred
and unchecked.

## Common physical scale (model)

| Item | RC1 | HHKB Hybrid Type-S | Label |
|---|---|---|---|
| Travel | 4.0 mm | 3.8 mm | static (spec sheets) |
| Key weight | **30 g** (our unit is `C1HJ53`, ivory 30 g) | **45 g** | static (SKU tables) |
| Signal at rest / bottom | per-key rest and noise from our RC1's idle dumps; full-travel delta 2150 counts (bottom-out jitter 47) | per key, dmk's rest and bottom-out readings of the same Hybrid (`ikarosu/docs/data/2026-11-27-dmk-readings-bottom-out.txt`), about 2500–2900 counts of delta | hardware (RC1: `tools/rc1-emu/rc1_analog.json`, live reads 2026-12-19/20); HHKB: hardware, but under **dmk's** ADC timing, not A2.49's (low-medium that the scale matches) |
| Noise | per key σ 3–25 counts (median 10.7), white | σ 4 counts, white | RC1 hardware (σ), but the reads are 48 ms apart so the spectrum below that is unknown; HHKB guess |
| Travel → signal | **linear** (main case; A0.12's own APC rule assumes a delta linear in depth) and **convex** (`1−e^(−1.5u)`-type: steep near the bottom, as a 1/gap capacitor would be) | same two curves | model, low: nothing position-resolved has been measured on either keyboard |

Every depth below is in mm of key travel under one of these curves. The linear curve is the default; "convex" is a
sensitivity check that moves every point deeper.

## Mechanisms

### HHKB Hybrid, A2.49

- **Sensor:** the MCU's own 12-bit ADC (not a comparator), one cell at a time through the row/column multiplexers.
  hybrid-emu answers each conversion with the reading of the selected cell (**static**: `hybrid_emu.py`).
- **Decision:** a fixed per-key threshold from the factory calibration (EEPROM `0x08081100`, T1). In emulation, a slow
  sweep presses when the raw reading passes **T1** (A 1762, S 1877, D 1937, F 1893; within 1 %) and releases about
  50 counts lower. Existing notes say T0 + T1; the emulated sweep does not fit that (**emulated**). There is **no baseline
  tracking**: the threshold is absolute, so a drift of the rest level moves the actuation point (+150 counts ≈ 0.2 mm
  shallower) (**static/emulated**).
- **Where that is in travel:** across all 69 keys, the median press point is 58 % of the rest→bottom delta (range 43–69 %),
  i.e. **2.2 mm (1.6–2.6) linear, 2.8 mm (2.3–3.1) convex**. Hysteresis is 50 counts ≈ **0.07 mm**. If the factory T0 is
  the rest level on A2.49's own scale, the point is 52 % (1.4–2.3 mm linear) (`static.py`; low-medium, because of the
  scale question above).
- **Timing:** each key is read **once every 20 ms** (TIM21 at 1.006 ms, PSC 99 / ARR 160 at 16 MHz, checked; one matrix
  pass per 20 ticks). A reading over the threshold is re-read 0.67 ms later, then reported. A release needs **two
  readings 20 ms apart** (**emulated**). Pulses of full travel: 5 ms 1/6 reported, 10 ms 2/6, 15 ms 5/6, ≥ 20 ms 6/6.
  Release dips: ≤ 20 ms 0/6, 30 ms 1/6, 40 ms 6/6 (`debounce.py`, **emulated**).

### REALFORCE RC1, A0.12

Rules from `ikarosu-rc1/docs/spec/calibration.md`, which was itself derived in emulation, confirmed here (**emulated**):

- **Per-key baseline and span learning:** delta d = raw − rest. The rest level follows a falling reading fast and a
  rising one slowly (+1 count per 84 samples in band). The span (full-travel delta) starts at **1400** and grows when a
  key is pressed deeper; it ends near the real 2150 after the first bottom-out.
- **Threshold:** thr = APC/4.0 mm × span. A press needs d > thr + 20, a release d < thr − 20, so the hysteresis is
  40 counts ≈ **0.07 mm**, the same as the HHKB's in mm. The maps are 0.8 / 1.5 / 2.2 / 3.0 mm; the factory default is
  2.2, and our unit has 3.0 stored (**hardware** dumps).
- **Cold keys:** until a key is first bottomed out after power-up, span = 1400, so it actuates at **65 % of its nominal
  depth** (3.0 → 1.95 mm, 2.2 → 1.43 mm linear) (**emulated**).
- **Timing:** each key is sampled **every 4 ms** in the current emulator (75 samples in 300 ms). The ikarosu-rc1 spec
  says 2 ms; it was written against an older emulator, before the uncommitted TIM6/TIM7 clock change in the working
  tree. **Press on the first sample** over the threshold; release after **two** consecutive samples. Pulses: 1 ms 1/6,
  2 ms 4/6, ≥ 4 ms 6/6; dips: 4–5 ms 1/6, 6 ms 3/6, ≥ 8 ms 6/6 (**emulated**).
- **Rapid trigger** exists per APC map entry but is off in every stock map, so it is not exercised (**static**).

### ikarosu-rc1 0.3.1/0.3.2

- **Rules:** a clean-room implementation of the same rest, span, threshold and hysteresis rules (`firmware/core/calib.c`,
  **static**). It reads the stored APC map from Topre's settings bank, so our unit runs at 3.0 mm as on stock.
- **Two differences in timing:**
  - It **samples every 2 ms**, twice as often as emulated A0.12 (**emulated**).
  - It needs **two consecutive samples to press**; A0.12 needs one. Release also needs two
    (`CALIB_PRESS_CONFIRM 2`, **static**). Pulses: ≤ 2 ms 0/6, ≥ 3 ms 6/6; dips: 2 ms 1/6, 3 ms 3/6, ≥ 4 ms 6/6
    (**emulated**).
- **Side effect:** the span learner shrinks the span by 1 per sample while the key is near the bottom, and ikarosu takes
  twice as many samples. In the same scene its spans settle **4–5 % lower** (A 2033 vs 2119, S 2053 vs 2156). So at
  3.0 mm it actuates at **2.8–2.85 mm** instead of 2.95–3.0 mm (**emulated**; ikarosu should check this against the spec).

## Results

All runs use one boot per firmware. Latency runs from the moment the finger path crosses that firmware's static press
or release point to the USB report. Each S1 row covers 10 strokes × 4 speeds (40, 80, 120, 200 ms holds).

### S0/S1: points, keystrokes, latency

| Firmware [curve] | press mm (warm) | release mm | cold press mm | taps to 2.25 / 2.5 mm registered | full strokes | press latency ms, median (range) | release latency ms |
|---|---|---|---|---|---|---|---|
| HHKB A2.49 [linear] | 2.2–2.5 | 2.0–2.3 | same (no learning) | 39/40, 38/40 | 40/40 | **10.8** (1.6–22.5) | **29.5** (19.8–40.5) |
| HHKB A2.49 [convex] | 2.8–3.0 | 2.6–2.9 | same | 0, 0 | 40/40 | 11.8 (1.6–20.4) | 29.5 (22.0–39.9) |
| RC1 A0.12, APC 3.0 [linear] | 3.0 | 2.8–2.9 | 2.0 | 0, 0 | 40/40 | **2.9** (1.4–5.2) | **6.0** (4.3–8.2) |
| RC1 A0.12, APC 3.0 [convex] | 3.4 | 3.3 | 2.7 | 0, 0 | 40/40 | 2.8 (1.0–5.1) | 6.8 (4.7–8.7) |
| RC1 A0.12, APC 2.2 [linear] | 2.2 | 2.1 | 1.5 | 40/40, 40/40 | 40/40 | 3.7 (1.2–8.1) | 6.6 (3.2–8.9) |
| ikarosu-rc1, APC 3.0 [linear] | 2.8–2.9 | 2.7 | 2.0 | 0, 0 | 40/40 | **5.7** (5.1–7.2) | **4.5** (3.2–5.6) |
| ikarosu-rc1, APC 3.0 [convex] | 3.4 | 3.3 | 2.7 | 0, 0 | 40/40 | 5.4 (4.5–6.7) | 4.5 (3.8–5.9) |

Taps that stopped at 2.0 mm were registered by no firmware at these settings. The HHKB taps it missed were the 40 ms
ones (8–9/10). No firmware produced an extra keystroke in S1.

### S2: resting finger (8 s at a depth, ±0.2 mm slow drift + tremor), presses produced

| Firmware [curve] | cold 0.5 / 1.0 / 1.5 / 2.0 mm | warm 0.5 / 1.0 / 1.5 / 2.0 mm |
|---|---|---|
| HHKB A2.49 [linear] | 0 / 0 / 0 / 4 (K: threshold 2.1 mm) | 0 / 0 / 0 / 0 |
| HHKB A2.49 [convex] | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| RC1 A0.12, APC 3.0 [linear] | 0 / 0 / 0 / 5 | 0 / 0 / 0 / 0 |
| RC1 A0.12, APC 2.2 [linear] | 0 / 0 / **4** / 1 | 0 / 0 / 0 / 5 |
| ikarosu-rc1, APC 3.0 [linear] | 0 / 0 / 0 / **21** | 0 / 0 / 0 / 0 |
| (convex, both RC1) | 0 everywhere | 0 everywhere |

A resting finger fires a key only when rest + drift reaches that key's point. For the RC1 that happens at a cold key's
65 % point. A finger resting right on a point chatters, and ikarosu chatters more there (21 vs 5).

### S3: same letter 6 times, key lifted only to 1.0–2.5 mm in between (reported of 6)

| Firmware [curve] | 70 ms period | 100 ms | 140 ms |
|---|---|---|---|
| HHKB A2.49 [linear] | 1 / 1 / 1 / 1 | 1 / 1 / 1 / 1 | 6 / 6 / 1 / 1 |
| HHKB A2.49 [convex] | 3 / 3 / 2 / 2 | 6 / 5 / 2 / 1 | 6 / 6 / 6 / 6 |
| RC1 A0.12, APC 3.0 (both curves) | 6 everywhere | 6 | 6 |
| RC1 A0.12, APC 2.2 [linear] | 6 / 6 / 6 / 1 | 6 / 6 / 6 / 1 | 6 / 6 / 6 / 1 |
| ikarosu-rc1, APC 3.0 (both curves) | 6 everywhere | 6 | 6 |

The RC1 firmwares re-press whenever the key rises above the release point, even briefly. The HHKB merges fast
repeats unless the key stays above its release point for 30–40 ms.

### S4: rolls (2–4 keys, onsets 15 or 35 ms apart, 5 each)

No firmware missed or added a key. Order: the HHKB swapped keys in 5 of 15 rolls at 15 ms onsets and 0 at 35 ms. The
RC1 firmwares kept order in every roll. Onset→report median: HHKB 25–29 ms, A0.12 at 3.0 mm 20–22 ms (17 at 2.2 mm),
ikarosu 22–24 ms. Here the onset is when the finger starts moving, so this includes travel time.

### S5: noise, drift, spikes

| Firmware [curve] | chatter at hysteresis midpoint, 3 s × 4 keys: noise ×1 / ×2 / ×4 | ±150-count drift over 12 s: strokes / ghost presses | ghost presses from +2000-count spikes (40 each): 1 / 3 / 10 ms |
|---|---|---|---|
| HHKB A2.49 [linear] | 0 / 0 / 0 | 20/20, 0 | 0 / 9 / 6 |
| RC1 A0.12, APC 3.0 [linear] | 0 / 2 / 49 | 20/20, 0 | **14** / 27 / 40 |
| RC1 A0.12, APC 3.0 [convex] | 0 / 8 / 71 | 20/20, 0 | 14 / 27 / 40 |
| RC1 A0.12, APC 2.2 [linear] | 0 / 6 / 99 | 20/20, 0 | 14 / 27 / 40 |
| ikarosu-rc1, APC 3.0 [linear] | 0 / 0 / 29 | 20/20, 0 | **0** / 29 / 40 |
| ikarosu-rc1, APC 3.0 [convex] | 0 / 7 / 116 | 20/20, 0 | 0 / 29 / 40 |

In a slow sweep with the measured noise, ikarosu double-pressed 2 of 4 keys (linear) and 1 (convex). A0.12 and the
HHKB did not. The HHKB's noise σ is a guess (4), so its noise rows only show that 20 ms sampling leaves few chances to
chatter.

## What explains the two impressions

**"Realforce feels more sensitive than the HHKB."** Most likely, in order:

1. **Key weight: our RC1 is a 30 g model, the Hybrid Type-S is 45 g** (static, high confidence on the specs). This is
   physical and probably the largest factor. Lighter springs reach the actuation point with less force, and a resting
   finger sinks further.
2. **Response time and short-touch filtering** (emulated, medium):
   - A2.49 reads each key every 20 ms. Its press latency is 11 ms median and up to 22 ms; release latency is 30 ms.
     A touch that stays past the point for less than about 15 ms is often dropped, and fast repeats merge.
   - A0.12 reads every 4 ms. Its press latency is about 3 ms and release about 6 ms, it takes a 3–4 ms touch, and it
     re-presses on any lift above the release point.
   - So the RC1 answers every brief, light touch at once, which reads as "sensitive".
3. **Not the actuation depth or the hysteresis** (medium). A2.49's points are about 2.2 mm (linear), close to the RC1's
   2.2 mm default. Our RC1 is set to 3.0 mm, which is deeper than the HHKB. Both firmwares use about 0.07 mm of
   hysteresis.
4. **Only a little from cold keys** (emulated, low impact). Until a key is first bottomed out after power-up, it actuates
   at 65 % of the set depth. Most keys warm up within seconds of typing.

**"ikarosu-rc1 feels steadier than RC1 stock."** Emulation does not show a clear stability gain in the sensing:

- **For ikarosu:**
  - It needs two samples to press, so it ignores 1–2 ms glitches: 0/40 ghosts from 1 ms spikes, against 14/40 on A0.12
    (emulated, high for the rule). Whether the real RC1 has such impulsive noise is **unknown**. The C3 reads are 48 ms
    apart and cannot see it. If it does, A0.12 would type occasional stray characters or double letters, and ikarosu
    would not. That would be felt as "steadier" (guess).
  - Its timing is more even: press latency 5–7 ms against 1–5 ms on A0.12, release 3–6 ms against 4–9 ms. That
    difference is probably too small to feel (low).
- **Against ikarosu:**
  - It samples twice as often with the same 40-count hysteresis. Under white noise at the threshold it chatters as
    much as A0.12 or more: a finger resting on a cold key's point gave 21 presses against 5, and the noisy sweep gave
    double presses (emulated).
  - Its span settles 4–5 % lower, so it actuates about 0.15 mm earlier at 3.0 mm. That should make it slightly more
    sensitive, not less.
- **Other possible causes, outside the sensing logic and untested here:**
  - Less electrical activity during scans could lower real ADC noise. That depends on what 0.3.x leaves off compared
    with stock (Bluetooth module, fuel gauge polling, LED PWM); these could not be checked here.
  - The USB report path differs.
  - Expectation.

## What cannot be known without hardware

- The travel→signal curve of either switch (the linear/convex spread above is up to 0.6 mm). This needs reads at
  known plunger positions.
- RC1 noise spectrum and impulsive noise below 48 ms. A0.12's real per-key sampling period: 4 ms (current emulator)
  or 2 ms (earlier emulation and the ikarosu-rc1 spec).
- A2.49's 20 ms period on real hardware. It follows from the firmware and a 1 kHz timer that the emulator models
  correctly, but USB vs battery mode detection on hardware was not checked.
- A2.49's ADC scale against dmk's readings, which sets where T1 sits in mm (52–58 % of travel).
- Whether ikarosu-rc1 on hardware is quieter electrically than A0.12. A C3 idle-noise read under each firmware would
  answer it, read-only.
- And how much of either impression is physical (30 g against 45 g, keycaps, case) rather than firmware.
