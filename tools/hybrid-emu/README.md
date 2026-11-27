# tools/hybrid-emu/

A full-system emulator of the **HHKB Professional Hybrid Type-S (PD-KB820, JIS)** that runs PFU's own firmware
on a developer-provided **data EEPROM** dump. The keyboard it emulates is *that* keyboard: its keymaps, identity,
settings, DIP state record, calibration and boot flags all come from the dump, and every EEPROM write the firmware
makes is kept, so a session ends with the EEPROM the real keyboard would have.

Nothing vendor-made is bundled. You supply:

| Input | What | Where it comes from |
|---|---|---|
| `--eeprom` | 6 KB data EEPROM (`0x08080000`) | ROM DFU: `dfu-util -a 2 -s 0x08080000:6144 -U eeprom.bin` |
| `--flash` | 128 KB flash: Bank 1 (PFU's boot/updater, `0x08000000`) + Bank 2 (application, `0x08010000`) | ROM DFU dump |
| or `--app` | the official `.hfb` (application only) | PFU's download page |

With `--app` there is no Bank 1: the application starts directly, and E0 restarts the application instead of
handing over to the updater.

This never talks to a real keyboard.

```
uv venv v && uv pip install --python v/bin/python unicorn capstone

v/bin/python hybrid_emu.py --flash flash-128k.bin --eeprom eeprom-6k.bin info
v/bin/python hybrid_emu.py --app ../../firmware/HHKB820_FW_JP_A249.hfb --eeprom eeprom-6k.bin info
v/bin/python hybrid_emu.py --flash … --eeprom … --save out.bin apply keymap.json       # the official apply sequence
v/bin/python hybrid_emu.py --flash … --eeprom … --power-cycles 1 --expect after.bin apply keymap.json
v/bin/python difftest.py   --flash … --eeprom …         # vhhkb's responder rules vs the real firmware
v/bin/python replay.py     --flash … --eeprom … capture-passthrough.jsonl   # real keyboard's replies vs the firmware
```

From Python (`Hybrid` in `hybrid_emu.py`): `boot()`, `request(cmd, chunk, payload, replies=n)`,
`press(pos)` / `release(pos)` / `tap(pos)` (PFU keymap positions, 69 = Esc … 1 = Right), `reports[0x81]` (boot
keyboard reports), `set_dip([…])`, `set_usb_power()`, `power_cycle()`, `eeprom()`, `ee_log` (every EEPROM write
with time and PC).

For the official keymap tool in the VM, `../responder/rules/hhkb-hybrid-jis-emu.py` puts this emulator behind
vhhkb (`HHKB_EMU_FLASH`/`HHKB_EMU_APP`, `HHKB_EMU_EEPROM`, optional `HHKB_EMU_SAVE`; see that file).

## Fidelity (checked on 2026-11-28 with the dumps of a PD-KB820WS A8, A2.49 / B2.26)

- **Byte-exact EEPROM.** Starting from the original dump, the official tool's apply sequence for
  `all-changed.json` plus one power cycle leaves the emulated EEPROM identical, all 6144 bytes, to the dump taken
  from the real keyboard after the same change (`apply … --power-cycles 1 --expect` exits 0).
- **Real keyboard's replies.** Replaying a passthrough capture of another unit: 24 of 30 requests answered
  identically; the other 6 differ only in that unit's data (identity, its keymaps, its sleep setting).
- **USB.** Enumerates as `04fe:0022` with the descriptors, strings, endpoints and country codes of the real
  device. Bank 1 after E0 comes back with country code 0, as on hardware.
- **Keys.** The firmware's own scan reads the modelled ADC; presses become boot-keyboard reports through the dump's
  keymap (Fn layer included).

## What is modelled

| Part | Model |
|---|---|
| Cortex-M0+ | Unicorn (M-class). Exception entry/return, NVIC, SysTick, VTOR, `SYSRESETREQ` are done here. |
| Clock | SYSCLK from RCC (`HSI16` = 16 MHz on both banks); time is emulated, WFI skips to the next event. |
| Flash / EEPROM | EEPROM stores land in memory and are logged; flash page erase (`ERASE`+`PROG`) clears to 0 (the L0 erased state). |
| GPIO | DIP SW1–SW5 = PA3–PA7, SW6 = PC4 (active low); USB VBUS sense = PC13 (low = powered); nRF wake = PB6. |
| Key matrix | Row = the PB line driven low (PB0, PB1, PB2, PB10, PB11 = rows 0–4), column = PB15:12, sense on ADC channel 1. A key at travel *d* reads `T0 + d·1.25·T1` with T0/T1 from `0x08081000`/`0x08081100`. |
| USB FS device | The STM32 USB peripheral (EPnR, ISTR, CNTR, BTABLE, PMA) and a transaction-level host that enumerates and polls the interrupt endpoints. |
| nRF52832 | SPI master on SPI1, enough for an idle module: hello (`01`), ready (`83 01`), status (`40` → `03`), info (`04` → 31 bytes, made up), Bank 1's link flush (`80` → `05`), poll (`02`) on a PB6 wake. |

Not modelled: Bluetooth itself, the nRF's side of a Bluetooth-firmware update (so E2 stops at block 1150, the
first nRF block), battery/power states, flash and erase timing (E1 answers in 0.2 s instead of ~13 s), and the
real analog shape of a Topre key (the travel model is linear).

## Firmware specifics

The firmware is run, not patched; the model only needs a few facts that are tied to A2.49/B2.26 and are documented
in `../../analysis/firmware/hybrid-emulation.md`: the pin map above, the nRF message types, and the address of the
matrix table (`0x0801d9ac`) used by `press()`.
