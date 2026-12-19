# openhhkb

An open-source hardware remapper for **HHKB** and **Topre REALFORCE** keyboards, built from reverse engineering of
their configuration protocols.

> [!WARNING]
> openhhkb is not affiliated with, nor is it endorsed by HHKB, PFU (a Fujitsu company), or Topre Corporation. It is
> an independent project which attempts to create an open-source hardware remapper.
>
> You may void your warranty by using openhhkb. **Use at your own risk.**

> [!CAUTION]
> **Dangerous rolling release** — always verify the code you are running before sending anything to your keyboard.
> It is not guaranteed that the official tools (HHKB Keymap Tool, REALFORCE CONNECT) can recover the damage done!
>
> **REALFORCE support has never run on a real REALFORCE RC1.** `openrealforce` has only been tested against a
> virtual RC1. Nobody has seen the RC1's bootloader run, and no recovery route for an RC1 is known: a failed
> firmware update may leave the keyboard unusable.

## Status

This project is based on reverse engineering of the keyboards' configuration protocols. It is experimental, very
risky, and **not recommended for normal users**. Nothing here is stable yet.

## Why HHKB and REALFORCE

Topre builds the HHKB Professional line for PFU. The HHKB Professional Hybrid and current REALFORCE keyboards share
Topre's USB/HID stack: the same vendor channel on interface 2, the same request/reply framing, the same `E0`–`E3`
firmware update flow and the same CRC-16 on their firmware files (`.hfb` / `.rfb`). The HHKB Studio is the
exception: its HID layout looks QMK-based and it speaks a different protocol. The evidence is in
[`analysis/`](analysis/).

## Supported keyboards

| Keyboard | USB ID | CLI | Support | Tested on |
|---|---|---|---|---|
| HHKB Professional Hybrid Type-S | `04fe:0022` | `openhhkb` | Full: info, remap, load, export, firmware flash | Real keyboard (JIS) |
| HHKB Professional Hybrid running [dmk](https://github.com/aroum/dmk) | `cafe:4014` | `openhhkb` | Info and firmware flash only | Real keyboard (JIS) |
| HHKB Studio | `04fe:0015` | `openhhkb` | Detect only (`list`) | — |
| REALFORCE RC1 (JIS / US) | `0853:031a` / `0853:031b` | `openrealforce` | Full: info, remap, load, export, firmware flash. Everything after `E0` in a firmware update is **unverified** | Virtual RC1 only |
| REALFORCE X1P | `0853:0322` | both | Detect only (`list`) | — |
| RealForce Compact | `0853:0200` | both | Detect only (`list`); it has no configuration channel | — |
| Any other Topre PID | `0853:*` | `openrealforce` | Listed (possibly a keyboard's updater); nothing is sent to it | — |

The HHKB Hybrid commands were checked on a real keyboard ([`cli/README.md`](cli/README.md#status)). For the RC1,
every reply `openrealforce` relies on was checked only against vrc1, a virtual RC1 that answers as Topre's own A0.12
firmware does in an emulator ([`analysis/realforce-rc1-jis/vrc1.md`](analysis/realforce-rc1-jis/vrc1.md)). Which
key slot is which physical key on the RC1 has not been charted yet.

## What's here

| Path | Contents |
|---|---|
| [`cli/`](cli/) | `openhhkb` (HHKB) and `openrealforce` (REALFORCE): one Rust crate, two binaries with the same commands |
| [`analysis/`](analysis/) | Protocol, firmware and hardware notes per keyboard, marked by what is confirmed and what is not |
| [`tools/`](tools/) | Reverse-engineering tools: virtual keyboards, emulators that run the vendor firmware, a logging passthrough, a REALFORCE CONNECT ONLINE harness |

Build both CLIs with `cargo build --release` in `cli/`.

Vendor firmware images (`.hfb`, `.rfb`) are never committed. Download them from PFU or Topre (sources in
[`tools/README.md`](tools/README.md#vendor-firmware)).

## Custom firmware

Custom firmware is built in separate repositories, from the protocol and firmware analysis done here. It is not part
of openhhkb.

- **HHKB Professional Hybrid Type-S JIS:** [team-mirae/ikarosu](https://github.com/team-mirae/ikarosu)
- **HHKB Studio JIS:** [team-mirae/ikarosu-studio](https://github.com/team-mirae/ikarosu-studio) (in progress)

No custom firmware for a REALFORCE keyboard has been published.

## Official tools

For everyday use, use the official tools:

- **HHKB Studio:** [HHKB Studio Keymap Tool](https://happyhackingkb.com/download/) ([manual](https://happyhackingkb.com/manual/studio/ug-us/en/ug/topic/keymaptool.html))
- **HHKB Professional Hybrid Type-S:** [HHKB Professional Keymap Tool](https://happyhackingkb.com/download/)
- **REALFORCE:** REALFORCE CONNECT ([downloads](https://www.realforce.co.jp/en/support/download/keyboard_win.html)),
  or [REALFORCE CONNECT ONLINE](https://realforce-connect.online/) in a browser with WebHID

The two HHKB tools are available for Windows and macOS on the official download page; the two keyboards use different
tools. REALFORCE firmware updates are applied through REALFORCE CONNECT.

## License

[CC0 1.0 Universal](LICENSE) — dedicated to the public domain.

Except [`brand/`](brand/): the Koil mascot and coil mark are © Mirae Research, usable unchanged for any purpose (commercial included, no credit needed) but not modifiable. See [BRAND.md](BRAND.md).
