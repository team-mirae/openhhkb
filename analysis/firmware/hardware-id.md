# Firmware / MCU identification (from the official images)

Derived originally by reading the vendor firmware binaries only (kept out of the repo under `firmware/`,
git-ignored). For the Hybrid, the main parts have since been read off a physical board (below); the Studio
section is still binary-only. Confirm against the physical board before trusting anything for a flash.

## HHKB Professional Hybrid (PD-KB820 / PD-KB800) — `.hfb`

> **Correction (2026-11-26): the main MCU is an STM32L072RBT6 (STM32L0, Cortex-M0+), not STM32F0.**
> The silkscreen on a PD-KB820WS (HHKB Pro Hybrid Type-S JIS, rev A8, board Topre 39-AHJX-0121) reads
> **STM32L072RBT6** (teardown photo, 2026-11-26).
> The same part is used by [aroum/dmk](https://github.com/aroum/dmk) (MIT), an open firmware for the Classic and
> Hybrid that is hardware-verified on the ANSI Hybrid (`keyboards/hhkb/config.h`, `docs/en/*.md`).
>
> Why the old inference was wrong: every piece of evidence below (32-IRQ vector table, RCC at `0x40021000`,
> FLASH interface at `0x40022000`, USB FS at `0x40005C00`) is **equally true of STM32L0**, so none of it
> distinguished F0 from L0. The Unicorn run (`tools/fw-emu/`) stubs all MMIO, so "the F0 init executes" proved
> nothing about the register layout either. The binary did contain L0-only evidence that was missed: re-checked
> 2026-11-26, the A2.49 app image holds literal pool constants for the L0 IOPORT GPIO block
> (`0x50000400`/`0x50000800`/`0x50000C00`/`0x50001C00` = GPIOB/C/D/H; F0 GPIO is at `0x48000000`, which never
> appears), the L0 data EEPROM (`0x08080000`–`0x08081360`, including `0x08080360`) and the L0 system area
> (`0x1FF80040`).

### Confirmed (2026-11-26)

| Property | Value | Source |
|---|---|---|
| Main MCU | **STM32L072RBT6** — Cortex-**M0+**, LQFP64, 128 KB flash, 20 KB RAM, 6 KB data EEPROM at `0x08080000`, crystalless USB FS (HSI48 + CRS) | board silkscreen (photo above); dmk |
| Bluetooth | separate **nRF52832** module. JIS board (MD1): **Kaga FEI EC2832** (FCC ID `2AGNFEC2832`). dmk's docs name Taiyo Yuden **EYSHCNZWZ** (possibly the ANSI boards) | photo; dmk `docs/en/backup-restore.md` |
| Debug / test points | CN6 footprint + pads labelled `GND` / `TX1` / `RX1` on the JIS board. STM32 SWD pads (on the Classic beside CN3: `GND NRST VCC` / `SWCLK SWDIO`) not yet located on the JIS Hybrid | photo; dmk `docs/en/install.md` |
| Flash map | Bank 1 `0x08000000`–`0x0800FFFF` = PFU updater/bootloader (implements the `E1/E2/E3` receiver, talks to the nRF52832 over SPI); Bank 2 `0x08010000`–`0x0801FFFF` = application | dmk; verified on the JIS Hybrid too (PD-KB820WS A8): Bank 1 receives E1–E3, SW6 recovery works |
| Bank 2 boot flag | EEPROM byte `0x08080360` = `0x01` (Hybrid). Factory EC calibration: three tables of 128 × int16 at `0x08081000`, `0x08081100`, `0x08081200`, valid marker `0xAAAA` at `0x08081310`; `0x08081330`/`0x08081338`/`0x08081350` are the boot version, app version and update-request word, not calibration (dmk gave `0x08081000`–`0x080813FF` as one block) | dmk; both addresses appear as literals in the A2.49 image; table layout from a ROM DFU EEPROM dump |
| Recovery | ROM DFU (STM32 system bootloader, `0483:df11`) by shorting the right-hand pads of R6 and R85 while plugging USB (BOOT0 high). Verified on a PD-KB820WS A8: R85 is an empty footprint; RDP level 0, so flash and EEPROM are readable; the ROM bootloader advertises 192 KB but only 128 KB exists | dmk; verified on hardware |
| EC matrix | dual 4051 muxes, ADC on PA1, DIP switches PA3–PA7 + PC4 (SW6), LEDs PA8/PA9 | dmk `keyboards/hhkb/config.h` |

`.hfb` layout (dmk, and re-checked here against both vendor images): see `hfb-checksum.md`.

### Original inference from the binary (2026-11-17) — superseded

Kept for the record. The **Core**, **Family**, **Initial SP → 16 KB part** and **Likely part** rows are wrong
(see the correction above); the remaining rows still hold.

| Property | Value | Source |
|---|---|---|
| Core | ARM Cortex-**M0** | 48-entry vector table = 16 core + **32 IRQs** (exactly the STM32F0 line) |
| Family | **STM32F0** | Cortex-M0 + 32 IRQs is the deciding evidence (F1/F3 are M3, F4 is M4). RCC referenced at `0x40021000` is consistent (F0/F1/F3 share it) |
| Reset vector | `0x080100D5` | image = `.hfb` minus first 2 bytes; vector table at file offset 4 |
| App base | `0x08010000` | upper 64 KB of a 128 KB flash; lower 64 KB = bootloader |
| Initial SP | `0x200024F0` (820), `0x200024E8` (800) | needs ≥ ~10 KB RAM → 16 KB part |
| Likely part | **STM32F070CB or STM32F072CB** | 128 KB flash, 16 KB RAM, USB FS. F072 = crystalless USB |
| Header (first 2 B of .hfb) | `24 41` (820), checksum-like | sent in the `E1` FirmupStart packet, not part of the image |
| Image trailer | `"AHJX01" <ver4>` | model id + version; tool logs `appliableKeyboard: AHJX01`. (Corrected: there is no `\n`; the `0a` that reads as one is the version's first byte, `0a 02 04 09` = A2.49) |

Flash map (inferred): `0x08000000`–`0x0800FFFF` bootloader (64 KB), `0x08010000`–`0x0801FFFF` application (64 KB).
The bootloader implements the `E1/E2/E3` receiver. (Correction 2026-11-26: the app does not jump to it on `0xE0`. It writes EEPROM flags and resets; see `e0-handoff.md`. The keyboard
re-enumerates as the Bank 1 updater, with the same IDs and serial, and again after E3: verified on hardware).
(This flash map and the bootloader role were right; dmk confirms them.)

## HHKB Studio (PD-ID100 / PD-ID120) — `MAIN` container `.bin`

| Property | Value | Source |
|---|---|---|
| Container | `"MAIN"` magic + 16-byte header, then the image at offset `0x10` | see header below |
| Core | Cortex-**M4 class** (not M0) | 104-entry vector table = 16 core + **88 IRQs** |
| Family | likely **STM32F3** | GPIO referenced at `0x48000000` (AHB2, F3/F0/L0) **and** M4 + 88 IRQs + RCC `0x40021000` + USB-FS `0x40005C00` → F3 (M4F) fits; F0/L0 are M0/M0+, excluded by the IRQ count |
| Inner reset | `0x080086C1` | app at ~`0x08008000` (≈32 KB bootloader below) |
| Inner SP | `0x20000800` | low; re-check against the real part's RAM map |
| Update framing | `F7`/`F6` with complement checksums, on `0xFF00/0x01` in **boot mode** | static analysis of the Studio tool |
| Separate firmwares | main MCU, Bluetooth, touchpad | `commandGet{Boot,BT,TP}Version`, `commandFirmupForBTAndTouchPad` |

### `MAIN` 16-byte header (both images)

| Offset | JP (`PD-ID120_B209`) | US (`PD-ID100_B009`) | Guess |
|---|---|---|---|
| 0x00 | `"MAIN"` | `"MAIN"` | magic |
| 0x04 | `0x90000000` | `0x90000000` | fixed (flags / format) |
| 0x08 | `0x2402e7b5` | `0x2402555d` | per-image, high `0x2402` fixed — checksum or signature |
| 0x0c | `0x00016b52` | `0x00016a4e` | per-image, high `0x0001` fixed — length/CRC-like |

So `0x08`/`0x0c` are the per-build varying fields (checksum + length/CRC), the kind the bootloader likely verifies.

Studio next steps: confirm STM32F3 against the board, work out the `0x08`/`0x0c` header fields, and the boot-mode
handshake (`0B 02` → re-enumerate as the `0xFF00/0x01` 64-byte bootloader + the `F7`/`F6` framing), which our
emulator does not do yet. Studio is a separate, larger firmware effort than the Hybrid (M4 vs M0+, and the emulator
needs interface hot-swap to capture its update).

## Open items before any Tier B image can be built or flashed
1. ~~Confirm the exact MCU part from the physical PCB (silkscreen)~~ — **done 2026-11-26: STM32L072RBT6.**
   `firmware-src/target/` is still written for STM32F0 (startup, clock, USB, flash) and must be ported to L0
   before anything is flashed.
2. ~~Derive the `.hfb` header checksum (first 2 bytes)~~ — done (`hfb-checksum.md`): outer CRC at `[0:2]`, inner
   CRC over the STM32 payload at `[2:4]`. The bootloader also checks the nRF section and the Bank 2 metadata.
3. Studio: parse `MAIN` container + boot-mode protocol.
4. Read-back works through ROM DFU via R6/R85 (verified on a JIS Hybrid, see above). SWD is untried. Writing
   flash that way is a different matter: a wrong image can still brick a keyboard.
