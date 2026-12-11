# REALFORCE X1P JP TKL — live reads over the vendor protocol (2026-12-11)

Host: zimaboard (Arch Linux, kernel 7.3), keyboard on USB port 1-3, plugged in at 09:51:25 KST.
Tool: `tools/realforce-read/rfread.py` on `/dev/hidraw8` (interface 2).

**Only three commands were sent: `02` getDeviceInfo, `C1` romRead and `C3` ramRead.** No write (`C2`/`C7`/`C8`),
no `01`, no `E0`–`E3`. The script refuses any other command. The kernel log shows no re-enumeration during or after
the reads (device number 8 from plug-in to the end).

Data: `captures/x1p-live-20261211-reads.json` (every reply payload, keyed `cmd:block`). The unit number in ROM
block 2 is masked with `#`; the raw jsonl logs stayed on the zimaboard.

## Descriptors

Read from sysfs. All four HID report descriptors are byte-identical to `report-descriptors/input0–3.bin` from the
Mac scan. The configuration descriptor (116 bytes, not cached by macOS) gives the endpoints:

| Interface | Class/Sub/Proto | Endpoints |
|---|---|---|
| 0 | 03/01/01 boot keyboard, country 0x0f | 0x81 IN 8 |
| 1 | 03/00/00 | 0x82 IN 32 |
| 2 | 03/00/00 vendor (usage page 0xFF00) | 0x83 IN 64, 0x04 OUT 64 |
| 3 | 03/01/02 boot mouse | 0x85 IN 8 |

## Replies

354 requests, 354 replies, all status 0, no timeouts. Every C1 block is 32 bytes. Reading the `CONNECT` list twice
(once in CONNECT's order, once as a 0–191 sweep) gave identical ROM blocks.

- `02` → `X1PC11` `10 00` + `0a 01 01 03`. The 8-byte model is ROM block 0's first 8 bytes; the version is A1.13,
  encoded the same way as the RC1's `0a 00 01 02` (A0.12).
- ROM block `0xbf` → `00 00 80 6a 00 00 00 08`: the FW CRC `0x6a80` that the Mac passthrough saw in November, and
  (inferred) the flash base `0x08000000` little-endian. The RC1 application, run fresh in the emulator, leaves this
  block all zero, so something other than the application writes it; the updater is the likely writer.

## Same layout as the RC1

97 of the 192 ROM blocks are byte-identical to the RC1 A0.12 emulator's fresh settings
(`../realforce-rc1-jis/vrc1-rom-defaults.json`, not in git). The X1P and RC1 share Topre's config map:

| Blocks | Contents | X1P vs RC1 |
|---|---|---|
| 0x00 | model + flags | `X1PC11`/`C1HJ0000` |
| 0x01–0x02 | model again; block 2 adds a unit number (`X1PC11 A ` + 9 digits, masked) | RC1 erased (0xff) |
| 0x05 | APC levels in 0.01 mm: 80, 150, 220, 300, then a per-key level (inferred) | X1P keys at 150, RC1 at 220 |
| 0x06 | one byte per key (inferred: a second distance) | X1P 30, RC1 40 |
| 0x07 | `01` | same |
| 0x08–0x27 | eight macro slots, 4 blocks each, named `Macro1`–`Macro8` | same (empty) |
| 0x28–0x2c | five profile names `REALFORCE` | same |
| 0x32–0x36 | small settings | same |
| 0x3c–0x3f, 0x8a–0x91 | one byte per key (01; 02/03) | same |
| 0x40–0x4f, 0x50–0x5f, 0x92–0xa1, 0xa2–0xb1 | four keymaps, 256 entries each (128 base + 128 Fn layer), 16-bit codes | layout differs by board |
| 0x60–0x71, 0x76–0x81, 0x82–0x87 | X1P only: per-key colour table, `Effect1`–`Effect6`, `Action1`–`Action6` | RC1 zero |
| 0xbe, 0xbf | flags, FW CRC + base | RC1 `04`, zero |

Keymap codes: `00xx` is a HID keyboard usage, `10xx` a Topre function (`1000` is Fn), `C0xx` a consumer usage
(`C0CD` play/pause, `C0E2` mute, `C0E9`/`C0EA` volume). On this keyboard only the first keymap is customised
(Caps Lock → Left Ctrl, Left Ctrl → Fn, plus arrows and media keys on the Fn layer); the other three are stock.

## RAM blocks are live key sensors

C3 blocks 0–127 are one 24-byte record per matrix position. 91 positions are populated, which is the JP TKL's key
count; the other 37 read `0000 0000 05dc` like the RC1 emulator, which has no sensors.

```
00 00 | reading u16 BE | reading u16 BE | 0578 0118 01a4 0230 02bc 0348 03d4 0460 04ec
```

At rest the readings are 488–905. A second read three minutes later moved 14 of 91 keys by at most 24, so the
values are live. The fixed tail (1400, then 280–1260 in steps of 140) is the same on both boards.

Other RAM blocks:

- 154: a millisecond counter since power-on (`0x48c99` at 09:56:23 is 298 s after plug-in; `0x745e3` three
  minutes later).
- 157: one byte, `ba` (RC1 emulator `93`). This is the block CONNECT reads right after ROM block 0.
- 128–143: 32-byte blocks, all zero. 152 and 158–160 answer with no data on the X1P; the RC1 application fills them.

So the stock protocol already reads every key's analogue value with no firmware change, which is what the R3S
projects on GitHub patched firmware to get.

## Against the earlier captures and the rules

`captures/20261116-235328.jsonl` and `20261117-000621.jsonl` were taken against the virtual X1P, whose
`rules/realforce-x1p-jp-tkl.py` answers ROM reads with minimal fakes and RAM reads with zeros. These live replies
are the first real ones in the repo and can replace the fakes block for block.
