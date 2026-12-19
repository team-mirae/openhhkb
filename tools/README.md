# tools/

Tooling built while reverse-engineering the HHKB and Topre REALFORCE configuration protocols. Everything defaults to
read-only or emulated. The tools that can write to a real keyboard do so only when asked explicitly: `keymap/ set`
(prints a backup first), `passthrough/` with its write switches, and `connect-online/` in proxy mode with its
`ALLOW_WRITES` file. Firmware commands to a real keyboard are blocked by default everywhere here. Per the repo's
ground rule ([`../CLAUDE.md`](../CLAUDE.md)), none of these is turned on without the keyboard owner's OK.

## Shared (HHKB and REALFORCE)

| Directory | What it does |
|---|---|
| [`vhhkb/`](vhhkb/) | Virtual HID keyboard: creates `IOHIDUserDevice`s inside a throwaway macOS VM so an official tool talks to a fake keyboard. Presents any profile from `responder/`, HHKB or REALFORCE. |
| [`responder/`](responder/) | Host-side driver for `vhhkb`: presents a device profile, logs every report, and answers with hot-reloaded per-device reply rules. `pipe.py` serves the same rules on stdin/stdout for the CLIs. |
| [`passthrough/`](passthrough/) | Logging HID passthrough: an official tool in the VM talks to the **real** keyboard on the host, every report logged, with config writes and firmware commands blocked by default. Used with the HHKB Hybrid and the REALFORCE X1P. |
| [`static-re/`](static-re/) | Scripts for static analysis of the official HHKB keymap-tool binaries (disassembly, string and literal extraction). Produced `analysis/keymap-tools/`. |

## HHKB

| Directory | What it does |
|---|---|
| [`fw-emu/`](fw-emu/) | Emulate the Hybrid's STM32L072 (Cortex-M0+) main MCU under Unicorn and run the firmware image, for tracing and analysis (no USB or Topre key sensing: not a working keyboard). |
| [`hybrid-emu/`](hybrid-emu/) | Full-system emulator of the Hybrid: PFU's own firmware (flash dump or official `.hfb`) on a developer's **EEPROM dump**, with USB, key matrix, nRF link and EEPROM writes modelled. Byte-exact against a real keyboard's EEPROM; also backs vhhkb (`responder/rules/hhkb-hybrid-jis-emu.py`). |
| [`keymap/`](keymap/) | Read or write the Hybrid keymap over the vendor protocol (via `passthrough/hidbridge`), replicating the official tool's full per-profile apply sequence. `read` is safe; `set` is an explicit-OK config write. |

## REALFORCE

| Directory | What it does |
|---|---|
| [`rc1-emu/`](rc1-emu/) | Emulator of the RC1's STM32L433 that runs Topre's A0.12 application from the official `.rfb`, and the checks that tie vrc1 (`responder/rules/realforce-rc1-jis.py`) to it. Never talks to a real keyboard. |
| [`realforce-read/`](realforce-read/) | Read-only queries (`02`, `C1`, `C3`) to a real REALFORCE's vendor interface on Linux; any other command is refused. |
| [`connect-online/`](connect-online/) | Topre's REALFORCE CONNECT ONLINE in headless Chrome with a WebHID shim, against the virtual RC1 or a logging proxy to a real REALFORCE (firmware commands always refused, writes behind a switch). |
| [`sensing-compare/`](sensing-compare/) | Drives the key sensing of HHKB Hybrid A2.49, RC1 A0.12 and ikarosu-rc1 in their emulators with the same synthetic typing (travel model, noise, drift) and measures actuation, release, latency and chatter. Write-up: [analysis/sensing-comparison.md](../analysis/sensing-comparison.md). |

## Typical setups

- **Emulate a keyboard for an official tool** → `responder/` (which launches `vhhkb/` in the VM). Replies come from
  `responder/rules/<device>.py`. Devices: `hhkb-hybrid-jis`, `hhkb-studio-jis`, `realforce-rc1-jis` (vrc1),
  `realforce-x1p-jp-tkl`.
- **Let an official tool talk to the real HHKB firmware on a dumped EEPROM** → `responder/` with the
  `hhkb-hybrid-jis-emu` profile (rules backed by `hybrid-emu/`).
- **Proxy a real keyboard to an official tool, read-only** → `passthrough/` (which also launches `vhhkb/`), with
  `hidbridge` opening the physical device on the host. For REALFORCE CONNECT ONLINE on Linux without a VM,
  `connect-online/` in proxy mode does the same.
- **Run a CLI against a virtual keyboard** → `OPENREALFORCE_VIRTUAL` with `responder/pipe.py`
  ([`../cli/README.md`](../cli/README.md#testing-without-a-keyboard)).
- **Read a real REALFORCE's config map and live key sensors without writing** → `realforce-read/`.
- **Read or change the real HHKB Hybrid keymap directly** → `keymap/` (drives the device through
  `passthrough/hidbridge`), or `openhhkb` in [`../cli/`](../cli/).

Custom firmware is not part of this repository. HHKB firmware is built in
[team-mirae/ikarosu](https://github.com/team-mirae/ikarosu) (Hybrid) and
[team-mirae/ikarosu-studio](https://github.com/team-mirae/ikarosu-studio) (Studio).

## Vendor firmware

Some tools (`fw-emu/`, `hybrid-emu/`, `rc1-emu/`) and the CLI examples read the official firmware images from the
git-ignored `../firmware/`. They are vendor binaries: **never commit them**. Download them from PFU or Topre:

| File | Model | Version | Source |
|---|---|---|---|
| `HHKB820_FW_JP_A249.hfb` | HHKB Professional HYBRID (Type-S) JIS, PD-KB820* | A2.49 | https://origin.pfultd.com/downloads/hhkb/HHKB820_FW_JP_A249.hfb (listed only on https://happyhackingkb.com/jp/download/) |
| `HHKB800_FW_A048.hfb` | HHKB Professional HYBRID (Type-S) US/blank, PD-KB800* | A0.48 | https://origin.pfultd.com/downloads/hhkb/HHKB800_FW_A048.hfb |
| `PD-ID120_B209_JP.bin` | HHKB Studio JIS, PD-ID120B | B2.09 | https://origin.pfultd.com/downloads/hhkbstudio/fw/PD-ID120_B209_JP.bin |
| `PD-ID100_B009_US.bin` | HHKB Studio US, PD-ID100B | B0.09 | https://origin.pfultd.com/downloads/hhkbstudio/fw/PD-ID100_B009_US.bin |
| `C1HJ_verA012.rfb` | REALFORCE RC1 JIS, C1HJ* | A0.12 | Topre's A0.12 page: https://www.realforce.co.jp/en/support/download/firmware/keyboard_win/RC1/A012/ |
| `C1HK_verA012.rfb` | REALFORCE RC1 US, C1HK* | A0.12 | the same page |

The SHA-256 of both RC1 files is in
[`../analysis/realforce-rc1-jis/firmware-analysis.md`](../analysis/realforce-rc1-jis/firmware-analysis.md).
