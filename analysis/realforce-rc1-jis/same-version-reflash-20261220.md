# RC1: same-version firmware re-flash with openrealforce (2026-12-20)

Phase 3 of the plan: openrealforce's `firmware-flash` re-flashed A0.12, the version the RC1 already ran, onto our
REALFORCE RC1 (JIS, `C1HJ53`). This came after the X1P rehearsal (`../realforce-x1p-jp-tkl/same-version-reflash-20261220.md`).
The RC1 has a built-in battery, so unplugging it would not have restarted a stalled update.

## Before

- `firmware-info`: model `C1HJ53`, application A0.12, raw info `4331484a353313030a000102`.
- Two read-only dumps of every ROM (`C1`, 192 blocks) and RAM (`C3`, 161 blocks) block, about a minute apart, kept
  in `firmware/` (git-ignored). The second dump showed which RAM blocks change by themselves.
- Image: `C1HJ_verA012.rfb` from Topre. 131,104 bytes, outer CRC `0x0429`, application CRC `0xe7da`. Both match
  CONNECT's `calcCRC`, and the application CRC matches the keyboard's.
- Dry run (no `--confirm`): image validated against the connected model, nothing sent.
- The VM running REALFORCE CONNECT was shut down, and the YubiKey was unplugged. The RC1 was alone on the Mac mini's
  front ports (an internal USB 2.0 hub). The Mac was kept awake with `caffeinate`.

## Flash

`openrealforce firmware-flash --device 0853:031a --input C1HJ_verA012.rfb --confirm`:

1. `E0` accepted; the keyboard dropped off the bus.
2. Topre's updater enumerated as `0853:031a`, the same VID/PID as the application. The X1P's updater did the same.
3. `E1` accepted, `E2` sent the stream in 57-byte blocks (0–100%), then `E3`.
4. The keyboard restarted into the application: `C1HJ53` A0.12.

## After

- `firmware-info`: identical to before.
- The `0x02` reply and all 192 ROM blocks are byte-identical to the pre-flash dump, so the keymap and settings
  survived.
- 84 of 161 RAM blocks differ. These hold live data that also changes between two dumps with no flash.
- The user checked the keyboard over USB: typing, the Fn layer and the status LED work.
- Bluetooth also works: paired to slot 1 (Fn+P, Fn+1), macOS lists it as `RC1_1`, a BLE HID keyboard with the same
  VID/PID as over USB (`0853:031a`) and 100% battery. The RC1 has no backlight
  or RGB lighting, only the one status LED (as in `README.md`).

## What this settles

- CONNECT's `E0`–`E3` framing, as implemented in `cli/src/realforce/firmware.rs`, works against Topre's real
  bootloader on the RC1, as it did on the X1P.
- The RC1 JIS updater keeps the application's PID (`0x031a`). The US model (`0x031b`) is untested.
- We still have not read the bootloader's code, and no update has been captured byte-for-byte through the passthrough.
  A flash that stalls on the RC1 still has no known recovery.
