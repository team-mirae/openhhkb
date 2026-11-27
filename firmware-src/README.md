# openhhkb clean-room firmware (work in progress)

Open firmware for the HHKB Professional Hybrid, written from scratch so it can be distributed. Goal: a recovery
image that installs on a keyboard, reports an old version so the official tool offers an update, and accepts the
vendor `.hfb` as that update — with a default keymap where **A S D F type H H K B** (and Z `/` `\` are preserved so
macOS keyboard tools still work) to show it installed.

**Clean-room:** everything here is written from our own captures and analysis (`analysis/hhkb-hybrid-jis/`,
`analysis/keymap-tools/`, `analysis/firmware/`). No vendor code or firmware bytes are included. Vendor images stay
in the git-ignored `firmware/` directory and are only used as test fixtures.

> **Correction (2026-11-26): wrong target MCU.** The Hybrid's main MCU is an **STM32L072RBT6** (STM32L0,
> Cortex-M0+, 128 KB flash, 20 KB RAM, 6 KB data EEPROM, crystalless USB via HSI48 + CRS), read off a real board —
> not the STM32F0 assumed when `target/` was written. The startup, clock, USB, flash and linker code in `target/`
> is STM32F0 code and is **wrong for the real keyboard; never flash it**. `make fw` now refuses to build unless
> `BUILD_WRONG_MCU=1` is passed (compile check only). The portable protocol core (`src/`) and the host tests are
> unaffected. An L0 port of `target/` is not done. See `analysis/firmware/hardware-id.md`.

## Status

| Piece | State |
|---|---|
| Config protocol core (`src/hhkb_proto.*`) | **done**, host-tested |
| Default keymap (`src/default_keymap.h`, generated) | done (A S D F → H H K B; Z `/` `\` kept) |
| Firmware-update receiver (reassembles an uploaded `.hfb`) | done in the core; self-flash to real flash: TODO |
| Host test suite (`test/`) | done — replays captures, round-trips keymaps, reassembles the vendor image |
| STM32F0 target build (startup, linker, image) | built, but **wrong MCU** (real part is STM32L072) — `make fw` is blocked; L0 port: TODO |
| Core verified on a Cortex-M0 (QEMU) | done — `make qemu` runs the core under `qemu-system-arm` (M0 code also runs on the L072's M0+) |
| STM32F0 USB FS device stack + HID | written + builds; descriptors follow our A2.48-era scan and do **not** match stock A2.49 (verified on hardware: interface 0 country code 15, multimedia descriptor 142 B, endpoints `0x81`/`0x82`/`0x83` IN and `0x04` OUT all at bInterval 1, iInterface 5/6, bmAttributes `0xA0`, 100 mA). **Wrong MCU** (L0 RCC/USB clocking differs) and **NOT hardware-tested** |
| Matrix scanning (so it can type) | not required for recovery — the ASDF→HHKB marker shows in the tool's keymap view without typing |
| `.hfb` header checksum (so the stock bootloader accepts our image) | outer + inner CRC known (`analysis/firmware/hfb-checksum.md`); `pack_hfb.py` does not write the inner CRC yet |
| Studio (different MCU + `MAIN` container + boot-mode) | not started |

## Layout

```
src/hhkb_proto.{h,c}   portable protocol core: no hardware deps, no I/O
src/default_keymap.h   generated built-in keymap
gen/make_default_keymap.py   regenerates it from analysis/hhkb-hybrid-jis/factory-keymap.json
test/hhkb_cli.c        thin CLI over the core for the test harness
test/run_tests.py      host tests (see below)
```

## Build & test

```
make test     # host: build the CLI and run the protocol suite
make fw        # BLOCKED: STM32F0 image, wrong MCU (BUILD_WRONG_MCU=1 to compile-check only)
make qemu      # run the core on a Cortex-M0 under QEMU (microbit), semihosting output
make gen       # regenerate default_keymap.h
```

Toolchain: `arm-none-eabi-gcc` + `qemu-system-arm` (`brew install arm-none-eabi-gcc qemu`). The core is
freestanding (no libc), so it links into the firmware with no runtime.

The suite (`test/run_tests.py`) checks:
1. **structural replay** — every captured tool→device report produces the reply header the real tool accepted;
2. **keymap round-trip** — SetKeymap then GetKeymap;
3. **default marker** — A S D F → H H K B, Z `/` `\` preserved;
4. **firmware receiver** — the real vendor `.hfb` fed as `E1/E2/E3` reassembles byte-exact (skipped if the
   image is not present in `firmware/`).

## Target MCU (from `analysis/firmware/hardware-id.md`)

**STM32L072RBT6** (STM32L0, Cortex-M0+, LQFP64), confirmed 2026-11-26 from the board silkscreen: 128 KB flash
(Bank 1 = PFU updater/bootloader at `0x08000000`, Bank 2 = application at `0x08010000`), 20 KB RAM at
`0x20000000`, 6 KB data EEPROM at `0x08080000` (Bank 2 boot flag at `0x08080360`), USB FS crystalless via
HSI48 + CRS. A separate nRF52832 module handles Bluetooth.

*Superseded (2026-11-17 guess):* STM32F0 (Cortex-M0), best guess STM32F072CB / F070CB, 16 KB RAM. The code in
`target/` was written for that guess.

## Safety

Nothing here has been flashed to a real keyboard. A wrong image is exactly how "recovery firmware" bricks a device,
so the target build will be validated under QEMU and against these captures before any hardware step, and the
`.hfb` header checksum must be understood first. The current `target/` code is for the wrong MCU family (STM32F0)
and must be ported to STM32L072 first. Note also that the stock bootloader checks the `.hfb`'s nRF52832 section
before it marks Bank 2 bootable (`analysis/firmware/hfb-checksum.md`).
