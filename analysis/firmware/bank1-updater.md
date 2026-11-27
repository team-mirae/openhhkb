# Hybrid Bank 1 (PFU's updater): behaviour on the vendor channel (static, B2.26)

Read from a ROM-DFU flash dump of a PD-KB820 (Bank 1 at `0x08000000`, B2.26). Static disassembly only; nothing was
sent to a keyboard. No vendor bytes are reproduced here. Date: 2026-11-28.

Bank 1 is not a small loader: it is a **complete keyboard firmware** (key scan, nRF52832 link, vendor dispatcher,
USB stack). It runs whenever Bank 2 may not boot, and receives `E1`–`E3`.

## USB identity

Same device descriptor, strings and vendor interface as the application: `04fe:0022`, bcdDevice `0x0001`,
"PFU Limited" / "HHKB-Hybrid", no serial string, 3 interfaces (boot keyboard, multimedia, vendor `0xFF00/0x01`
64 B). Differences: interface 0 reports HID country code **0** (the application: 15), and the multimedia report
descriptor is `0x79` (121) bytes, not `0x77` (corrected 2026-11-28 by running Bank 1 in `tools/hybrid-emu`; the
application's: `0x8E`). A tool can tell them apart only by byte 62 of `0x02`.

## Commands (dispatcher `0x800b3d8`)

| Cmd | Condition | Reply |
|---|---|---|
| `01` | chunk 0, len 1 | `55 55 01 00 00`; chunk ≠ 0 → `01 01`; len ≠ 1 → **no reply** |
| `02` | chunk 0, len 0 | `55 55 02 00 00 39` + info (below); otherwise `02 01` |
| `03`, `04` | chunk 0, len 0 | ok, otherwise error |
| `05` | chunk 0, len 0 | `55 55 05 00 00 0C` + 6 DIP bytes + 6 zeros |
| `06` | chunk 0, len 0 | `55 55 06 00 00 01 <mode>` |
| `07` | chunk 0, len 1 | ok, otherwise error |
| `86`, `87` | | keymap write/read, as the application |
| `00`, `08`, `09`, unknown | | `55 55 99 01 00` |
| `E2`–`E7` before `E1` | | `55 55 <cmd> 01 00` |
| `E0` | chunk 0, len 0 | ok, the same three EEPROM words as the application's handoff, reset (comes back as Bank 1) |

`02` info: type, revision and serial from EEPROM `0x08080310` (when `0x08080350` = `0xAAAA`, else built-in
defaults); **app version from EEPROM `0x08081338`** (written by the application, not by Bank 1); boot version from
`0x08081330` (Bank 1 writes its own there at boot); **byte 62 = 1**.

## Update

- **E1** checks only chunk 0 and len 8; the size and outer CRC it carries are **not used**. It flushes the nRF link
  (10 s timeouts), handshakes over SPI, erases Bank 2 (512 × 128 B) and answers ok (about 13 s on hardware). From
  then on only `E2` and `E3` are answered; everything else, `E1` included, gets no reply.
- **E2**: the block number is **not checked**; data is written in arrival order. The reply is
  `55 55 E2 00 00 02 <count LE16>`, the updater's own packet count from 0 (it equals the block number only when the
  host sends in order). The first 2 data bytes are kept as the inner CRC; the next 64 KB go to Bank 2. From packet
  1150 on, data goes to the nRF52832, and each reply waits for its acknowledgement (most of the ~2 min 40 s).
- **E3**: CRC-16/MCRF4XX over all of Bank 2 against the inner CRC. Mismatch: `55 55 E3 01 00`, no reset, the
  keyboard stays in the updater. With the nRF section, it also requires the nRF to report done. Success: stores
  the CRC at `0x08080370`, sets the boot flag `0x08080360` = 1 (only on the path with the nRF section), answers ok
  and resets about 40 ms later. **The outer CRC is never checked on the device** (only the tool checks it).

## Boot decision (`0x800dae4`)

Bank 2 runs only when EEPROM `0x08080360` = 1, `0x08081200` = 1 (calibration valid) and the CRC-16 of Bank 2
equals the halfword at `0x08080370`. Otherwise Bank 1 runs. `0x08081350` is not part of it.

The virtual Hybrid (`tools/responder/rules/hhkb-hybrid-jis.py`) follows this.
