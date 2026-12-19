# sensing-compare

Drives the key sensing of three stock or custom firmwares, each in its emulator, with the same synthetic human typing,
and measures what reaches USB. It never talks to a real keyboard. Write-up: [analysis/sensing-comparison.md](../../analysis/sensing-comparison.md).

| File | What it does |
|---|---|
| `model.py` | Shared physical model: key travel in mm → signal fraction (linear or convex curve), finger paths, noise, drift, spikes |
| `drivers.py` | Feeds the model into `rc1-emu` (Topre A0.12 or an ikarosu-rc1 image) and `hybrid-emu` (PFU A2.49), and decodes their USB reports |
| `compare.py` | Scenarios S0–S5 → one JSON per firmware and curve; `compare.py report` prints the tables |
| `report.py` | Markdown tables from the JSON results |
| `static.py` | Actuation and release points of every key, computed from the firmwares' rules (no emulation) |
| `debounce.py` | Shortest press pulse and release dip each firmware reports |
| `results/` | The runs behind the write-up (2026-12-20) |

Needs the emulators' Python environment (`unicorn`, `capstone`; see [rc1-emu](../rc1-emu/) and
[hybrid-emu](../hybrid-emu/)), and from `rc1-emu` the working-tree files `rc1_matrix.py` (matrix and analog front end)
and `rc1_analog.json` (sensor statistics of our RC1). Firmware images and EEPROM dumps are passed on the command line
and are never committed. A run of all scenarios takes about 2 minutes for the HHKB and about 10 for an RC1 image.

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
