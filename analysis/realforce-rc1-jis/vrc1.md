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
| E0 | Same ack; the emulated board resets 4.84 s later with the update flag set |
| `C1HJ_verA012.rfb` through CONNECT's sequence | Accepted: E1, 2301 E2 blocks, E3, back as the application reporting `C1HJ0000 0a 00 01 02` |
| `C1HK_verA012.rfb` (US layout) | Refused at E3 on the model tag; stays in the updater |
| One flipped byte | Refused at E3 on the application CRC (`0xab3e` vs inner `0xe7da`) |
| Truncated by one block | Refused at E1 on the size |
| E1 sent to the application | Refused (status 1), as A0.12 does |

## Emulated (Topre's application did this)

- **02** answers `C1HJ0000` + `0a 00 01 02`. **01** and **C0** ack. **C1** and **C3** return 32-byte ROM blocks and
  live RAM blocks of varying length (24 bytes for blocks 0–1, 1 byte for 157 and 160, and so on).
- **E1, E2, E3, 03, 05, 10, 99** each come back with their own command byte and status 1: the application has no
  update receiver.
- **E0** acks, writes a journaled 32-byte boot record at `0x08030800` with byte 2 = 1, arms a 500-count software
  timer and calls `NVIC_SystemReset` about 4.8 s later.
- **After that reset, the application will not run while the flag is set.** It enumerates again as `0853:031A`,
  but never reaches its main loop, and the vendor OUT endpoint stays NAK. With the record page erased, the same
  restart comes up normally in 5.2 s. So the update receiver must be in the bootloader at `0x08000000`, which reads
  the record before it starts the application.

## Model (nobody has seen it)

- The bootloader's **USB identity** in update mode (the profile's `updater` variant guesses the vendor interface
  alone on the same VID/PID).
- Its **checks**: vrc1 refuses a wrong size at E1, out-of-order E2 blocks, and at E3 a stream whose CRC differs
  from E1's, an application whose CRC differs from the inner CRC, a missing `FMT2` footer, or a model tag that is
  not `C1HJ`. Topre's bootloader may check less, more, or at different points (it could refuse a C1HK file at E1).
- **Timings** in update mode: erase and write times, and how long it takes to come back after E3.
- Whether it **clears the flag** before or after the write, and what it does if the write is interrupted.

## Confirming on a real RC1

The same order as the HHKB: a read-only USB scan first, then a passthrough capture of CONNECT talking to the real
RC1 with writes and E0–E3 blocked (it confirms everything in "Emulated" without touching the firmware), and only
with your OK an update to A0.12, which the RC1 already runs, captured end to end. That last capture answers every
"Model" line. A flash dump of `0x08000000` (if read-out protection allows one) would let `tools/rc1-emu` run Topre's
bootloader itself.
