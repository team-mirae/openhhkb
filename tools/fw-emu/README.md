# tools/fw-emu/

Emulate the HHKB Hybrid main MCU (**STM32L072RBT6**, STM32L0 / Cortex-M0+) and run its firmware under [Unicorn],
to trace code and analyse routines without hardware.

> **Correction (2026-11-26):** this tool and its notes originally assumed an STM32F0. The board silkscreen reads
> STM32L072RBT6 (`analysis/firmware/hardware-id.md`). The memory map was changed to L072 (20 KB RAM, data EEPROM
> at `0x08080000`, GPIO at `0x50000000`); the run reaches the same point as before.

```
python3 tools/fw-emu/emu.py firmware/HHKB820_FW_JP_A249.hfb [--trace N] [--pc 0xADDR] [--maxinsn N]
```

(Needs `unicorn` + `capstone`, e.g. in a venv: `uv venv v && uv pip install --python v/bin/python unicorn capstone`.)

## What it does / doesn't

- Maps STM32L072 memory (FLASH `0x08000000`, app at `0x08010000`; data EEPROM `0x08080000`, reads as 0; 20 KB RAM
  at `0x20000000`; peripherals `0x40000000` + IOPORT/GPIO `0x50000000`; PPB), loads the `.hfb`'s ARM image, and
  runs from the reset vector.
- Peripheral MMIO is **stubbed** (reads return `0xFFFFFFFF` so active-high "ready" flags pass; writes logged;
  unknown pages auto-mapped). It boots through clock/flash init into the main loop.
- It does **not** model the USB-FS device or the Topre analog sensing, so it cannot become a working keyboard —
  it's for tracing and static-plus-dynamic analysis (e.g. the keymap → HID-report path).

## Notes

- The `.hfb` is a **multi-part container**: outer CRC, inner CRC, the 64 KB STM32 Bank 2 image, then the nRF52832
  Bluetooth update (~282 KB total; layout in `analysis/firmware/hfb-checksum.md`). There is no touchpad on the
  Hybrid (an earlier note here guessed one). The STM32 app's reset vector is `0x080100d5`.
- ~~Running the firmware confirms the main MCU is STM32F0: its real RCC (`0x40021000`) and FLASH (`0x40022000`)
  init execute correctly as F0 code.~~ **Wrong (corrected 2026-11-26).** Peripheral reads are stubbed, so nothing
  can "fail" here, and RCC/FLASH share their base addresses across F0 and L0. Read with the L0 reference manual
  (RM0367), the init actually matches L0: it writes RCC `+0x0C` (L0 CFGR), `+0x2C` (IOPENR), `+0x34`/`+0x38`
  (APB2ENR/APB1ENR), and touches GPIO at `0x50000000` — a sequence that fits the L0 register map, not F0's (F0 has
  no RCC register at `+0x38` and its GPIO is at `0x48000000`).
- The vendor firmware lives in the git-ignored `../../firmware/`.

[Unicorn]: https://www.unicorn-engine.org/
