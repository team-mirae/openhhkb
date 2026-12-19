# vrc1: a virtual RC1 that takes the A0.12 update

vrc1 is the RC1 for `tools/responder`, as vhhkb is for the HHKB: a profile
(`tools/responder/profiles/realforce-rc1-jis.json`) and rules (`tools/responder/rules/realforce-rc1-jis.py`).
Where the HHKB rules were written from captures and later checked on hardware, these are checked against **Topre's
own A0.12 application running in `tools/rc1-emu`**. No real RC1 has been seen yet, so every line below is either
*emulated* (Topre's code did it in the emulator) or *model* (nobody has seen it).

## Result (2026-12-11)

| Check | Result |
|---|---|
| Application replies, rules vs A0.12: 01, 02, C0, ROM blocks 0–191, RAM blocks 0–160, seven refused commands | 363/363 identical (`difftest.py`, with the dumped defaults) |
| E0 | Same ack; the emulated board resets 0.5 s later with the update flag set (4.84 s before the gauge and radio were modelled) |
| `C1HJ_verA012.rfb` through CONNECT's sequence | Accepted: E1, 2301 E2 blocks, E3, back as the application reporting `C1HJ0000 0a 00 01 02` |
| `C1HK_verA012.rfb` (US layout) | Refused at E3 on the model tag; stays in the updater |
| One flipped byte | Refused at E3 on the application CRC (`0xab3e` vs inner `0xe7da`) |
| Truncated by one block | Refused at E1 on the size |
| E1 sent to the application | Refused (status 1), as A0.12 does |

## Emulated (Topre's application did this)

- **02** answers `C1HJ0000` + `0a 00 01 02`. The model name is the first 8 bytes of the factory block at
  `0x08030000` (the same bytes `C1 00` returns); when that page is blank, the application falls back to a built-in
  `C1HJ0000`. Seeding the page with `C1HJ53 13 03`, which is what our real RC1 returns, makes the emulated `02` answer
  `C1HJ53 13 03` too; the same bytes 16 bytes into the page are ignored (2026-12-20).
- **01** and **C0** ack. **C1** and **C3** return 32-byte ROM blocks and live RAM blocks of varying length
  (24 bytes for blocks 0–1, 1 byte for 157 and 160, and so on).
- **E1, E2, E3, 03, 05, 10, 99** each come back with their own command byte and status 1: the application has no
  update receiver.
- **E0** acks, writes a journaled 32-byte boot record at `0x08030800` with byte 2 = 1, arms a 500 ms software
  timer and calls `NVIC_SystemReset` 0.5 s later in the emulator (2026-12-20). The 4.8 s measured before came from a
  main loop stalled by HAL timeouts on the fuel gauge and radio the emulator did not have; with both modelled
  the countdown runs at its nominal rate. Not timed on hardware. On a blank record page the record is
  `00 00 01 00`, 26 zero bytes, then `03 fb`. The page holds 32-byte slots; which slot Topre's bootloader reads when
  there are several is not known.
- **First start with blank settings** leaves `0x08030000` (factory block), `0x08030800` (boot record, until E0) and
  `0x08031800` empty, writes a 32-byte record at `0x08031000`, and fills the 27 pages from `0x08032000` to
  `0x0803F800`. Those are two copies of 14 pages each (`0x08032000` and `0x08039000`), each with a `Macro1` page
  second. Nothing was seen using `0x08031800`, but only start-up and keymap saves were run; Bluetooth, eco and
  battery paths were not.
- **After that reset, the application will not run while the flag is set.** It enumerates again as `0853:031A`,
  but never reaches its main loop, and the vendor OUT endpoint stays NAK. With the record page erased, the same
  restart comes up normally in 5.2 s. So the update receiver must be in the bootloader at `0x08000000`, which reads
  the record before it starts the application.

### Key edits

`difftest.py` also runs 21 edit commands through both, then restarts a second emulated board from the first one's
flash and compares four keymap blocks: 25/25 identical.

- **C2** writes a ROM block in RAM, the same copy C1 reads. A short payload is zero-filled to 32 bytes. A block
  number of 192 or more, or an empty payload, is still acked and changes nothing.
- **C0 01** saves the ROM blocks to flash; the change survives a restart. **C0 02** puts back what was last saved.
- **C0 05** and **C0 06** reset surface A (ROM 64–79) and surface B (80–95) to the factory keymap, in RAM only.
  Third-party tools that send C0 05 after a write as a "reload" undo the write. Other C0 subcommands ack.

### Command sweep (2026-12-20, *emulated*)

Every command byte 00–FF was sent to A0.12 in `tools/rc1-emu` with a few parameter/payload combinations, then
every answering command with all 256 parameter values and all 256 first payload bytes (about 8,700 requests; E0 left
out). A0.12 answers **01, 02, A0–A2, A4–A7, C0–C5** and refuses everything else with `55 55 cmd 01`.

- **A0–A2, A4–A7** acknowledge with no payload, no flash write and no pin change for every parameter and payload
  byte. They are most likely the Bluetooth-module group; the emulator has no module, so their effect is unseen.
- **C4** acknowledges and changes nothing. **C5** returns the same 24-byte live key record as C3 for blocks 0–127
  and refuses 128 and up.
- **C1** ignores the parameter byte; a block of 192 or more returns 32 zero bytes, not a refusal (vrc1's rule that
  refuses it is wrong). **C3** blocks 128–143 return short records, 152, 154 and 156 small ones, the rest of
  144–255 nothing.
- **02** ignores its payload; with parameter 0 the emulator once answered like 01 (not reproduced since).
- Only three requests write flash: **C0 01** (the settings page at `0x08030000`), **C2 on block 190** (the journal
  at `0x08031000`) and **C2 on block 191** (the boot record at `0x08030800`, which arms the updater as E0 does).
  Every other flash write seen in the sweep was A0.12's first-boot setup right after a fresh emulated start; each
  one was re-run on a settled emulator and wrote nothing.

## Model (partly confirmed)

- The bootloader's **USB identity** in update mode. The profile's `updater` variant keeps the same VID/PID, and a
  real RC1 JIS did so during a same-version re-flash (`same-version-reflash-20261220.md`). Its interface layout in
  update mode was not recorded.
- Its **checks**: vrc1 refuses a wrong size at E1, out-of-order E2 blocks, and at E3 a stream whose CRC differs
  from E1's, an application whose CRC differs from the inner CRC, a missing `FMT2` footer, or a model tag that is
  not `C1HJ`. Topre's bootloader may check less, more, or at different points (it could refuse a C1HK file at E1). A real RC1
  accepted a genuine C1HJ A0.12 image; none of the refusals has been tried on it.
- **Timings** in update mode: erase and write times, and how long it takes to come back after E3.
- Whether it **clears the flag** before or after the write, and what it does if the write is interrupted.
- Whether it **checks the application's CRC on every start** or only at E3. If on every start, custom firmware must
  never write inside the 128 KB application area (`0x08010000–0x0802FFFF`), or the keyboard would stay in the
  updater until re-flashed.
- Whether **E1 erases anything outside the application area**, such as the settings pages from `0x08030000`.

## What the R3S work suggests (2026-12-11)

Nobody has published an RC1 update capture or its bootloader. The closest work is on the wired REALFORCE R3S
(STM32L072, a generation earlier), from [ECK](https://github.com/jlpoltrack/ECK) (`docs/r3s-hardware.md`), [TopreRT](https://github.com/rocketman2654/TopreRT) and [r3s-rapid-trigger](https://github.com/unagiattack/r3s-rapid-trigger):

- Topre's updater sits in Bank 1 (`0x08000000`) and speaks the same E0-E3 protocol, but **enumerates under its own
  PID, `0x0313`**, not the keyboard's. vrc1's `updater` variant keeps `0x031A`, and the real RC1 JIS's updater does too.
- It **accepted images that are not Topre's** (ECK's firmware, patched stock images) when both CRC-16s and Topre's
  trailer were right: no signature. That matches vrc1's checks.
- ECK installed a temporary Bank 2 image through Topre's updater that jumps to ST's ROM DFU loader, and read the
  whole flash, the updater included (R3S read-out protection is level 0). The same route on an RC1 would give
  `tools/rc1-emu` Topre's bootloader. It writes to the keyboard, so it is not done here.
- The R3S answers 02 with `R3SD13` followed by `0x10`, then its version, where the RC1 answers `C1HJ0000`.

## Confirming on a real RC1

The same order as the HHKB: a read-only USB scan first, then a passthrough capture of CONNECT talking to the real
RC1 with writes and E0–E3 blocked (it confirms everything in "Emulated" without touching the firmware), and only
with your OK an update to A0.12, which the RC1 already runs, captured end to end. That last capture answers every
"Model" line. A flash dump of `0x08000000` (if read-out protection allows one) would let `tools/rc1-emu` run Topre's
bootloader itself.
