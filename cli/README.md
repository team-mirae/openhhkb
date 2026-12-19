# openhhkb and openrealforce

An open remapper / updater for HHKB and Topre REALFORCE keyboards, built from this repo's protocol
reverse-engineering. Rust; talks the vendor HID protocol directly (no official tool). One crate builds two binaries
with the same commands and arguments:

| Binary | For | Fully supported | Detect-only (`list`) |
|---|---|---|---|
| `openhhkb` | HHKB, PFU's protocol | HHKB Professional Hybrid (`04fe:0022`), tested on hardware; a Hybrid running dmk (`cafe:4014`) for `firmware-info` and `firmware-flash` | HHKB Studio, REALFORCE X1P, RealForce Compact |
| `openrealforce` | REALFORCE, Topre's memory-map protocol | REALFORCE RC1 (`0853:031a` JIS, `0853:031b` US), **tested only against a virtual RC1** | REALFORCE X1P, RealForce Compact, any other Topre PID |

Use `openrealforce` for every REALFORCE keyboard: `openhhkb` does not recognise the RC1.

```
cargo build --release    # -> target/release/openhhkb, target/release/openrealforce
```

## Design (both binaries)

- **Stateless.** Every command carries its own `--device` and all options; there is no config file
  or remembered selection.
- **Multi-device aware.** Several keyboards (different or similar models) can be connected at once.
  `list` shows them; `--device` selects one by index, `vid:pid`, or `serial:<serial>`.
- **Model support.** Configuration and firmware commands refuse a detect-only model.
- **Writes are gated.** Writes that change behaviour in non-obvious ways, `load` and `firmware-flash` need
  `--confirm`; without it they validate and dry-run.

# openhhkb

## Commands

| Command | What it does |
|---|---|
| `list` | List connected recognised keyboards and their selectors. |
| `firmware-info --device <sel>` | Model, revision, serial, app/boot firmware, running bank, keyboard mode. |
| `remap --device <sel> --layer <normal\|fn> --position <0-127> --code <byte> [--confirm]` | Remap one key on the active profile. Plain keys write immediately; media/action keys need `--confirm`. |
| `load --device <sel> --input <file> [--format auto\|openhhkb-json\|hks] [--confirm]` | Write a keymap file's two layers. Without `--confirm`: validate + dry run. |
| `export --device <sel> --output <file> [--format openhhkb-json\|hks]` | Read the active keymap to a file. |
| `firmware-info` / `firmware-flash` / `firmware-recovery` | See below. |

Selectors and bytes: `--code` accepts decimal or `0x`-hex. Key position `44` = `P`; index `0` =
bottom-right, `69` = top-left Esc (see `../analysis/hhkb-hybrid-jis/`).

### Writes and safety

Per the repo ground rule, writes are gated — but `remap` only prompts for the keys that warrant it:

- `remap` writes plain keyboard keys (letters, numbers, punctuation, navigation, F-keys,
  modifiers, JIS/lang keys) immediately. It requires `--confirm` only for media/action/internal
  codes (`is_action_code`: `0x00-0x03`, `0x66`, `0x78`, `0xE8-0xED`, and the undecoded internal
  codes), since those change behaviour in non-obvious ways.
- `load` requires `--confirm`; otherwise it validates and dry-runs.
- `load` writes the **keymap layers only** (not DIP/sleep) via the official full apply sequence
  (four layers to the active mode profile, then commit). It refuses a file whose model doesn't
  match the connected keyboard.
- `firmware-flash` validates the `.hfb` (CRC-16 over the body, model-ID footer vs the connected
  model) and dry-runs without `--confirm`. With `--confirm` it performs the update the way the
  official tool does: `E0` (the running application hands over to the updater), then it waits for
  the keyboard to come back as the updater, recognised by its serial number, and sends `E1` (the
  whole file's size, its stored outer CRC, two zero bytes), `E2` (everything after that CRC in
  57-byte blocks, no padding) and `E3`, then waits for the keyboard to restart. Verified on hardware
  (2026-11-27, HHKB Professional HYBRID Type-S JIS): a Hybrid JIS image flashed from a keyboard running
  dmk, through dmk's update channel, with no switch. Flashing can brick a keyboard. It also enforces the model-ID match the official tool does (a wrong-model image is
  refused).
- A Hybrid running [dmk](https://github.com/aroum/dmk) with its PFU update channel (`HHKB_PFU_CHANNEL`)
  shows up as `cafe:4014` ("running dmk"): it answers `GET_KEYBOARD_INFO` and `E0`, so
  `firmware-info` and `firmware-flash` work on it without the SW6 switch. Its other commands are
  refused (dmk keeps its own keymap).
- `firmware-recovery` is **not implemented yet**.

## Formats

- **openhhkb-json** — native. `model`, `dip_switch` (6 bools), `sleep_setting` (raw minutes),
  `keyboard_layout`, and `keymap.normal` / `keymap.fn` (128 bytes each).
- **hks** — the official HHKB Keymap Tool profile (`analysis/keymap-tools/hks-format.md`). Fully
  interoperable: exported `.hks` matches a real tool export field-for-field. Two notes: the tool's
  `SleepSetting` is a menu index (we convert, assuming 10-minute steps); and the tool may store a
  few keys as 16-bit values whose high byte is tool metadata — the low byte is the device keymap
  byte, which is what we read/write.

## Status

Verified against a real HHKB Hybrid JIS: `list`, `firmware-info`, `export` to both formats, `load` dry-run of
a real `.hks`, flash dry-run and wrong-model refusal; `load --confirm` (all 69 positions on both layers of the
active profile, read back correctly, 2026-11-27); `firmware-flash` from dmk's PFU channel (E0, updater found by
serial, E1–E3, restart; 2026-11-27). `firmware-flash` checks only the outer CRC and the model ID: a file with a
wrong inner CRC or a non-genuine nRF section passes and then leaves the keyboard in its updater at E3.

# openrealforce

The same CLI for **REALFORCE** (Topre R3-generation) keyboards, built from `../analysis/realforce-rc1-jis/`. Same
commands, same arguments, same output; what differs is below.

```
cargo build --release    # -> target/release/openrealforce
```

Tested on a real RC1 JIS (A0.12) and X1P (A1.13), 2026-12-20, including a same-version `firmware-flash` on each
(`../analysis/realforce-rc1-jis/same-version-reflash-20261220.md`). vrc1, the virtual RC1 that runs Topre's own A0.12
answers (`../analysis/realforce-rc1-jis/vrc1.md`), covers the rest. The RC1 US model's bootloader is still marked
UNVERIFIED in the output.

## Model support

Only the **REALFORCE RC1** (`0853:031a` JIS, `0853:031b` US) is supported for configuration and firmware. The
REALFORCE X1P (`0853:0322`) and other Topre keyboards (`0853:*`) are **detect-only**: they show in `list`, and the
other commands refuse them.

## Commands and what differs from openhhkb

| Command | On a REALFORCE |
|---|---|
| `list` | Same. |
| `firmware-info` | Model (`C1HJ0000`) and app firmware from command `02`. The protocol reports no revision, serial or bootloader version, and a REALFORCE has no HHKB mode or DIP switches, so those lines say so. Adds the app CRC (ROM block 191) and three status blocks (RAM 157–159). |
| `remap` | `--code` is a **16-bit** HID usage word (`0x0004`–`0x00E7` plain keys; `0xC0xx` consumer keys, `0x10xx` Topre actions, `0x1000` Fn need `--confirm`). `--position` is a slot of the 128 on keymap surface A; which physical key each slot is has **not been charted yet**. |
| `load` / `export` | `openhhkb-json` with 16-bit key words, `"surface": "A"` and no `dip_switch`/`sleep_setting`. `--format hks` is refused: it is the HHKB tool's format. HHKB files are refused too. |
| `firmware-flash` | `.rfb` files: checks the size, the `FMT2` footer, the outer and inner CRC-16s and the model tag (`C1HJ`/`C1HK` against the keyboard); dry-runs without `--confirm`. See below. |
| `firmware-recovery` | Not implemented: no recovery route is known for the RC1. |

### Writes

Keymap writes go to surface A only (normal layer ROM blocks 64–71, Fn layer 72–79). `remap` and `load` write the
changed 32-byte blocks with `C2`, then save with `C0 01` and read the blocks back. If a write fails they send
`C0 02`, which puts the saved keymap back. They never send `C0 05`: in A0.12 it resets surface A to the factory
keymap (some third-party tools call it "reload").

### Firmware

> [!CAUTION]
> Do not run `firmware-flash --confirm` on a real RC1 unless you accept losing the keyboard. Nobody has seen the
> RC1's bootloader run, `firmware-recovery` is not implemented, and no recovery route for an RC1 is known. To
> update a stock RC1, use REALFORCE CONNECT. A0.12 was still Topre's latest RC1 release on 2026-12-10.

`firmware-flash --confirm` follows REALFORCE CONNECT: `E0` to the application, which restarts into Topre's
bootloader about 5 s later; then `E1` (size and CRC-16 of the file after its first two bytes), `E2` (57-byte blocks;
each reply echoes the block number, which is checked) and `E3`, then it waits for the application to come back.
This has been tested with a same-version re-flash on a real RC1 JIS (A0.12) and X1P (A1.13). On both, the
bootloader kept the application's VID/PID. Other Topre updaters may use their own PID (the REALFORCE R3S updater
uses `0853:0313`). openrealforce accepts either, and stops if more than one candidate appears.

## Testing without a keyboard

`OPENREALFORCE_VIRTUAL` replaces USB with a command that speaks `../tools/responder/pipe.py`'s protocol, so every
command runs against vrc1 with no hardware:

```
export OPENREALFORCE_VIRTUAL="python3 tools/responder/pipe.py realforce-rc1-jis --fast"
target/release/openrealforce list
target/release/openrealforce remap --device 0 --layer normal --position 1 --code 0x0b
target/release/openrealforce firmware-flash --device 0 --input firmware/C1HJ_verA012.rfb --confirm
```

Add `--pid-updater 0x0313` to the pipe's command to test an updater that enumerates under its own PID; drop `--fast`
for the real delays.

Checked against vrc1 (2026-12-11): `list`, `firmware-info`, `export`, `remap` (plain, `--confirm` refusal and
write), `load` dry run and write, `hks` refusal, and `firmware-flash`: dry run, wrong model and flipped byte
refused, a full update with the updater under the same and under its own PID.
