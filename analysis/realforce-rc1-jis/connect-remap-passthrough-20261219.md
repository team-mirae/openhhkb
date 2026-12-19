# RC1: one RAM remap through the passthrough, 2026-12-19

**CONFIRMED on our RC1 (C1HJ53, firmware A0.12).** Topre's REALFORCE CONNECT 4.1.3 ran in a Tart macOS VM.
It reached the real keyboard through `tools/passthrough` (profile `realforce-rc1-jis`), with
`PASSTHROUGH_ALLOW_WRITES=1`. Firmware commands (`E0`–`E3`) and the `C0 01` commit stayed blocked, and no `C0`
command was sent at all.

Raw log: `captures/20261219-223446-passthrough.jsonl` (git-ignored). Packets are 64 bytes, `aa aa` out and `55 55` in.

## What CONNECT does on Connect

It reads `01` (app launch), `02` (info: `C1HJ53`, `13 03 0a`), `C1 00` (ROM block 0), `C3 9d` (RAM),
then `C1` for every ROM block. While a page is open, it polls `C3 a0` about every 10 s. That poll returns `01 04`,
which is probably the battery reading.

## The remap

In REMAP, on the Fn+ layer of Map 1, **Fn+F5** (empty) was given **A**.

| | Packet |
|---|---|
| Before (`C1 4f` read at t=229.14) | `55 55 c1 00 00 20` `1015 1016 1017 0000 c0e2 c0ea c0e9 10a2 10b3 10b0 1001 0000 …` |
| Write (t=285.13) | `aa aa c2 00 21 4f` `1015 1016 1017 0004 c0e2 c0ea c0e9 10a2 10b3 10b0 1001 0000 …` |
| Reply | `55 55 c2 00 00 …` (status 0, accepted) |

- CONNECT writes a whole 32-byte block (16 big-endian 16-bit slots). It does not write just the slot that changed.
  Length byte `0x21` = block number + 32 bytes.
- Block `0x4f` (79) is in the Fn layer of surface A (ROM 72–79). Fn+F5 is **slot 3** of that block.
- Plain keys use their HID usage (`0x0004` = A). Consumer keys use `0xC0` + usage (`c0e2` Mute, `c0ea` Vol−,
  `c0e9` Vol+), matching the Mute / Vol Down / Vol Up keys shown next to Fn+F5.
  The `0x10xx` values sit on Topre's function keys (Keymap select, etc.).
- The write took effect at once: the user pressed Fn+F5 and got "a". It is RAM only and goes away after a power cycle,
  a `C0 02` (revert) or a `C0 05` (factory surface A).

## The undo

CONNECT's Undo button asks "Are you sure you want to discard changes?". On OK it sends **`C0 02` (revert)**
(t=566.37, reply status 0) and does not write the old value back with `C2`. It then re-reads every block the same way
it does on Connect. The re-read of `C1 4f` (t=567.43) shows slot 3 back at `0000`, so RAM was reloaded from the saved
flash copy.

## Eco mode (Wireless panel)

Each choice in CONNECT's Eco mode menu sends one `C2` write to **block `0x34` (52)**. The value is in byte 0 and the
other 31 bytes are zero. No `C0` was sent, so every change stayed in RAM.

| Menu item | `C2 00 21 34 …` byte 0 |
|---|---|
| Lv1 - LED ON / POWER OFF 15Mins | `00` |
| Lv2 - LED ON / POWER OFF 30Mins | `01` |
| Lv3 - LED ON / POWER OFF 45Mins | `02` |
| Lv4 - Custom | `03` |
| Disable Ecomode | `04` |

The saved copy (`C1 34` in the read-only dump taken before this test) is `04 00 …`, so this RC1's saved setting is
Eco mode off. The test ended on Disable, which wrote back `04 00 …`, so the keyboard was left as it was found.
The settings for Lv4 - Custom (the "Custom" button) were not opened.

## Rename (Device panel, SLOT1 Edit)

Renaming the keyboard sends one `C2` write to block `0x29`: 1 block byte and 32 bytes of null-padded ASCII.

| t (s) | Sent | Reply |
|---|---|---|
| 1776.793 | `aa aa c2 00 21 29` + `IKAROSU` | `55 55 c2 00 …` (OK) |
| 1795.886 | `aa aa c2 00 21 29` + `RC1` | `55 55 c2 00 …` (OK) |

The name went back to `RC1`. No `C0 01` was sent, so flash was not touched by the rename. CONNECT never read the
name back while it was `IKAROSU`, so whether the RAM copy changed is not confirmed. CONNECT reads the name with
`C1` (ROM), not `C3`: blocks `0x28`–`0x2c` all reply `RC1` (`55 55 c1 00 00 20 52 43 31 …`), while RAM block
`0x29` (`C3`) holds unrelated 16-bit values. So `C2 0x29` writes something that `C1 0x28` reads back; the block
numbering between `C1`/`C2`/`C3` is not yet understood.

## Heatmap reset

The Heatmap panel's Reset sends `aa aa c0 00 01 07` (`C0` subcommand `07`), reply `55 55 c0 00 …` (OK), at
t=1817.417. The keystroke counts were cleared, with the user's OK. The guard forwarded it because it blocks only
`C0 01`, `05` and `06`; other `C0` subcommands go through once writes are allowed. Whether `C0 07` erases flash is
unknown.

The guard has since been tightened: with writes allowed, only `C0 02` goes through, and any other `C0`
subcommand has to be named in `PASSTHROUGH_ALLOW_C0` (see `tools/passthrough/README.md`).

## Not confirmed yet

- Which Topre function each `0x10xx` code stands for, and the full slot order in blocks 64–79.
- Whether CONNECT sends `C0 01` itself after a remap, or only when Save is pressed. Here it sent nothing; the guard
  would have logged it.
- Whether `C2 0x29` changed the name in RAM, and how `C1`, `C2` and `C3` block numbers map to each other.
- Whether `C0 07` (heatmap reset) writes flash.
