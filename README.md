<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/koil-on-ink.svg">
    <img src="brand/koil.svg" width="140" alt="Koil, the openhhkb mascot">
  </picture>
</p>

# openhhkb

Open-source tools for **HHKB** and **Topre REALFORCE** keyboards: two command-line remappers and updaters, the
reverse-engineering notes they are built on, and the emulators and proxies used to make those notes.

> [!WARNING]
> openhhkb is not affiliated with, nor is it endorsed by HHKB, PFU (a Fujitsu company), or Topre Corporation.
> You may void your warranty by using it. **Use at your own risk.**

> [!CAUTION]
> **Rolling release, experimental, not for normal users.** Read the code before you send anything to a keyboard. The
> official tools (HHKB Keymap Tool, REALFORCE CONNECT) may not be able to undo the damage.
>
> No recovery route is known for a REALFORCE RC1. A firmware update that fails part-way may leave it unusable.

## Contents

| Path | What it is |
|---|---|
| [`cli/`](cli/) | One Rust crate, two binaries with the same commands: `openhhkb` (HHKB) and `openrealforce` (REALFORCE) |
| [`analysis/`](analysis/) | Protocol, firmware and hardware notes, one folder per keyboard, each finding marked confirmed or not |
| [`tools/`](tools/) | Reverse-engineering tools: virtual keyboards, firmware emulators, a logging passthrough, a REALFORCE CONNECT ONLINE harness |
| [`brand/`](brand/) | The Koil mascot and coil mark, under their own licence ([BRAND.md](BRAND.md)) |

## Keyboards

| Keyboard | USB ID | CLI | Commands | Checked on a real keyboard |
|---|---|---|---|---|
| HHKB Professional Hybrid Type-S | `04fe:0022` | `openhhkb` | info, remap, load, export, firmware flash | All of them (JIS) |
| HHKB Professional Hybrid running [dmk](https://github.com/aroum/dmk) | `cafe:4014` | `openhhkb` | info, firmware flash | Both (JIS) |
| REALFORCE RC1 JIS | `0853:031a` | `openrealforce` | info, remap, load, export, firmware flash | Info, and a same-version firmware flash (A0.12). Remap, load and export only against a virtual RC1 |
| REALFORCE RC1 US | `0853:031b` | `openrealforce` | As the JIS model | None. Its bootloader has never been seen |
| REALFORCE X1P | `0853:0322` | `openrealforce` | info, firmware flash | Both: a same-version flash (A1.13) |
| HHKB Studio | `04fe:0015` | `openhhkb` | Detect only (`list`) | — |
| REALFORCE Compact | `0853:0200` | both | Detect only (`list`); it has no configuration channel | — |
| Other Topre devices | `0853:*` | `openrealforce` | Listed only; nothing is sent | — |

The HHKB Professional Hybrid and current REALFORCE keyboards share Topre's USB/HID stack: a vendor channel on
interface 2, the same request/reply framing, the same `E0`–`E3` firmware update and the same CRC-16 on their firmware
files (`.hfb`, `.rfb`). The HHKB Studio does not; its HID layout looks QMK-based.

Remapping an RC1 was confirmed on a real keyboard through REALFORCE CONNECT and the logging passthrough, not yet with
`openrealforce`, which has only remapped [vrc1](analysis/realforce-rc1-jis/vrc1.md), a virtual RC1 running Topre's own
A0.12 firmware in an emulator. Which key slot is which physical RC1 key is not fully charted. Per-command detail is in
[`cli/README.md`](cli/README.md#status).

## Build and run

```sh
cd cli
cargo build --release
./target/release/openrealforce list
./target/release/openrealforce firmware-info --device 0853:031a
```

Commands that write to a keyboard do a dry run unless given `--confirm`. Vendor firmware images (`.hfb`, `.rfb`) are
never committed; download them from PFU or Topre ([sources](tools/README.md#vendor-firmware)).

## Analysis

| Folder | Keyboard or topic |
|---|---|
| [`hhkb-hybrid-jis/`](analysis/hhkb-hybrid-jis/) | HHKB Professional Hybrid Type-S JIS: protocol, firmware, PFU's updater |
| [`hhkb-studio-jis/`](analysis/hhkb-studio-jis/) | HHKB Studio JIS: USB scan, report descriptors |
| [`realforce-rc1-jis/`](analysis/realforce-rc1-jis/) | REALFORCE RC1 JIS: firmware, vrc1, CONNECT captures, firmware re-flash |
| [`realforce-x1p-jp-tkl/`](analysis/realforce-x1p-jp-tkl/) | REALFORCE X1P JP TKL: CONNECT protocol, live reads, firmware re-flash |
| [`realforce-compact/`](analysis/realforce-compact/) | REALFORCE Compact: USB scan |
| [`firmware/`](analysis/firmware/) | HHKB Hybrid firmware: the `.hfb` container and CRC, MCU, PFU's updater, the `E0` handoff, emulation |
| [`keymap-tools/`](analysis/keymap-tools/) | Static analysis of the official keymap tools |

## Tools

| Tool | What it does |
|---|---|
| [`vhhkb/`](tools/vhhkb/) | Virtual HID keyboard in a throwaway macOS VM, so the official tools can talk to a fake keyboard |
| [`responder/`](tools/responder/) | Host-side answers for `vhhkb`: rules per keyboard, with every report logged |
| [`passthrough/`](tools/passthrough/) | Relays an official tool in the VM to the real keyboard; logs every report and blocks writes unless allowed |
| [`hybrid-emu/`](tools/hybrid-emu/) | Full-system emulator of the HHKB Hybrid: PFU firmware with USB, key matrix, Bluetooth link and EEPROM modelled |
| [`fw-emu/`](tools/fw-emu/) | Emulates the Hybrid's STM32L072 firmware for tracing |
| [`rc1-emu/`](tools/rc1-emu/) | Runs Topre's RC1 A0.12 firmware in an emulator (vrc1) and diff-tests it |
| [`realforce-read/`](tools/realforce-read/) | Read-only queries of a REALFORCE's vendor interface on Linux |
| [`connect-online/`](tools/connect-online/) | Drives REALFORCE CONNECT ONLINE headless against a virtual or proxied keyboard |
| [`keymap/`](tools/keymap/) | Reads and writes the HHKB keymap over the vendor protocol |
| [`static-re/`](tools/static-re/) | Scripts for static analysis of the official tools |

See [`tools/README.md`](tools/README.md) for setup and the safety rules each tool follows.

## Custom firmware

Custom firmware lives in its own repositories, built from the analysis here:

- **HHKB Professional Hybrid Type-S JIS:** [team-mirae/ikarosu](https://github.com/team-mirae/ikarosu)
- **HHKB Studio JIS:** [team-mirae/ikarosu-studio](https://github.com/team-mirae/ikarosu-studio) (in progress)
- **REALFORCE RC1 JIS:** [team-mirae/ikarosu-rc1](https://github.com/team-mirae/ikarosu-rc1) (in progress)

## Official tools

For everyday use:

- **HHKB Professional Hybrid Type-S:** [HHKB Professional Keymap Tool](https://happyhackingkb.com/download/)
- **HHKB Studio:** [HHKB Studio Keymap Tool](https://happyhackingkb.com/download/) ([manual](https://happyhackingkb.com/manual/studio/ug-us/en/ug/topic/keymaptool.html))
- **REALFORCE:** REALFORCE CONNECT ([downloads](https://www.realforce.co.jp/en/support/download/keyboard_win.html)),
  or [REALFORCE CONNECT ONLINE](https://realforce-connect.online/) in a browser with WebHID. Firmware updates go
  through REALFORCE CONNECT.

> [!NOTE]
> **Keyboards running ikarosu firmware.** openhhkb's remap, load, export and other normal features are written for
> the vendor firmware and will not work on a keyboard running ikarosu. To flash one, use the tools in the matching
> ikarosu repository ([ikarosu](https://github.com/team-mirae/ikarosu),
> [ikarosu-studio](https://github.com/team-mirae/ikarosu-studio),
> [ikarosu-rc1](https://github.com/team-mirae/ikarosu-rc1)) unless you have a good reason to use openhhkb's
> `firmware-flash`. The development tools in [`tools/`](tools/), such as the emulators and the logging passthrough,
> are still useful for experimenting with ikarosu.

## Licence

[CC0 1.0 Universal](LICENSE), dedicated to the public domain, except [`brand/`](brand/): the Koil mascot and coil mark
are © Mirae Research, usable unchanged for any purpose (commercial included, no credit needed) but not modifiable.
See [BRAND.md](BRAND.md).
