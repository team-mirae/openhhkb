# analysis/

Notes from reverse-engineering each keyboard's USB layout, configuration protocol and firmware. One folder per
keyboard, plus cross-cutting notes. Each note says how it was obtained (passive scan, static reading, emulation,
or a real keyboard) and marks what is still unconfirmed.

Vendor firmware images are never stored here (`*.hfb` and `*.rfb` are git-ignored), and no vendor bytes are
reproduced.

## HHKB (PFU)

| Path | What | Evidence |
|---|---|---|
| [`hhkb-hybrid-jis/`](hhkb-hybrid-jis/) | HHKB Professional Hybrid Type-S JIS (`04fe:0022`): USB scan, report descriptors, factory keymap, captures of the official keymap tool against the virtual keyboard | Real keyboard and virtual keyboard |
| [`hhkb-studio-jis/`](hhkb-studio-jis/) | HHKB Studio JIS (`04fe:0015`): USB scan, report descriptors (QMK-style raw HID) | Passive scan |
| [`firmware/`](firmware/) | Hybrid firmware: the `.hfb` container and its CRC-16, MCU and hardware identification, PFU's Bank 1 updater, the `E0` handoff, special keycodes, the firmware run under emulation, a cross-check with `happy-hacking-gnu` | Static reading, emulation and hardware |
| [`keymap-tools/`](keymap-tools/) | Static analysis of the official HHKB Studio and Professional keymap tools, and the `.hks` file format | Static reading |

## REALFORCE (Topre)

| Path | What | Evidence |
|---|---|---|
| [`realforce-rc1-jis/`](realforce-rc1-jis/) | REALFORCE RC1 JIS (`0853:031a`): read-only USB scan of our unit (2026-12-19), public specs and teardown research, A0.12 `.rfb` analysis, vrc1 (the virtual RC1), what the REALFORCE R3S updater work suggests, REALFORCE CONNECT ONLINE remap and firmware update on the wire | Public sources, static reading and emulation. **No real RC1 has been read yet** |
| [`realforce-x1p-jp-tkl/`](realforce-x1p-jp-tkl/) | REALFORCE X1P JP TKL (`0853:0322`): USB scan, the REALFORCE CONNECT protocol and CRC, live read-only queries of the config map and per-key sensor values | Real keyboard (reads, and one remap that was restored) |
| [`realforce-compact/`](realforce-compact/) | RealForce Compact (`0853:0200`): USB scan. One boot-keyboard interface and no configuration channel | Passive scan |

## Cross-cutting

| Path | What | Evidence |
|---|---|---|
| [`sensing-comparison.md`](sensing-comparison.md) | How HHKB Hybrid A2.49, RC1 A0.12 and ikarosu-rc1 turn the key sensor into press and release: thresholds, hysteresis, baseline learning, sampling and debounce, measured with the same synthetic typing | Emulation, with sensor statistics from our RC1 and the Hybrid's EEPROM and readings |

## What is shared, and what is not

- **HHKB Professional Hybrid and current REALFORCE (X1P, RC1):** the same boot-keyboard and vendor-interface report
  descriptors, request `AA AA <cmd> <param> <len> <data>` and reply `55 55 <cmd> <status> …` on interface 2, the
  same `E0`–`E3` firmware update flow and the same CRC-16 (`hfb_crc16`). Evidence:
  [`realforce-x1p-jp-tkl/README.md`](realforce-x1p-jp-tkl/README.md#key-finding-shared-hid-stack-with-the-hhkb-professional-hybrid),
  [`realforce-x1p-jp-tkl/connect-protocol.md`](realforce-x1p-jp-tkl/connect-protocol.md),
  [`firmware/hfb-checksum.md`](firmware/hfb-checksum.md).
- **What differs:** the command set behind that framing. The Hybrid stores one byte per key per profile and its
  update has an nRF52832 Bluetooth section; REALFORCE uses a memory map of 32-byte ROM and RAM blocks (`C0`–`C3`,
  `C7`, `C8`) with 16-bit key codes, and the RC1's `.rfb` carries no Bluetooth firmware. The RC1 also runs on a
  different MCU (STM32L433, Cortex-M4F) from the Hybrid (STM32L072, Cortex-M0+).
- **HHKB Studio:** shares none of this. Its vendor channel is QMK raw HID (`0xFF60`) with VIA-style commands.

The CLIs follow this split: [`../cli/`](../cli/) has `openhhkb` for the Hybrid's protocol and `openrealforce` for
Topre's memory-map protocol.
