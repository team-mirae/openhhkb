# sensing-compare

Drives the key sensing of stock and custom firmwares, each in its emulator, with the same synthetic human typing,
and measures what reaches USB. It never talks to a real keyboard. Write-ups:
[analysis/sensing-comparison.md](../../analysis/sensing-comparison.md) (first run: HHKB A2.49, RC1 A0.12,
ikarosu-rc1) and [analysis/sensing-comparison-2.md](../../analysis/sensing-comparison-2.md) (second run: adds
ikarosu on the Hybrid, a 2,000-keystroke corpus, noise and spike sweeps, cold start and a scored rubric).

| File | What it does |
|---|---|
| `model.py` | Shared physical model: key travel in mm → signal fraction (linear or convex curve), finger paths, noise, drift, spikes |
| `drivers.py` | Feeds the model into `rc1-emu` (Topre A0.12 or an ikarosu-rc1 image) and `hybrid-emu` (PFU A2.49 or ikarosu), and decodes their USB reports |
| `hybrid_rtos.py` | Extends `hybrid-emu` for an RTOS image (ikarosu): PSP, immediate PendSV/SysTick, SysTick VAL, TIM2 compare, interrupts unmasked when a critical section ends. Outside `hybrid-emu`, which is left as it is |
| `compare.py` | First run: scenarios S0–S5 → one JSON per firmware and curve; `compare.py report` prints the tables |
| `scenarios2.py` | Second run: warm-up, sweeps, the typing corpus, noise and spike sweeps, cold start, tap and scan period |
| `runall.py` | Second run from one command: snapshots the emulators, runs every configuration × curve × job in parallel, writes `results/run2/` |
| `report2.py` | Second run: criteria tables (`results/run2/tables.md`) from the JSON results |
| `report.py` | First run: Markdown tables from the JSON results |
| `static.py` | Actuation and release points of every key, computed from the firmwares' rules (no emulation) |
| `debounce.py` | Shortest press pulse and release dip each firmware reports |
| `results/` | The runs behind the write-ups (2026-12-20); `results/run2/manifest.json` records inputs and emulator state |

Needs the emulators' Python environment (`unicorn`, `capstone`; see [rc1-emu](../rc1-emu/) and
[hybrid-emu](../hybrid-emu/)), and from `rc1-emu` the working-tree files `rc1_matrix.py` (matrix and analog front end)
and `rc1_analog.json` (sensor statistics of our RC1). Firmware images and EEPROM dumps are passed on the command line
and are never committed; only their SHA-256 goes into the manifest.

## Second run (one command)

```sh
v/bin/python runall.py --eeprom eeprom-6k.bin            # all 7 configurations x 2 curves x 5 jobs, about 1.5 h on 10 cores
v/bin/python runall.py report                            # tables again from results/run2/
v/bin/python runall.py --eeprom eeprom-6k.bin --only ikarosu,hhkb --only-jobs corpus --keep
```

Defaults find the sibling checkouts `../ikarosu` (newest `firmware/build/ikarosu-fw-main-*.hfb`, dmk readings in
`docs/data/`) and `../ikarosu-rc1` (newest `firmware/build/ikarosu-rc1-*-c1hj.rfb`, `vendor/C1HJ_verA012.rfb`);
`runall.py --help` lists the overrides. Every job has a fixed seed. Note the names: in the first run `ikarosu` meant
ikarosu-rc1; in the second, `ikarosu` is the Hybrid firmware and `ikarosu-rc1` is the RC1 one.

## First run

```sh
v/bin/python compare.py run --fw a012 --rfb C1HJ_verA012.rfb --curve linear --out results/a012-linear.json
v/bin/python compare.py run --fw a012 --rfb C1HJ_verA012.rfb --apc 2 --out results/a012-apc2.2mm-linear.json
v/bin/python compare.py run --fw ikarosu --rfb ikarosu-rc1-0.3.2-c1hj.rfb --stock-rfb C1HJ_verA012.rfb \
    --out results/ikarosu-linear.json
v/bin/python compare.py run --fw hhkb --hfb HHKB820_FW_JP_A249.hfb --eeprom eeprom-6k.bin \
    --readings ../../../ikarosu/docs/data/2026-11-27-dmk-readings-bottom-out.txt --out results/hhkb-linear.json
python3 compare.py report results/*.json
python3 static.py --eeprom eeprom-6k.bin --readings .../2026-11-27-dmk-readings-bottom-out.txt
v/bin/python debounce.py --fw a012 --rfb C1HJ_verA012.rfb
```
