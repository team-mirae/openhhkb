# REALFORCE CONNECT ONLINE: a remap and a firmware update on the wire (2026-12-11)

Topre's web configurator, REALFORCE CONNECT ONLINE 1.4.0 (`https://realforce-connect.online`, WebHID), was run
unmodified in headless Chrome on a Linux host. `navigator.hid` was replaced by a shim
([`tools/connect-online/`](../../tools/connect-online/)) that hands every report to one of two backends:

- **vrc1**: the virtual RC1 (`C1HJ0000`, A0.12), with ROM writes and a model of the updater added.
- **proxy**: the real REALFORCE X1P JP TKL (`0853:0322`, A1.13) on its vendor interface, with every report logged.
  Firmware commands (`E0`–`E3`) are refused before they reach the keyboard. `C0`/`C2`/`C8` are blocked unless a
  switch file exists; it existed only for the remap and the restore below.

Frame formats are as in [`vrc1.md`](vrc1.md): request `AA AA cmd param len data`, reply `55 55 cmd status 00 len data`.

## Connecting

The same sequence on both devices, all reads apart from the first packet:

| Step | Packet | What CONNECT does with the reply |
|---|---|---|
| 1 | `01` payload `00` | "app launched" notification. CONNECT sends `01` payload `01` only when it disconnects the device itself; closing or leaving the page sends nothing. |
| 2 | `C1 00` | Model tag (first 6 bytes), byte 6 low nibble kept, **byte 7 bit 7 set → refused as a "setting limit device"** |
| 3 | `02` | Version. **A version whose first character is `B` is refused as "boot version firmware"** (most likely the updater answering, inferred). |
| 4 | `C3 9D` | One RAM byte (RC1 model `0x93`, X1P `0xBA`), kept |
| 5 | `C1 BF` | **Bytes 2–3 must be non-zero** ("The CRC for the FW is zero", connection dropped). X1P: `00 00 80 6a 00 00 00 08`. Byte 7 is kept. |
| 6 | `C1` × ~120 | Settings blocks: `31`, keymaps `40`–`5F`, `8A`–`B1`, and the rest the UI needs |

The RC1 emulator leaves ROM `0xBF` zero, so the first connection to vrc1 failed at step 5. vrc1 now stores the
running image's application CRC there (stock A0.12: `da e7`) and copies the X1P's `08` into byte 7. Both are
assumptions until a real RC1 is read.

## Remapping a key

In the Remap view you click a key on the drawn keyboard, then a key in the palette. CONNECT sends one write at once:

```
aa aa c2 00 21 47  003b 003c 003d 003e 003f 0040 0041 0042 0043 0044 0068 0046 0047 0048 0000 0000
                ^block  ---- 16 key slots, HID usage, big-endian 16-bit ----   ^F12's slot: 0x45 → 0x68 (F13)
```

- The whole 32-byte block holding that key is rewritten: 16 slots of 16-bit big-endian codes. Special functions
  use the high byte (Fn is `0x1000`, as seen in the X1P's own map).
- A layer is 8 blocks (128 slots). Profile 1–4 Normal layers start at `0x40`, `0x50`, `0x92`, `0xA2`; the Fn layers
  start 8 blocks later (`0x48`, `0x58`, `0x9A`, `0xAA`). The RC1 shows four profiles. The X1P shows two, so it uses
  only `0x40`/`0x48` and `0x50`/`0x58`.
- The write takes effect without a save: reading block `0x47` straight after it returned `0068` in F12's slot on the
  real X1P. We did not press the key to see what it typed.
- The two icon buttons left of the menu are **Discard** and **Save**. Each asks for confirmation.
  - **Save** sends `C0 01` (Flush). Tried on vrc1 only.
  - **Discard** sends `C0 02` (Revert). CONNECT then repeats the whole connect read sequence.
- **Reset settings** in the menu (read from CONNECT's code, not run) sends a `C0` `Reload*` request for each
  area: strings, APC, every keymap, shortcuts, LED, spacer, macros. This matches the finding that `C0 05`
  (`ReloadKeymap1`) puts keymap 1 back to factory.

### On the real X1P

| Step | Result |
|---|---|
| Backup: all 192 ROM blocks read (`C1`) just before | Identical to this morning's read |
| Connect with writes blocked | No write was attempted; 127 `C1` reads, plus `01`, `02`, `C3 9D` |
| Writes on; F12 → F13 on profile 1, Normal layer | One `C2 47` (above); read-back shows `0068` |
| Discard | `C0 02`; read-back of `0x47` shows `0045` again |
| Writes off; all 192 blocks read again | **Identical to the backup** (0 of 192 differ) |

Nothing was saved to the keyboard's flash. The page was closed without CONNECT's own "app closed" notification, so
that packet (`01` payload `01`) was sent separately afterwards, as CONNECT would on disconnect.

## Updating firmware (virtual RC1 only)

CONNECT reads `firmware/config.json` from its own site. For the RC1 that names `C1HJ` version `012` at
`firmware/C1H/C1HJ####_verA012.rfb`. The **Firmware Update** menu item is disabled while the keyboard already runs
that version.

### Topre's stock image, fetched by CONNECT

vrc1 was started reporting A0.11. CONNECT then offered the update by itself, downloaded the image from its own site
and ran:

| Step | Packet | Notes |
|---|---|---|
| 1 | `E0`, no payload | The application jumps to the updater. The device drops off the bus. |
| 2 | — | CONNECT asks the user to press **Connect to Device** again. Its filter is now only the same VID:PID (`0853:031a`), so the updater is expected to enumerate under the application's PID. |
| 3 | `E1`, len 8 | Stream size LE32 (`0x0002001E`), then the file's outer CRC LE32 (`0x0429` for stock) |
| 4 | `E2` × 2301 | Param 0, len `0x3B`: block number LE16 + 57 data bytes, last block len 4. The reply echoes the block number. 2300 × 57 + 2 = 131 102 bytes = the `.rfb` without its first two bytes. |
| 5 | `E3`, no payload | The updater checks and reboots into the application |

The image vrc1 received has sha256 `c959500a…ba78028`, **byte-for-byte the `C1HJ_verA012.rfb` downloaded earlier**.
On vrc1 the transfer took about 2.5 s. vrc1 does not model flash timing.

### Our engineered image, through Manual Firmware Update

There is no custom RC1 firmware anywhere yet (the `ikarosu` work is HHKB firmware), so the engineered image is the
smallest change that shows up from outside: stock A0.12 with the USB product string `REALFORCE C1H` changed to
`TEAMMIRAE C1H` (same length), with both CRCs recomputed
([`tools/connect-online/tools/engineer.py`](../../tools/connect-online/tools/engineer.py); sha256 `40d7916b…183db5a`).
In the RC1 emulator it enumerates with product string `TEAMMIRAE C1H` and still answers `02` with `C1HJ0000` A0.12.

Holding **Shift** while the menu is open changes the item to **Manual Firmware Update**, which takes a local file.
CONNECT checks only the outer CRC, the model tag (`C1HJ`) and that the version is not older than the installed one.
It accepted the file and ran the same `E0`–`E3` sequence (E1 CRC `0x35FF`). vrc1 came back as `TEAMMIRAE C1H`, and
CONNECT reconnected to it without complaint (route `/apc/TEAMMIRAE%20C1H`, A0.12).

## What this shows, and what it doesn't

- **CONNECT does not authenticate firmware.** A CRC-correct image with the right tag and version passes every
  check on the PC side.
- **Unknown until tried on a real RC1:**
  - whether Topre's updater checks anything beyond the CRCs (vrc1's updater is our model);
  - how long the real erase and write take;
  - what the updater answers to `02`.
- A remap is one 32-byte block write that is live immediately. Save makes it permanent with `C0 01`, and Discard
  undoes it with `C0 02`.
