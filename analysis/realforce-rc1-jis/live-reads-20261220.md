# RC1: live key-sensor reads while typing (2026-12-20)

**Hardware, read-only.** `tools/realforce-read/rflive.py` sent only `02` and `C3` to our RC1 (A0.12) over USB.
Nothing was written. Raw logs are in `captures/live-*.jsonl` (git-ignored).

## Setup

- C3 block n = key number n + 1: word 0 high byte pressed, word 1 raw ADC count, word 2 rest, word 3 span, words
  4–11 the span at 20 %…90 % (recomputed live, not constants).
- One read takes 16 ms. Recorded: key A alone for 2 minutes (slow presses, half presses, taps), then Space, E and A
  together for 3 minutes of normal typing (one read of each every 48 ms).
- Active APC map on this unit: APC4, 3.0 mm (ROM block 48 byte 0 = 3).

## Results

| | Space | E | A |
|---|---|---|---|
| Presses seen while typing | 139 | 98 | 163 |
| Rest (idle raw) | 842 | 888–893 | 850–855 |
| Learned span | 1400 → 2092–2168 | 2132–2260 | 2133–2210 |
| Presses reaching ≥ 95 % of travel | 137 | 97 | 161 |

- **Press and release thresholds** match the model A0.12 runs in the emulator: pressed when raw − rest > thr + 20,
  released when < thr − 20, thr = 3.0 mm scaled by the key's span. Slow presses changed state within a few counts of
  the predicted points.
- **Span learning** as emulated: it grows when a key goes past the estimate and shrinks slowly at the bottom. A key
  keeps span 1400 (the start-up minimum) until it is pressed, which is why every earlier dump showed 1400.
- Full travel is about 2100–2260 counts above rest (raw about 3000–3050 at the bottom); the 3200 cap is not reached.
- The raw count rises slowly over the first part of the travel and steeply near the bottom.
- Half presses peaked at about 1300 counts above rest and never actuated. Rapid trigger byte 0 throughout.
- **Releases lag.** In 23 of about 400 releases the key was still reported pressed in a read where raw − rest was
  already 20–215 counts below the release line; the next read always showed it released. No press lagged. This fits
  A0.12 holding a release for a short window (the spec says two samples); the window was not measured further.
  *Emulated (tools/rc1-emu, 2026-12-20)*: A0.12 converts each key every 4 ms, decides on a sample about a pass
  later and releases after two consecutive released decisions, so the state flips 8-16 ms (mean 14) after the
  first sample below the line while C3's raw word is already the latest conversion. With our stroke shapes and
  16 ms reads that gives 24 of 394 releases lagging, 21-238 counts below (median 122), and no press lag.
