# openhhkb CLI

An open remapper / updater for HHKB and Realforce (Topre) keyboards, built from this repo's
protocol reverse-engineering. Rust, talks the vendor HID protocol directly (no official tool).

```
cargo build --release    # -> target/release/openhhkb
```

## Design

- **Stateless.** Every command carries its own `--device` and all options; there is no config file
  or remembered selection.
- **Multi-device aware.** Several keyboards (different or similar models) can be connected at once.
  `list` shows them; `--device` selects one by index, `vid:pid`, or `serial:<serial>`.
- **Model support.** Only the **HHKB Hybrid** (`04fe:0022`) is fully supported for configuration and
  firmware. HHKB Studio and Realforce are **detect-only** in this version (they appear in `list`;
  config/firmware commands refuse them).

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
