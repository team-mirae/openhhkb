# HHKB Hybrid internal hardware — research (NOT CONFIRMED)

> **Correction (2026-11-26): partly superseded by a physical teardown.** A PD-KB820WS (HHKB Pro Hybrid Type-S JIS,
> rev A8, board Topre 39-AHJX-0121) was opened and the silkscreens read:
>
> - **Main MCU: STM32L072RBT6** (STM32L0, Cortex-**M0+**, LQFP64, 128 KB flash, 20 KB RAM, 6 KB data EEPROM,
>   crystalless USB via HSI48 + CRS) — **not STM32F0**. The F0/F072/F070 guess below was wrong.
> - **Bluetooth module MD1: Kaga FEI EC2832** (FCC ID `2AGNFEC2832`), nRF52832-based — **not** the Taiyo Yuden
>   EYSHCN guessed below. (The open firmware [aroum/dmk](https://github.com/aroum/dmk) names a Taiyo Yuden EYSHCNZWZ,
>   possibly for the ANSI boards; both are nRF52832 modules.) The separate-radio-MCU picture holds.
> - CN6 footprint + pads labelled `GND` / `TX1` / `RX1`.
>
> Photo: teardown close-up of the MCU, 2026-11-26.
> Current summary: `hardware-id.md`. The original 2026-11-17 notes follow unchanged except for inline
> "superseded" markers.
>
> *Original status (2026-11-17):* **UNCONFIRMED.** None of this has been checked against the physical board. It
> combines our own firmware-binary analysis (strong, but still inferred) with web research (FCC filings, community
> RE). Treat every part number as a hypothesis until someone opens a Hybrid and reads the silkscreen, or an official
> FCC internal-photo exhibit confirms it.

## Main MCU — likely STM32F0 (Cortex-M0), ~STM32F072CB / F070CB — **superseded: STM32L072RBT6**

> **Correction (2026-11-26):** the board reads STM32L072RBT6. The 32-IRQ vector table, RCC at `0x40021000` and FLASH
> at `0x40022000` are equally true of STM32L0, so they never separated F0 from L0. The binary also references the L0
> GPIO block at `0x5000xxxx` and the data EEPROM at `0x0808xxxx`, which F0 does not have (see `hardware-id.md`).

Inferred from the firmware binary (`HHKB820_FW_JP_A249.hfb`); see `hardware-id.md` for the raw evidence.

- Cortex-M0, **48-entry vector table = 16 core + 32 IRQs** (the 32-IRQ count is the STM32F0 signature; F1 is M3, F3/F4 more).
- STM32 memory map: flash at `0x08000000`, **application at `0x08010000`**, RCC referenced at `0x40021000`
  (an nRF would map flash at `0x00000000`).
- 128 KB flash (64 KB bootloader + 64 KB app), ≥16 KB RAM, USB FS → **STM32F072CB** (crystalless USB via HSI48) or
  **STM32F070CB** (needs an external crystal). Not distinguishable from the binary alone.
- Role: Topre capacitive sensing (ADC), USB, keymap, firmware update.
- Caveat: a third-party research note guessed "STM32F1-class"; the 32-IRQ table from the actual binary argues against
  that (M0, not M3). Still unconfirmed either way.

## Bluetooth — possibly Taiyo Yuden EYSHCN module (Nordic nRF52832) — **superseded: Kaga FEI EC2832 on the JIS board**

> **Correction (2026-11-26):** the JIS board's module MD1 is a Kaga FEI EC2832 (FCC ID `2AGNFEC2832`), also
> nRF52832-based. The `RYYEYSHCN` lead below came from a retailer listing; dmk's docs also name Taiyo Yuden
> EYSHCNZWZ, which may be what the ANSI boards use. Not confirmed for ANSI here.

Inferred from an FCC-ID lead, **weaker** than the MCU evidence.

- A retailer listing gives the Hybrid Type-S radio FCC ID as **RYYEYSHCN** = Taiyo Yuden **EYSHCN** "Bluetooth Smart /
  ANT" module. I could not verify this against an official PFU FCC grant.
- The EYSHCN series (e.g. EYSHCNZXZ) is built on the **Nordic nRF52832** — Cortex-M4F, BLE 4.2 + ANT, 512 KB flash,
  64 KB RAM.
- Implication (if true): BLE runs on a **separate radio co-processor**, not the main STM32. Consistent with the vendor
  tool exposing separate BT-firmware commands (seen in the Studio tool's `commandGetBTVersion`).
- Unconfirmed: that the Hybrid actually uses this module, and the exact EYSHCN variant / nRF part.

## Firmware / flash architecture (inferred)

- **Dual-bank with bootloader recovery**: app at `0x08010000` + a backup bank. The Classic RE
  (`m1sk9/HHKB-reverse-engineering`) documents `UPDATEBOOT_*` commands (`0xE4`–`0xE7`) that rewrite the backup bank;
  whether the Hybrid shares this is unconfirmed. *Settled for the Hybrid:* the chip has 128 KB of flash (a ROM DFU
  dump finds nothing at `0x08020000`), all of it Bank 1 (PFU's updater) and Bank 2 (the application), so there is
  no backup copy of the application. In A2.49, `E4` sets the update-request word and resets back into the
  application, and `E5`/`E6` are a second update mode, not a bank rewrite (`hybrid-emulation.md`).
- `.hfb` container: 2-byte **CRC-16** header (reflected, poly `0x8408`, over `file[2:]`) — this part **is** verified
  (`hfb-checksum.md`). Plain unencrypted ARM image; `AHJX01` model-ID + version footer.
- *Update 2026-11-26 (from dmk, hardware-verified on the ANSI Hybrid, and since then on the JIS Hybrid: Bank 1 receives E1–E3, SW6 recovery works):* Bank 1 `0x08000000`–`0x0800FFFF`
  is the PFU updater/bootloader, Bank 2 `0x08010000`–`0x0801FFFF` the application; the Bank 2 boot flag is EEPROM
  byte `0x08080360` = `0x01`; factory EC calibration lives at `0x08081000`–`0x080812FF` (three per-key tables),
  marked valid by `0xAAAA` at `0x08081310` (dmk gave `0x08081000`–`0x080813FF`; the words above `0x08081310` are
  versions and the update-request word). The `UPDATEBOOT_*` backup-bank question is settled above.

## Update: emulation + multi-part container

- ~~**Emulation confirms STM32F0 (family).**~~ **Superseded (2026-11-26):** the emulator stubs every peripheral
  read with `0xFFFFFFFF`, so F0-style init "executing" proves only that no fault occurred, not the register layout;
  RCC/FLASH sit at the same addresses on L0. The part is STM32L072RBT6. Original text:
  `tools/fw-emu/emu.py` runs the firmware's Cortex-M0 image under Unicorn; its clock/flash init executes correctly
  against STM32F0 RCC (`0x40021000`) and FLASH (`0x40022000`) and boots into the main loop. So the main-MCU *family* (STM32F0) is now confirmed by running the code; the exact part
  (F070 vs F072, flash/RAM size) is still unconfirmed.
- **The `.hfb` is a multi-part container (~282 KB).** *(Confirmed 2026-11-26 — STM32 Bank 2 image + nRF52832
  update; there is **no touchpad** on the Hybrid, so the "likely the touchpad" part was wrong. Layout in
  `hfb-checksum.md`.)* That is far larger than a 64 KB app or a 128 KB F0 flash, so
  the file bundles several firmwares — the main STM32F0 app (first chunk, reset `0x080100d5`) plus, almost
  certainly, the nRF52832 Bluetooth firmware and likely the touchpad. This corroborates the separate-BT-MCU theory
  and the Studio tool's separate BT/TP firmware commands.

## How to confirm

1. Open a Hybrid; read the two main chip silkscreens (main MCU + radio module).
2. Find the Hybrid's own FCC internal-photo exhibit. The **Studio's** are public (`fccid.io/FPJPD-ID100`); the Hybrid's
   were not located.
3. ~~On the board: confirm F072 vs F070 by presence/absence of an external USB crystal; confirm the radio part directly.~~
   Done 2026-11-26 (JIS board): STM32L072RBT6 + Kaga FEI EC2832. Still open: the ANSI board's radio module, and
   the STM32 SWD pads on the JIS Hybrid.

## Sources

- Our firmware analysis: `analysis/firmware/hardware-id.md`, `hfb-checksum.md`.
- Teardown photo (JIS Hybrid, 2026-11-26): close-up of the MCU marking.
- `github.com/aroum/dmk` (MIT): `keyboards/hhkb/config.h`, `keyboards/hhkb/docs/en/*.md`,
  `tools/hhkb/patch_hybrid_hfb.py`.
- FCC ID 2AGNFEC2832 (Kaga FEI EC2832 module).
- Taiyo Yuden EYSHCN datasheet (EYSHCNZXZ → nRF52832).
- FCC ID RYYEYSHCN (Taiyo Yuden EYSHCN module).
- `github.com/m1sk9/HHKB-reverse-engineering` (Classic PD-KB401 protocol/bank notes).
- HHKB Studio FCC internal photos: `fccid.io/FPJPD-ID100`.
