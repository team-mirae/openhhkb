# Hybrid A2.49 / B2.26 under emulation: what the real firmware does (2026-11-28)

PFU's firmware was run in `tools/hybrid-emu` on the dumps of a PD-KB820WS rev A8 (JIS, A2.49 / B2.26, from
a ROM DFU read, 2026-11-27). Everything below was observed by executing the vendor code; static reading
was used only to find where to look. Nothing was sent to a keyboard. No vendor bytes are reproduced here.

**Validation.** From the original EEPROM, the official apply sequence for `all-changed.json` plus one power cycle
gives an EEPROM identical to the real keyboard's after the same change (6144/6144 bytes). A passthrough capture
of another unit replays with identical replies except for that unit's own data (24/30 requests identical).

## Data EEPROM (`0x08080000`), corrected and extended

| Offset | Content |
|---|---|
| `0x000 + p·0x100` | Keymap of profile p = 0 (HHK), 1 (Mac), 2 (Lite): Standard 128 B, Fn at `+0x80`. **Only three profiles**: `0x300` is the identity block, and `87` for mode 3 (or `0x13`) gets **no reply**. |
| `0x300` | `AAAA`. Set to `FFFF` before the DIP-change keymap reset and back to `AAAA` after it (a "keymaps valid" marker). |
| `0x310` / `0x324` / `0x328` | Type number (20 B) / revision (4 B) / serial (16 B), as reported by `02`. |
| `0x338` / `0x340` | App / boot version at manufacture (here A2.48 / B2.26). `02` reports `0x1338` / `0x1330` instead. |
| `0x350` | `AAAA`: identity valid. |
| `0x360` / `0x370` | Bank 2 boot flag / CRC tag (`DBD4` = CRC-16/MCRF4XX of A2.49; matches the `.hfb` inner CRC and the dumped Bank 2). |
| `0x380`–`0x47F` | **Boot log**: one 16-byte record (`04 00 01 02 03` on this unit) appended **on every power-on**, about 2 s after boot, after the nRF reports in. Not written by keymap commands. This is why the user's dumps gained records (5 → 7 → 13). The block is cleared as a whole by `0x0801aeac`. |
| `0x500 + 4·s` | DIP snapshot, SW2–SW6 in bits 1–5 (SW1 not stored), slot s = 0/1. `07 <x>` writes slot `x ≠ 0` with the current switches; the tool sends `07 <mode>` (`07 01` captured from the real keyboard). At boot the snapshot is compared with the switches: on a mismatch the active profile's keymaps are reset to defaults (both layers), `0x1500` and `0x900`–`0xAFF` are cleared, and the snapshot is rewritten. So **changing DIP switches resets the active profile's keymap**. |
| `0x520` | Sleep setting, minutes (`09`/`08`). |
| `0x1000` | T0 per key (s16, `col·8+row`). Written only by the calibration routine (`0x0801b474`); **not read by the scan**. |
| `0x1100` | T1 per key, copied to RAM at boot. **A key is down when its reading exceeds T1 and up again below T1 − 50**, whatever the rest level (checked by moving the modelled rest level from 50 to 900). This contradicts an earlier static-reading note, "presses at reading > T0+T1". |
| `0x1200` | Calibration valid (1). Part of Bank 1's boot decision. |
| `0x1330` / `0x1338` | Boot / app version reported by `02` (written by Bank 1 / the application). |
| `0x1350` | Update requested: set by E0 **and E4**. |
| `0x1400 + p·0x100` | Shortcut maps (mode `0x10+p`), empty on this unit. |

## Vendor commands, application (A2.49)

Argument checks apply to every command: a wrong chunk or length gets `55 55 <cmd> 01`, except `01` with len ≠ 1,
which gets no reply at all.

| Cmd | Accepted form | Reply / effect |
|---|---|---|
| `01` | chunk 0, len 1 | ok. Chunk ≠ 0: error. Len ≠ 1: **no reply**. |
| `02`, `04`, `05`, `09` | bare | as known. Not bare: error. |
| `03` | bare | **Restores the factory keymaps** (profiles 0–2, both layers) and sleep 30 min, ok. Also in Bank 1. |
| `07` | chunk 0, len 1 | stores the DIP snapshot (above), ok. Otherwise error. |
| `87` | chunk 0, len 2 | three chunks. Mode 3 / `0x13`: **no reply**. Otherwise error. |
| `D0` | bare | **The application starts sending its own flash in 58-byte replies (vector table of `0x08010000` first) and keeps going.** With len 1: no reply. A read-out path over USB without ROM DFU. |
| `E0` | bare | as in `e0-handoff.md`; confirmed. |
| `E4` | bare | ok, sets `0x08081350` = 1, resets. Boot flag untouched, so the **application** comes back. Not bare: error. |
| `E5` | chunk 0, len 8 | ok, and the application enters a second update mode: `E6` is answered `55 55 E6 00 00 02 <count LE16>` (like the updater's `E2`), other commands get `<cmd> 01`. Inferred: the Bluetooth-firmware (nRF) update. Other forms: error. |
| `E1`–`E3`, `E6`, `E7` | | error (outside E5 mode). |
| other | | `55 55 99 01`. |

Bank 1 (B2.26) answered as described in `bank1-updater.md` for every case tried (`01`–`09`, `87`, E1 erase of
512 pages, E2 counting, E2/E3 before E1, E3 with a bad CRC), with `03` handled as in the application.

## Boot and USB

- Bank 1 checks the boot flag, calibration flag and CRC tag, and starts Bank 2.
- The application then **waits for the nRF52832 without a timeout** before it serves USB: the nRF's hello (`01`),
  then `83 01` (ready, ≤ 500 ms), a status query (`40` → `03`) and a 31-byte info read (`04`). Every later
  request to the nRF is a PB6 wake pulse; three unanswered pings (20 ms each) **reset the keyboard**.
- USB attaches (D+ pull-up) about 0.5 s after reset. In emulation the application then detaches and attaches
  again about 1.5 s later and enumerates a second time with the same descriptors (not yet checked on hardware).
- A2.49's multimedia report descriptor is **142 B** (`0x8E`). The 121-B `input1.bin` in
  `analysis/hhkb-hybrid-jis/report-descriptors/` (captured when that unit ran A2.48) equals **Bank 1's**, which
  is 121 B (`0x79`, not `0x77` as `bank1-updater.md` had).
- SYSCLK is HSI16 (16 MHz). TIM21 ticks at ~1 kHz; the scan walks the 128-entry matrix table (`0x0801d9ac`),
  skipping empty cells.

## nRF52832 link (SPI1, STM32 is the slave)

nRF → STM32: a single command byte (`01` hello, `02` poll, `03`, `05`, …) or a two-byte message starting `83`,
`85`, `61` or `93`. STM32 → nRF: packets `00 AA <type> …` sent while the nRF clocks (`E5` hello reply, `40`
status, `04` info request, `10`, `80` link flush in Bank 1 (answered `05`), `08` firmware data).

## The vhhkb check (responder rules vs the real firmware)

`tools/hybrid-emu/difftest.py` sends the same requests to `tools/responder/rules/hhkb-hybrid-jis.py` and the
firmware, from a fresh boot of the dump per stage (86 requests, `--rules` selects another rules file). The rules at
`f9da489`: 55 same, 31 different. Fixed in the rules: argument checks, `01` len ≠ 1, `03`, `07` form, `87` checks
and mode 3, `E4`, `E5`/`E6`. Now 77 same, 9 different:

- **Keymaps.** The rules serve `factory-keymap.json` for every profile; the firmware's factory Mac profile (1)
  differs in the bottom-row modifiers (positions 6–12; which ones depends on SW5) and Fn 36–39 and 69, and the
  Lite profile's Fn layer (2) in position 1. With a
  dump, the stored keymaps differ anyway. Use `rules/hhkb-hybrid-jis-emu.py` to serve the real ones.
- **`D0`**: not modelled (it streams vendor code).

Not visible in replies, but different from the real board: the rules keep no EEPROM (boot log, DIP snapshot, DIP
change reset), use the A2.48 multimedia descriptor, and E3 pads unwritten flash with `FF` where the STM32L0
reads `00` (only matters for images shorter than 64 KB).
