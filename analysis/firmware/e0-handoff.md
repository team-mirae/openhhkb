# Hybrid application: E0 handoff and command coverage (static, A2.49 JIS)

Read from the application in `HHKB820_FW_JP_A249.hfb` (Bank 2, linked at `0x08010000`, file offset 4).
Static disassembly only; nothing was sent to a keyboard. Date: 2026-11-26.

## Command dispatcher (`0x0801aa20`)

Checks `AA AA`, then switches on the command byte. Two reply helpers:

| Helper | Reply |
|---|---|
| `0x0801d5f8` | `55 55 <cmd> 00 00 …` (ok) |
| `0x0801d590` | `55 55 <cmd> 01 00 …` (error) |

- `E1`, `E2`, `E3` (update start/data/end), `E6`, `E7`: the application answers with the error reply. The update
  data is received by the Bank 1 updater, not by the application. (Correction 2026-11-28, from running the
  firmware: after `E5` with len 8 the application answers `E6`; it also has `03`, `E4` and `D0`. See
  `hybrid-emulation.md`.)
- Unknown command: error reply with command byte `0x99` (`55 55 99 01 00`).
- `E0` is accepted only when chunk = 0 and len = 0. Otherwise it gets the error reply.

## What E0 does (`0x0801ace6`)

1. Sends the ok reply `55 55 E0 00 00`.
2. With interrupts off, programs three data-EEPROM words (HAL-style word program, `FLASH_PEKEYR` unlock):

   | Address | Value | dmk's name for it |
   |---|---|---|
   | `0x08080360` | `0` | Hybrid Bank 2 boot-enable flag |
   | `0x08080370` | `0` | Bank 2 CRC tag (Classic) |
   | `0x08081350` | `1` | (update requested) |

3. Busy-waits about `0x4E200` loop iterations (`0x0801d748`) so the ack goes out.
4. Calls `0x0801020c` (flushes and waits on the nRF link, with 10 s timeouts), then `NVIC_SystemReset()` (`0x080155d8`,
   `AIRCR = 0x05FA0004`).

There is **no jump** to `0x08000000` and Bank 2 is **not erased**. The reset starts Bank 1, which sees the cleared boot
flag and stays in updater mode. This corrects the earlier assumption in `hardware-id.md` that "the app jumps to it
on `0xE0`". The reset means the device re-enumerates on a real keyboard. The virtual device in captures didn't,
because it doesn't model the reset.

## Data EEPROM layout seen from the application

| Range | Use |
|---|---|
| `0x08080000 + p·0x100` (`p` = profile 0–2; `0x300` is the identity block, see `hybrid-emulation.md`) | Standard layer (128 B), Fn layer at `+0x80` |
| `0x08081400 + p·0x100` | Shortcut maps (mode `0x10`): standard 128 B, Fn at `+0x80` |
| `0x08080360`, `0x08080370`, `0x08081350` | Update/boot flags, above |
| `0x08081000`–`0x0808120F` | Cleared as one block by a maintenance routine (`0x0801af24`). Factory calibration (confirmed on hardware): per-key rest level at `+0x000`, actuation point above rest at `+0x100`. |

## Matrix map

A 120-byte table at `0x0801d9ac`, indexed `col·8 + row`, gives the keymap position (69 = Esc … 1 = Right) for each
of the 5 × 15 matrix cells. It matches dmk's `HHKB_JIS` `LAYOUT` exactly (69 keys).
