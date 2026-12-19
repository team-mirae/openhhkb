# RC1 firmware A0.12 — static analysis of the official images

Date: 2026-12-10. Files: `C1HJ_verA012.rfb` (JIS) and `C1HK_verA012.rfb` (US), from Topre's public A0.12 page
(https://www.realforce.co.jp/en/support/download/firmware/keyboard_win/RC1/A012/). The images are vendor firmware and
are **not committed** (`*.rfb` is git-ignored). Method: read-only byte inspection with small Python scripts; nothing
was run, emulated or sent to a keyboard.

| File | Size | SHA-256 |
|---|---|---|
| `C1HJ_verA012.rfb` | 131,104 B (`0x20020`) | `c959500a3523ed0dac42172104a1b0b749450c5623f5771c2feec2356ba78028` |
| `C1HK_verA012.rfb` | 131,104 B (`0x20020`) | `9ebcb12922d969230d7b461b1634dd907a6889472ab80e132c7bffe81a9fc2b1` |

## Container: same scheme as the HHKB Hybrid `.hfb`

| Offset | Size | Content | JIS / US |
|---|---|---|---|
| `0x00000` | 2 | **outer CRC** over `[0x0002:]`, our `hfb_crc16` (CRC-16, reflected `0x8408`, init `0xFFFF`), LE | `0x0429` / `0x0184` ✓ |
| `0x00002` | 2 | **inner CRC** over the app image `[0x0004:0x20004]`, same algorithm | `0xE7DA` / `0xE7DA` ✓ |
| `0x00004` | 131,072 | Application image, linked at `0x08010000`, padded with `0xFF` (last non-`FF` byte at image offset `0x184EF`, ~97 KB used) | |
| `0x20004` | 4 | `"FMT2"` | |
| `0x20008` | 8 | `FF` × 8 | |
| `0x20010` | 8 | model tag `"C1HJ####"` / `"C1HK####"` | |
| `0x20018` | 4 | version `0a 00 01 02` = A0.12 (same encoding as the HHKB footer, where `0a 02 04 09` = A2.49) | |
| `0x2001C` | 4 | `FF` × 4 | |

Both CRCs verified with our algorithm (see `../firmware/hfb-checksum.md`). Differences from the HHKB `.hfb`: the app
image is 128 KB instead of 64 KB, a `"FMT2"` footer sits after the image instead of the model/version living inside
it, and **there is no Bluetooth-module section**: the file holds only the STM32 application. [I] So the RC1's BT
module firmware is not updated through this file, unlike the HHKB Hybrid's nRF52832.

## JIS and US are one firmware

The two files differ in exactly **3 bytes**: the outer CRC (2 bytes) and the model tag letter (`J`/`K`). The
application image and inner CRC are identical. [I] The layout is therefore picked at run time, most likely from the
board (JIS and US use separate PCBs per KeebTalk), and the tag exists only for CONNECT's model check.

## MCU: STM32L43x, matching the teardown's STM32L433RCT6

Evidence from the image (the teardown part number is the only source for the exact part):

| Evidence | Value | Reading |
|---|---|---|
| Vector table | 99 entries = 16 core + **83 IRQs**, ends at image offset `0x18C` | Matches the STM32L43x vector count (last IRQ 82 = CRS). STM32L0 has 32, STM32F0 32 |
| Empty (zero) IRQ slots | 29, 30, 42–48, 50, 52, 53, 61–63, 75, 79 | [I] Consistent with the slots the STM32L4 map reserves for peripherals the L43x lacks (TIM3/4, TIM8, ADC3, FMC, TIM5, UART4/5, …) |
| Installed IRQ handlers | 23 (EXTI9_5), 54 (TIM6), 55 (TIM7), **67 (USB FS)**; all others share one default handler | IRQ names from the STM32L4 map; [I] |
| Initial SP | `0x20010000` | Top of 64 KB contiguous SRAM (SRAM1 48 KB + SRAM2 16 KB), as on the L433 |
| USB peripheral | literals at `0x40006800` (L4 USB FS device); none at `0x40005C00` (F0/F3/L0 USB) | L4 family |
| SRAM2 alias | literal `0x10000000` | L4 SRAM2 address |
| Unique ID | literals `0x1FFF7590`/`94`/`98` | STM32L4 96-bit UID address |
| GPIO | `0x48000400` (GPIOB), `0x48000800` (GPIOC); no L0 IOPORT `0x5000xxxx` GPIO | L4/F3 layout, not L0 |

Other peripheral bases referenced: RCC, FLASH, PWR, EXTI, SYSCFG, COMP, ADC (`0x50040000`), DMA1, TIM1/2/6/15/16,
**SPI1** and **I2C2**. **No USART, LPUART, SPI2/3, I2C1/3 or TSC base appears.** [I] The links to the Bluetooth
module and to the three capacitive-sensing ICs therefore run over SPI1 and/or I2C2 (FaKeFORCE also found an I2C
HAL handle), not a UART. The STM32's own touch-sensing controller is not used.

## Flash map (inferred)

| Range | Content | Evidence |
|---|---|---|
| `0x08000000`–`0x0800FFFF` | Topre updater/bootloader (64 KB), not in the file | app linked at `0x08010000`; the app references `0x08000000` and a Thumb address `0x08004003` there |
| `0x08010000`–`0x0802FFFF` | Application (128 KB slot) | `.rfb` image |
| `0x08030000`–`0x0803FFFF` | Settings storage in flash (the L4 has no data EEPROM) | literals `0x08030000`, `0x08030800`, `0x08031000`, `0x08032000` (2 KB L4 page steps), `0x08039000` |

[I] 256 KB total matches the STM32L433**RC** (C = 256 KB) in the teardown.

## USB descriptors (from the image)

The HID report descriptors are **byte-identical to the REALFORCE X1P's** captured in `../realforce-x1p-jp-tkl/`:
all four `inputN.bin` files are found verbatim (If0 boot keyboard at `0x182D8`, If1 NKRO + consumer at `0x1831C`,
If2 vendor `0xFF00` 64 B at `0x18388`, If3 mouse + vendor `0xFFC1` at `0x183AC`). So the RC1 runs the same Topre
HID stack as the X1P and, by our earlier comparison, the HHKB Professional Hybrid.

Configurations present:

| Config | Size | Interfaces | Reading |
|---|---|---|---|
| Normal | 116 B, 4 interfaces | If0 boot keyboard (EP `0x81`, 8 B, 1 ms); If1 HID (EP `0x82`, 32 B); If2 vendor HID (EP `0x83` IN / `0x04` OUT, 64 B); If3 boot mouse (EP `0x85`, 8 B) | Same layout as the X1P |
| Single keyboard | 34 B, 1 interface | boot keyboard only, `bMaxPower` 200 mA | [I] the manual's "simple mode" (no app support, no NKRO, no media keys) |
| Single mouse | 34 B, 1 interface | boot mouse, 3 buttons + X/Y/wheel + a vendor feature report, 100 mA | Purpose unknown |

Device descriptor template: VID `0x0853`, PID `0x0318`, bcdDevice `0x0200`, EP0 8 B, strings 1/2/3. A second
template has PID `0x0000`, bcdDevice `0x0001`, no serial (purpose unknown). A small table then patches the IDs:

| VID | PID | Next field | Reading |
|---|---|---|---|
| `0853` | **`031A`** | `0x0F` | [I] `0x0F` = HID country code 15 (Japan) → **JIS** |
| `0853` | **`031B`** | `0x00` | [I] country 0 → **US** |

Both entries are followed by `0xFA` ([I] `bMaxPower` 500 mA, as the X1P enumerates). This resolves the conflict in
public sources: `031A` was reported on a JIS C1HJ11 and `031B` on another RC1, so **[I] JIS = `0853:031A`,
US = `0853:031B`**, selected at run time. Our own USB scan confirmed `031A` with country 15 on a JIS unit
(2026-12-19, `usb-scan-20261219.md`). It also showed bcdDevice `0x0001` and no serial, as in the second template.

## Not done

- No disassembly beyond the vector table, literals and descriptors. FaKeFORCE has traced the LED code in the US
  image (`LED_TRACE.md`); our A0.12 hashes let anyone check they are reading the same file.
- The updater (`0x08000000`) is not in the file, so the `E0`–`E3` receiver and any ROM-DFU entry are unknown.
  Running A0.12 in `tools/rc1-emu` shows the application has no receiver and stalls while E0's flag is set
  (`vrc1.md`), so the receiver is in that missing bootloader.
- The BT module and its firmware remain unidentified.
