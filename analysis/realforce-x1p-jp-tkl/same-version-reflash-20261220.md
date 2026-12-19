# X1P: same-version firmware re-flash with openrealforce (2026-12-20)

A rehearsal for the RC1 (Phase 2 of the plan): openrealforce's `firmware-flash` re-flashed the X1P's own firmware
version onto a real REALFORCE X1P JP TKL, which has a USB-only power supply (no battery), so it can be recovered by
unplugging it.

## Before

- `firmware-info`: model `X1PC11`, application A1.13, app CRC (ROM 191) `0x806a`, raw info `58315043313110000a010103`.
- Read-only dump of every ROM (`C1`, 192 blocks) and RAM (`C3`, 161 blocks) block, kept in `firmware/` (git-ignored).
- Image: `X1P_verA113.rfb`, from the path in REALFORCE CONNECT's `config.json`. 1,703,968 bytes, outer CRC `0x61b1`,
  application CRC `0x806a`. Both match what CONNECT's `calcCRC` computes, and the application CRC matches the
  keyboard's ROM block 191.
- Dry run (no `--confirm`): image validated against the connected model, nothing sent.

## Flash

`openrealforce firmware-flash --device 0853:0322 --input X1P_verA113.rfb --confirm`, with the X1P on a USB 2.0 hub
and the Mac kept awake (`caffeinate`):

1. `E0` accepted; the keyboard dropped off the bus.
2. Topre's updater enumerated as `REALFORCE X1P` `0853:0322`, the same VID/PID as the application.
3. `E1` (size + CRC of `file[2:]`) accepted, `E2` sent the stream in 57-byte blocks (0–100%), then `E3`.
4. The keyboard restarted into the application: `X1PC11` A1.13.

## After

- `firmware-info`: identical to before (model, version, app CRC `0x806a`, raw info).
- The `0x02` reply and all 192 ROM blocks are byte-identical to the pre-flash dump, so the keymap and settings
  survived.
- 100 of 161 RAM blocks differ. These hold live data (per-key sensor/calibration readings that change between reads,
  and counters that restart with the keyboard), not settings.
- The user checked the keyboard: typing, Fn layer and lighting work.

## What this settles

- CONNECT's `E0`–`E3` framing, as implemented in `cli/src/realforce/firmware.rs`, works against Topre's real
  bootloader on the X1P.
- On the X1P the updater keeps the application's PID. Whether the RC1's updater does is still UNVERIFIED.
