# REALFORCE RC1 (JIS) — public-source research (mostly NOT CONFIRMED)

Research date: 2026-12-10, status updated 2026-12-19. **Only the USB identity comes from our own RC1 so far**: a
passive read-only USB scan on 2026-12-19 (`usb-scan-20261219.md`), which confirmed `0853:031A`, the four-interface
layout and the report descriptors. No vendor query, label reading or teardown of our unit has been done. Everything
else comes from:

- the official A0.12 firmware images, analysed statically (`firmware-analysis.md`);
- Topre's A0.12 application running in an emulator (`../../tools/rc1-emu/`), and vrc1, a virtual RC1 whose replies
  were checked against it (`vrc1.md`);
- REALFORCE CONNECT ONLINE driven against vrc1, including a full firmware update
  (`connect-online-remap-and-flash-20261211.md`);
- live read-only queries of a real X1P, which show the same config map as the RC1 application
  (`../realforce-x1p-jp-tkl/live-reads-20261211.md`).

`openrealforce` (`../../cli/README.md`) is built on this and has only been run against vrc1.

In the tables below, every line is either stated by the cited source (**[S]**) or our own inference (**[I]**).
Treat part numbers and IDs as hypotheses until checked against our board (see "How to confirm"). Sources are listed
in `sources.md`.

Where it fits in openhhkb: the RC1 is a Topre keyboard, and `../realforce-x1p-jp-tkl/` showed that current Topre
firmware shares its USB/HID stack, vendor protocol framing and `.hfb`/`.rfb` CRC with the HHKB Professional Hybrid.
The RC1 looks like the same family on a different MCU (below).

## Files

| File | Contents |
|---|---|
| `README.md` | This summary |
| `firmware-analysis.md` | Static analysis of the official A0.12 `.rfb` images (container, MCU evidence, USB descriptors) |
| `vrc1.md` | The virtual RC1: rules checked against A0.12 in `tools/rc1-emu`, and what is still a model |
| `usb-scan-20261219.md`, `ioreg-usb-tree.txt`, `system-profiler-usb.txt`, `report-descriptors/` | Read-only USB scan of our unit (IORegistry only, nothing sent), 2026-12-19 |
| `connect-online-remap-and-flash-20261211.md` | Topre's CONNECT ONLINE driven headless: a key remap (and restore) on the real X1P, stock and engineered firmware flashed to the virtual RC1 |
| `connect-remap-passthrough-20261219.md` | CONNECT in a VM driving our real RC1 through the passthrough: one RAM-only remap (Fn+F5 → A), confirmed by key press; Eco mode levels in block `0x34` |
| `same-version-reflash-20261220.md` | openrealforce re-flashed A0.12 onto our RC1: Topre's updater stays on `0853:031a`, ROM unchanged |
| `live-reads-20261220.md` | Live key-sensor reads on our RC1 while typing: thresholds, span learning, release lag |
| `prior-art.md` | Open firmware, research and patents on Topre/EC sensing, with licences, for credit |
| `sources.md` | Every source, grouped |
| `specs-and-reviews-notes.md` | Full spec, Fn combinations, CONNECT features, firmware history, review table, layout notes |
| `teardown-and-regulatory-notes.md` | Teardown details, regulatory search log, related-model (R3/R3S/R4) hardware notes |

## Model

| Field | Value | Source |
|---|---|---|
| Product | REALFORCE RC1 compact keyboard, launched 2024-10-18 (black), 2025-02-14 (Super White), 2026-03-16 (Ivory Limited Edition, JIS only) | [S] realforce.co.jp series page; GDM press release |
| JIS SKUs | `C1HJ11` black 45 g, `C1HJ13` black 30 g, `C1HJ21` white 45 g, `C1HJ23` white 30 g, `C1HJ51` / `C1HJ53` ivory 45 g / 30 g | [S] realforce.co.jp series page |
| US SKUs | `C1HK11`, `C1HK13`, `C1HK21`, `C1HK23` | [S] realforce.co.jp series page |
| SKU pattern | `C1H` + `J` (JIS) / `K` (US) + colour digit + weight digit (`1` = 45 g, `3` = 30 g) | [I] from the list above |
| Firmware file prefix | `C1HJ` / `C1HK` (one image per layout, shared across colours and weights) | [S] firmware page lists `C1HJ_verA012.rfb`, `C1HK_verA012.rfb` for C1HJ11/13, C1HK11/13 |
| Keys | JIS 82, US 78 | [S] product page |
| Our unit | JIS; exact SKU, revision and serial to be read from the bottom label | — |

## Published specification

| Field | Value | Source |
|---|---|---|
| Size | 295 × 130 × 39 mm (W × D × H) | [S] Topre via PC Watch launch news 2024-10-11 |
| Weight | 0.6 kg | [S] same |
| Switch | Topre electrostatic capacitive, silent ("静音仕様") on every SKU, rated 100 million presses | [S] same |
| Travel | 4.0 mm | [S] same |
| Weight options | 30 g or 45 g | [S] same |
| Actuation (APC) | 4 presets 0.8 / 1.5 / 2.2 / 3.0 mm; up to 16 user points at 0.1 mm resolution; 4 APC maps (Fn+Q/W/E/R) | [S] REALFORCE CONNECT pages; ITmedia review p3 |
| Key pitch | 19.05 mm | [S] product page |
| Keycaps | PBT, dye-sublimated, stepped (sculptured) profile, Topre stem; shared with earlier Realforce caps | [S] product page; Mynavi teardown |
| Case | Resin. **No steel plate**: switch housings and 2u stabiliser housings are moulded into the top case. Honeycomb back cover | [S] PC Watch news ("板金を使わずキーの機構を樹脂ケースと一体化"); Mynavi and KeebTalk teardowns |
| Stabilisers | Topre-style, purple 2u sliders (reported as unique to RC1) | [S] KeebTalk RC1 and R4 teardown threads |
| Wired | USB 2.0 Type-C receptacle at the rear centre (behind F6/F7); 1.8 m Type-A to Type-C cable, L-shaped | [S] PC Watch news photo captions; PC Watch Hothot; Mynavi |
| Wireless | Bluetooth 5.0, 4 pairing slots + 1 USB | [S] PC Watch news |
| Rollover | Full NKRO over USB on Windows; limited over Bluetooth and on Mac | [S] PC Watch news; product page |
| Polling | 1,000 Hz over USB | [S] PC Watch Hothot only |
| Power | Built-in lithium-ion battery, "about 1 month" per charge (not guaranteed). 720 mAh per ITmedia and KeebTalk. Replaceable on a connector; official replacement service ¥7,700 | [S] PC Watch news; ITmedia p1; KeebTalk; analog-san blog |
| Indicators | One RGB status LED between F12 and Del. No backlight, no Caps Lock LED | [S] Mynavi; ITmedia; product page |
| Power switch | Right side of the case | [S] Mynavi; KeebTalk |
| Feet | Four rubber feet, single-step tilt stand | [S] PC Watch Hothot; Korean reviews |

The earlier claims "295 × 130 × 39 mm, 4.0 mm travel, 45 g, USB-C at the rear centre, 82-key JIS" all check out;
45 g is one of two weights.

## Internal hardware

| Part | Value | Confidence |
|---|---|---|
| Main MCU | **STMicroelectronics STM32L433RCT6** — Cortex-M4F, 80 MHz, 256 KB flash, 64 KB SRAM, LQFP64, USB FS device | [S] Mynavi teardown (photo 02 caption and body text, unit C1HJ13). The firmware independently shows an STM32L43x: 83 IRQ vectors, L4 USB FS at `0x40006800` with its IRQ 67 handler, 64 KB SRAM, flash data above a 128 KB app slot (`firmware-analysis.md`). Not yet read off our board |
| Board split | Separate **control board** (MCU, USB-C, BT module, power switch, battery connector, matrix connector, two unused connectors) mated to a **matrix board**, held by four screws | [S] Mynavi; KeebTalk ("daughterboard … powered by an ARM chip") |
| Bluetooth | Separate shielded module, top-left of the control board. **Maker and part not identified** | [S] Mynavi caption "Bluetoothモジュール". [I] the L433 has no radio, so BLE runs on this module. Unlike the HHKB Hybrid, the `.rfb` carries no BT firmware section. The firmware uses SPI1 and I2C2 and no UART, so the module link is SPI or I2C [I] |
| Capacitive sensing | **Three dedicated ICs** on the matrix board, not identified | [S] Mynavi caption |
| Unknown button | Small button on the left of the matrix board, purpose unknown (KeebTalk guesses reset) | [S] Mynavi; KeebTalk (as a guess) |
| Unused connectors | Two on the control board; the author guesses one is for maintenance | [S] Mynavi, author's guess |
| JIS vs US PCB | Separate PCBs | [S] KeebTalk reply |
| Status LED drive | Firmware software-PWM on GPIOC bits `0x800`, `0x400`, `0x004` (PC11, PC10, PC2) | [S] FaKeFORCE static analysis of `C1HK_verA012.rfb`; pin names are [I] |

**Comparison with the HHKB Hybrid JIS** (`../firmware/hardware-id.md`): HHKB = STM32L072RBT6 (M0+, 128 KB) + Kaga
FEI EC2832 (nRF52832) + dual 4051 muxes into the MCU's ADC. RC1 = STM32L433RCT6 (M4F, 256 KB) + Kaga FEI EC2832
(nRF52832; giteki 005-103090 on the underside label, 2026-12-19) + three dedicated sensing ICs [S]. [I] So the RC1 is not the HHKB analogue-mux design; the per-key "live
status" RAM blocks below (raw sample, min/max, 8 thresholds) fit sensing ICs that report digitised values.

## Regulatory filings

None found. No FCC ID, Topre FCC grantee code, 技適/TELEC number, KC or CE declaration for the RC1 (or the R3)
turned up in web searches; fccid.io was not reachable from our research environment, so that one was not queried
directly. [I] A US unit's label may say "Contains FCC ID: …" for a pre-certified BT module, which would identify it.
**No internal photos are available from filings.**

## USB

| Field | Value | Source |
|---|---|---|
| VID | `0x0853` (Topre) | [S] all sources |
| PID | **JIS `0x031A`, US `0x031B`**, chosen at run time by one shared firmware. Public sightings: `031A` on a C1HJ11, `031B` on another RC1 | Firmware table pairs `031A` with HID country 15 (Japan) and `031B` with country 0 [I, `firmware-analysis.md`]; [S] andrewzah.com; [S] ganondorofu/realforce-rc1-led |
| PID range | `0x0300`–`0x0330` = "R3-generation" memory-map protocol | [S] st0nie/toprelinux `devices.py` (X1P is `0x0322`, here) |
| Config channel | Interface 2 (`MI_02` on Windows), vendor page `0xFF00`, 64-byte in/out | [S] realforce-rc1-led; FaKeFORCE. Same as X1P/HHKB Hybrid If2 here |
| Bluetooth session | Same frames with report ID `0x12` instead of `0x00` | [S] FaKeFORCE `PROTOCOL.md` |

The four HID report descriptors in the firmware are **byte-identical to the X1P's** (`../realforce-x1p-jp-tkl/`):
If0 boot keyboard, If1 NKRO + consumer, If2 vendor `0xFF00` 64 B, If3 mouse + vendor `0xFFC1`. A one-interface
keyboard configuration also exists, which [I] is the manual's "simple mode". **Confirmed on our unit
2026-12-19** (`usb-scan-20261219.md`): `0853:031A`, product string `REALFORCE C1H`, bcdDevice `0x0001`, no serial,
Full Speed (EP0 8 B), 500 mA, country 15 on every interface, and all four descriptors byte-identical to the X1P's.
The simple-mode config was not captured.

## Vendor protocol (from third-party work)

Same framing as `../realforce-x1p-jp-tkl/connect-protocol.md`: request `00 AA AA <cmd> <flag> <len> <data…>`,
reply `55 55 <cmd> <status> …`, 65-byte reports. RC1-specific findings from public projects:

| Item | Detail | Source |
|---|---|---|
| Memory map | ROM 192 × 32-byte blocks (persisted), RAM 161 × 32-byte blocks (live); `C0` request, `C1`/`C2` ROM read/write, `C3`/`C4` RAM read/write | [S] FaKeFORCE `PROTOCOL.md`, matching toprelinux `r3.py` |
| Keymaps | 4 surfaces (A–D), each normal + Fn layer, one big-endian HID usage word per key, 128 key slots. C/D at ROM 146–177 ("3rd-gen APC" models) | [S] FaKeFORCE |
| Capabilities | RAM 157 byte 0 bitmap (eco custom, shortcuts, APC user curves, 3rd-gen APC, 16-slot shortcuts, …) | [S] FaKeFORCE; realforce-rc1-led reads it |
| Live key depth | RAM blocks 0–127: per-key raw sample, min, max, 8 thresholds (big-endian u16) | [S] FaKeFORCE, flagged there as a strong hypothesis |
| Battery / slots | RAM 158 active slot, 159 battery, 160 last slot | [S] FaKeFORCE |
| Status LED | Undocumented command `0xA1`, data `[0, mask(b0 blue, b1 green, b2 red), level, 0×6, duration BE16]`, RAM-only | [S] realforce-rc1-led, tested on an RC1 |
| Commit | `C0 01` copies RAM to ROM (flash write) | [S] FaKeFORCE |

This is the same command set CONNECT used against our X1P. `tools/responder` now has an RC1 profile and rules
(`realforce-rc1-jis`, vrc1), checked against Topre's A0.12 application in an emulator (`vrc1.md`);
`tools/passthrough` and `tools/connect-online` in proxy mode should work for a real RC1 with that profile [I], but
neither has been run against one. The `.rfb` CRC is verified to be ours, and CONNECT ONLINE ran its full `E0`–`E3`
update against vrc1 (`connect-online-remap-and-flash-20261211.md`). What Topre's RC1 bootloader does after `E0` is
still unknown.

## Firmware

| Item | Detail | Source |
|---|---|---|
| Releases | A0.11 (2024-12-19): Fn-layer defaults for modifiers, input stability. **A0.12 (2025-02-14)**: CONNECT 3.3.2 support, battery accuracy. Latest as of 2026-12-10 | [S] realforce.co.jp firmware pages |
| Files | `C1HJ_verA012.rfb`, `C1HK_verA012.rfb`, applied through REALFORCE CONNECT | [S] realforce.co.jp firmware page |
| Container | 131,104 B: outer CRC + inner CRC (both our `hfb_crc16`, verified), 128 KB unencrypted app image linked at `0x08010000`, then `"FMT2"`, model tag `C1HJ####`/`C1HK####` and version `0a 00 01 02` | Verified here, `firmware-analysis.md` |
| JIS vs US | Identical application; the files differ only in the model tag letter and the outer CRC | Verified here |
| Bluetooth firmware | Not in the file: no BT section, unlike the HHKB Hybrid `.hfb` | Verified here; [I] BT module firmware is not field-updated by CONNECT |
| Flash map | `0x08000000` updater (64 KB, not in file), `0x08010000` app (128 KB), `0x08030000`+ settings pages | [I] from literals, `firmware-analysis.md` |

## Custom firmware outlook

[I] Nothing public exists: no QMK/ZMK/dmk port for the RC1 or any Bluetooth Realforce was found. The HHKB route
(`ikarosu`) does not transfer directly: different MCU (M4F, 256 KB), different sensing front end (three unknown
ICs instead of 4051 muxes), unknown BT module and host link. What does transfer: the CONNECT/`.rfb` update path and
CRC (container verified), and STM32 ROM DFU as a recovery idea (TopreRT reports ROM DFU recovery on the wired R3S; the
L433 has the ST system bootloader, but BOOT0 access on the RC1 board is unknown).

Note that Fn is already movable without custom firmware: Topre says REALFORCE CONNECT can reassign "all keys
including the Fn key" [S, PC Watch news], reviewers moved Fn to Caps Lock [S, ITmedia p4 and others], but Fn
cannot be placed on the Fn layer itself [S, Topre R3 remap page].

## How to confirm (in order of risk)

1. **Read the bottom label** (SKU, revision, serial) and photograph it.
2. ~~**Read-only USB scan**~~ Done 2026-12-19 (`usb-scan-20261219.md`). Was: exactly as for the X1P: `ioreg -w0 -l -r -n '<product>@<locationID>'`,
   `system_profiler SPUSBHostDataType`, save report descriptors to `report-descriptors/`. Check Karabiner first
   (`CLAUDE.md`). Settles PID, bcdDevice, interface layout.
3. ~~Static firmware analysis~~ Done 2026-12-10 (`firmware-analysis.md`). Next: disassemble the vendor command
   dispatcher and the SPI1/I2C2 drivers to identify the BT module and sensing ICs from their register traffic.
4. **Read-only queries** with `tools/realforce-read` (`02`, `C1`, `C3` only), as done for the X1P on 2026-12-11.
   Settles ROM block `0xBF` (the firmware CRC vrc1 had to assume) and RAM 157, and gives the stock keymap per slot,
   a start on charting which slot is which key.
5. **Passthrough capture** with CONNECT (writes and `E0`–`E3` blocked), as done for the X1P: `tools/passthrough`,
   or `tools/connect-online` in proxy mode. Confirms everything vrc1 emulates without touching the firmware.
6. ~~`openrealforce` against the real RC1~~ Done 2026-12-20, including a same-version `firmware-flash` of A0.12
   (`same-version-reflash-20261220.md`).
7. **Teardown**: read the BT module can marking, the three sensing ICs, and look for SWD / BOOT0 pads.
