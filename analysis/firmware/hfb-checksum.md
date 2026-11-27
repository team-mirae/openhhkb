# `.hfb` firmware checksum (CRC-16) — verified

The first 2 bytes of an `.hfb` file are a **CRC-16** over the rest of the file. The official keymap tool
rejects a file whose outer CRC is wrong, so a custom `.hfb` must carry a correct one to load. The device never
checks the outer CRC: at E3, Bank 1 checks the inner CRC over Bank 2 (and, with the nRF section, the nRF's own
check). On a mismatch the keyboard stays in the updater until a good file is installed.

## Algorithm

| Parameter | Value |
|---|---|
| Width | 16 bits |
| Polynomial | `0x8408` (reflected form of `0x1021`, CRC-16/CCITT) |
| Init | `0xFFFF` |
| Reflected in/out | yes |
| Final XOR | none |
| Data covered | the whole file **except the first 2 bytes** |
| Stored as | the first 2 bytes, little-endian |

Reference implementations: `firmware-src/src/hfb_crc.h` (C, used on-device/in tests) and
`firmware-src/gen/pack_hfb.py` (`hfb_crc16` + a `.hfb` packer).

Origin: the algorithm came from a user-provided checksum analysis report (reverse-engineered from the
keymap tool's `CRC16.getCRC16`). It was **independently re-derived and verified here** — no vendor code is
included.

## Verification

**Against the official images** — `make test` step [6] recomputes the CRC in C over `file[2:]` and checks it
equals the stored header:

```
HHKB800_FW_A048.hfb   : C CRC 3b01 == stored 3b01
HHKB820_FW_JP_A249.hfb: C CRC 4124 == stored 4124
```

**Against the official keymap tool** (driven in the throwaway VM, 2026-11-16). Two files were built from the
A2.49 image with one payload byte changed, differing only in the 2-byte CRC header:

| File | CRC header | Tool result |
|---|---|---|
| `…_badcrc.hfb` | original `0x4124` (stored as bytes `24 41`, little-endian; now wrong) | **rejected**: "This firmware data cannot be applied to this model." (`…-badcrc-rejected.png`) |
| `…_goodcrc.hfb` | `0x9500` (stored as bytes `00 95`), computed by our algorithm | **accepted**: shows "Updated firmware version : A2.49", enables "Write to HHKB" (`…-goodcrc-accepted.png`) |

The payloads are identical; only the CRC differs. The tool accepting a CRC that **only our algorithm produced**
confirms both the algorithm and that the CRC is the integrity gate (no signature/encryption). Evidence
screenshots are in `../hhkb-hybrid-jis/captures/`.

## Full Hybrid `.hfb` layout — inner CRC and container (added 2026-11-26)

The open firmware [aroum/dmk](https://github.com/aroum/dmk) (MIT; `keyboards/hhkb/docs/en/build.md`,
`tools/hhkb/patch_hybrid_hfb.py`) documents the whole Hybrid container. Every field below was **re-checked here
against both vendor images** (`HHKB820_FW_JP_A249.hfb`, `HHKB800_FW_A048.hfb`, each 282,672 bytes):

| Offset | Size | Content | A2.49 JIS / A0.48 ANSI |
|---|---|---|---|
| `0x0000` | 2 | **outer CRC** over `[0x0002:]` (the CRC above) | `4124` / `3b01` ✓ |
| `0x0002` | 2 | **inner CRC** over the STM32 payload `[0x0004:0x10004]`, same algorithm | `dbd4` / `11a3` ✓ |
| `0x0004` | 65,536 | STM32L072 Bank 2 image (linked at `0x08010000`), padded with `0xFF` | SP `0x200024F0` / `0x200024E8`, reset `0x080100D5` |
| `0x10004` | to `0x45020` | Nordic nRF52832 update data + firmware | |
| `[-16:-10]` | 6 | ASCII model ID: `AHJX01` (JIS) / `AHUX01` (ANSI) | ✓ |
| `[-10:-6]` | 4 | version bytes | `0a 02 04 09` / `0a 00 04 08` |
| `[-6:]` | 6 | `0xFF` | ✓ |

The CRC is CRC-16/MCRF4XX in catalogue terms (reflected `0x8408`, init `0xFFFF`, no final XOR), as above.
This answers the open item below (the 2 bytes at offset 2–3 are the inner CRC) and confirms the multi-part
container guess: STM32 app + nRF52832 firmware. The Hybrid has no touchpad, so there is no third part.

Per dmk, the on-device side checks more than these CRCs: the nRF52832 bootloader verifies its section (header,
CRC16, MD5), and if it rejects it, Bank 1 also refuses to mark Bank 2 bootable (Bank 2 boot flag = EEPROM byte
`0x08080360` = `0x01`). So a custom image must carry a valid, unmodified nRF section, not only correct CRCs.

## Consequence for the recovery firmware

An image our firmware build produces can be wrapped with `pack_hfb.py` into a `.hfb` the tool and bootloader
accept — the last missing piece for distributing an installable recovery image. Still needed to build a full
loadable image of *our own* firmware: the exact footer the tool/bootloader checks (model id `AHJX01` + version)
and its offset/padding, plus the 2 bytes at file offset 2–3 that precede the vector table.

> **Update (2026-11-26):** both items are now known (layout table above): the footer is model ID + 4 version
> bytes + 6×`0xFF` at the end of the file, and offset 2–3 is the inner CRC over `[4:0x10004]`. `pack_hfb.py`
> does not compute the inner CRC yet. Also note the target MCU is STM32L072, not STM32F0
> (`hardware-id.md`); our `firmware-src/target/` is F0 code and must not be packed or flashed as is.
