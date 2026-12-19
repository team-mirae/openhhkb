# tools/rc1-emu/

An emulator of the **REALFORCE RC1 (STM32L433RCT6)** that runs Topre's own application from the official `.rfb`,
and the checks that tie **vrc1** (the virtual RC1 in `tools/responder`) to it. Built from `tools/hybrid-emu`
(Unicorn Cortex-M4, the same USB device and host models). Nothing vendor-made is bundled: you supply the `.rfb`.
This never talks to a real keyboard.

```
uv venv v && uv pip install --python v/bin/python unicorn capstone

v/bin/python difftest.py --rfb ../../firmware/C1HJ_verA012.rfb --dump   # rules vs Topre's application, writes the defaults
v/bin/python vrc1_flash.py --cases ../../firmware/C1HJ_verA012.rfb ../../firmware/C1HK_verA012.rfb
python3 ../responder/responder.py realforce-rc1-jis                       # vrc1 in the VM, for REALFORCE CONNECT

v/bin/python validate.py --rfb ../../firmware/C1HJ_verA012.rfb --dump ../../firmware/rc1-dump-<date>.json
v/bin/python validate.py --rfb some-other-image.rfb --typing-only        # typing test for any firmware
v/bin/python seed.py --rfb ../../firmware/C1HJ_verA012.rfb --dump ../../firmware/rc1-dump-<date>.json
```

## What the emulator covers

Boot at 80 MHz, settings pages at `0x08030000` initialised when blank, the Bluetooth bring-up (with the module model;
without it, it gives up after three tries, about 5 s), USB enumeration (`0853:031A`, EP0 8 bytes, four interfaces, vendor
interface 2 on `0x83`/`0x04`), the vendor commands, flash erase and programming, and `SYSRESETREQ` with every
peripheral put back to its reset value. PC6 low selects USB (high is Bluetooth mode).

**RTOS firmware runs too** (2026-12-20). Exceptions taken from thread mode on the process stack (PSP) stack there
and return with EXC_RETURN `0xFFFFFFFD`, `BASEPRI` masks interrupts, and a PendSV or SysTick set in `ICSR` from
thread mode is taken at once rather than at the next run slice. FreeRTOS needs all three; A0.12, which never uses
PSP, runs exactly as before (difftest gives the same results with and without them). Not modelled: FPU lazy
stacking (a task that uses the FPU would be corrupted) and `CRS` (writes ignored).

**Peripherals the application waits on** (2026-12-20). Without them A0.12 spent its time in HAL timeouts. The
key scan stopped after about 0.42 s, and E0's reset came 4.8 s after the command instead of 0.5 s:

- **MAX17055 fuel gauge** on I2C2 (`0x36`), behaving like a full, rested battery on USB power (no POR flag, data
  ready, model loaded). Registers are 16-bit little-endian and keep what is written, except the bits the part
  clears itself (`Config2.LdMdl`, `Status.POR`). Without it every gauge transfer waits out HAL's 1000 ms timeout.
- **Bluetooth module** (EC2832, `bluetooth.md` in ikarosu-rc1's specs) as an SPI1 slave: chip select PA15, READY
  on PC12 (idle high), ATTENTION on PB6 (idle high). It answers `02` (version 0x12) and the status commands, and
  logs every command. Without it A0.12 retries for about 5 s before scanning.
- **ADC1** (polled single conversions) and **I2C2** (HAL's polled master), SPI with 16-bit `DR` access.
- **Timer kernel clock**: PCLK × 2 when the APB prescaler is not 1 (RM0394 6.2.14). A0.12 runs APB1 at /4, so
  TIM6/TIM7 count at 40 MHz and TIM7 (PSC 39, ARR 124) ticks every 125 µs. It used to tick twice that fast.
- **Interrupts pending inside a critical section** are taken when it ends (`CPSIE i`, `MSR PRIMASK/BASEPRI`).
  Before, they waited for the next run slice (125 µs or more).

The last two fixes removed the TIM7 interrupt storm: with a valid boot record (application CRC, flag 0) at
power-on, A0.12 now boots, enumerates and scans exactly as it does without one. `SYSRESETREQ` keeps the external
devices (gauge, module, key matrix) and resets only the MCU's peripherals.

There is no bootloader: `0x08000000–0x0800FFFF` is not in the `.rfb`, so the application's own vector table
stands in. With a 256 KB flash dump (`load_flash`), Topre's bootloader would run as it does on the keyboard.

## The key matrix and analog front end (`rc1_matrix.py`)

`Keyboard(flash)` is an `RC1` with the 82 keys wired the way ikarosu-rc1's `docs/spec/ec-scan.md` and
`matrix-map.md` describe: drive lines D0-D5 on PA1, PA3-PA7 (active low), multiplexer A on PC2, B on PC13,
address on PC14/PC0/PC1, front end on PA0/PC4, sense on ADC1 channel 4. Each conversion is decoded from the GPIO
output registers at `ADSTART`. A conversion outside a valid cell selection is logged in `anomalies` and reads the
floor, so a new firmware's scan can be checked against the documented sequence. A0.12 produces none.

What a key reads, and where each number comes from (`rc1_analog.json`, built by `make_analog.py`; analog
statistics only, from read-only C3 reads of our C1HJ53 on A0.12, `analysis/realforce-rc1-jis/live-reads-20261220.md`):

| Quantity | Source | Status |
|---|---|---|
| Idle level per key (all 82) | three idle dumps (C3 0-127) and the rate/typing captures | measured |
| Noise per key | spread of the idle reads; for keys with few reads, from where A0.12's rest learner settles (about 1 σ below the mean) | measured / derived |
| Full-travel delta (about 2150 above rest, jitter 47) | peaks of 401 typing strokes (Space, E, A); other keys get the mean | measured on 3 keys, assumed for 79 |
| Stroke shape (rise, fall, hold) | share of 48 ms reads caught in each 5 % band of travel, over 401 strokes | measured (statistically) |
| Slow and half press | the slowest full press and a half press of A (peak about 1100-1300 above rest) | measured |
| Noise model (Gaussian, independent per conversion) | — | guessed |
| Delta linear in travel, same shape for every key | — | guessed |
| No crosstalk between keys, no drift with temperature | — | guessed |

API: `press(k, depth_mm, hold_ms, profile)`, `type(text)` (JIS legends, Shift added), `c3(k)` (A0.12's own view:
state, raw, rest, span), `key_events()` (down/up from the IN reports, decoded with each interface's own HID
report descriptor).

## Seeding from a local dump (`seed.py`)

`seeded_flash(app, dump)` builds the settings pages from one of our read-only dumps (`firmware/rc1-dump-*.json`,
gitignored), which is read at run time and never copied into the repository. It contains the identity page (with
`00000000` in place of the unit number, identity bytes 96-127 / C1 block 2) and both settings banks with the
user's APC map, keymap and settings, rebuilt with the CRCs and sequence numbers flash-layout.md describes. The
emulated keyboard then answers `02` with `C1HJ53` and serves 191 of 192 C1 blocks equal to the dump (block 2 is not
compared).

## Validation (`validate.py`)

Checks Topre's A0.12 in the emulator against what our unit showed. Results on 2026-12-20, A0.12 seeded from the
dump (APC 3.0 mm):

| Check | Emulator | Hardware |
|---|---|---|
| Span learning | 1400 at start-up, 2217 after one full press | 1400, then 2092-2260 |
| Press/release lines (slow presses) | state changes within a few counts of thr + 20 / thr − 20 | same rule, within a few counts |
| Half presses | peak about 1100 above rest, no pressed read, no HID event | peak about 1300, never actuated |
| Idle C3 rest vs the three dumps | 82/82 keys within 4 σ | — |
| Release lag (read pressed while below the release line) | 24 of 394, 21-238 counts below (median 122) | 23 of about 400, 18-215 below (median 89) |
| Press lag | 0 | 0 |
| Typing, 400 random taps of Space/E/A | 400 downs, 400 ups, no doubles; press 3.0 ms, release 6.2 ms after the lines (median) | typed correctly |

**Release lag, explained.** A0.12 converts each key every 4 ms, decides on a sample about one pass later, and
releases only after two consecutive released decisions. The key state therefore flips about 8-16 ms (mean 14) after
the first sample below the release line. C3's raw word is the latest conversion, so a host read that lands in that
window sees "pressed" with raw already below the line. Near the release point raw falls about 200 counts per 4 ms,
hence 20-215 counts. A press needs only one pressed decision, so presses do not lag. The emulated rate matches;
the emulated offsets run about 30 counts larger (median 122 vs 89), so the fall near the line is a little fast.

`--typing-only` types random taps of the keys we have data for (Space, E, A) into any firmware, unseeded. A key is
not pressed again until its last stroke is over. It reports doubles, misses, and the latency of the HID down/up
events from the moment the stroke crosses A0.12's 3.0 mm lines (a reference only: an unseeded firmware uses its own
APC). 200 taps, 2026-12-20: A0.12 200/200, press −0.5 ms, release 14.4 ms (median); ikarosu-rc1 0.3.2 200/200,
no doubles, press 0.5 ms, release 12.0 ms.

## Still not faithful

- Only Space, E and A were ever measured under travel. Every other key gets their mean full-travel delta and stroke
  shape.
- Noise is white and independent; real noise may be correlated between neighbouring cells or with the drive line.
- Release-lag offsets run about 30 counts larger than on hardware (see above). Half presses peak about 1100 above
  rest against about 1300 on the unit (the one recorded half press is the only shape we have).
- Timing is instruction-count based (CPI 1.25), not cycle-accurate. Flash wait states and bus contention are not
  modelled.
- No bootloader (see above), no Bluetooth link (the module only answers SPI), no battery discharge, no FPU lazy
  stacking, no `CRS`.
- E0's 0.5 s reset delay is emulated only; it was never timed on the unit.

## The files

| File | What |
|---|---|
| `rc1_emu.py` | The machine: `RC1(load_app(rfb)).boot()`, `request(cmd, param, payload)`, `wait(ms)`; `stand_in_bootloader` halts at a reset that asks for an update |
| `difftest.py` | Every application reply the rules give, byte for byte against A0.12, plus E0's reset; `--dump` writes `analysis/realforce-rc1-jis/vrc1-rom-defaults.json` (gitignored) |
| `rc1_matrix.py` | `Keyboard`: the key matrix, analog front end and HID decoding on top of `RC1` |
| `rc1_analog.json`, `make_analog.py` | The analog model (statistics only) and the script that builds it from the local captures |
| `seed.py` | Settings pages from a local dump, unit number replaced |
| `validate.py` | A0.12 vs our hardware observations; `--typing-only` for any image |
| `vrc1_flash.py` | Flashes `.rfb` files into the rules the way CONNECT does (02, E0, E1, E2 × 2301, E3, 02), with `--cases` for refusals |

See `analysis/realforce-rc1-jis/vrc1.md` for what is confirmed and what is a model.
