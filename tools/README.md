# tools/

Tooling built while reverse-engineering the HHKB/Realforce configuration protocols. Everything defaults to
read-only / emulated; the one tool that can write to a real keyboard (`keymap/ set`) does so only when invoked
explicitly, with an on-screen backup, per the repo's ground rule.

| Directory | What it does |
|---|---|
| [`static-re/`](static-re/) | Scripts for static analysis of the official keymap-tool binaries (disassembly, string/literal extraction). Produced `analysis/keymap-tools/`. |
| [`vhhkb/`](vhhkb/) | Virtual HID keyboard: creates `IOHIDUserDevice`s inside a throwaway VM so an official tool talks to a fake keyboard. Driven over a line protocol. |
| [`responder/`](responder/) | Host-side driver for `vhhkb`: presents a device profile, logs every report, and answers with hot-reloaded per-device reply rules. |
| [`passthrough/`](passthrough/) | Logging HID passthrough: an official tool in the VM talks to the **real** keyboard on the host, every report logged, with writes/firmware-flash blocked by default. |
| [`fw-emu/`](fw-emu/) | Emulate the Hybrid's STM32L072 (Cortex-M0+) main MCU under Unicorn and run the firmware image, for tracing/analysis (no USB or Topre models — not a working keyboard). |
| [`hybrid-emu/`](hybrid-emu/) | Full-system emulator of the Hybrid: PFU's own firmware (flash dump or official `.hfb`) on a developer's **EEPROM dump**, with USB, key matrix, nRF link and EEPROM writes modelled. Byte-exact against a real keyboard's EEPROM; also backs vhhkb (`responder/rules/hhkb-hybrid-jis-emu.py`). |
| [`keymap/`](keymap/) | Read or write the Hybrid keymap over the vendor protocol (via `passthrough/hidbridge`), replicating the official tool's full per-profile apply sequence. `read` is safe; `set` is an explicit-OK config write. |
| [`connect-online/`](connect-online/) | Topre's REALFORCE CONNECT ONLINE in headless Chrome with a WebHID shim, against the virtual RC1 or a logging proxy to a real Realforce (firmware commands always refused, writes behind a switch). |

Typical setups:

- **Emulate a keyboard for an official tool** → `responder/` (which launches `vhhkb/` in the VM). Replies come from
  `responder/rules/<device>.py`.
- **Let an official tool talk to the real firmware on a dumped EEPROM** → `responder/` with the
  `hhkb-hybrid-jis-emu` profile (rules backed by `hybrid-emu/`).
- **Proxy the real keyboard to a tool, read-only** → `passthrough/` (which also launches `vhhkb/`), with
  `hidbridge` opening the physical device on the host.
- **Read or change the real keymap directly** → `keymap/` (drives the device through `passthrough/hidbridge`).

Custom firmware is not part of this repository: it was built in
[team-mirae/ikarosu](https://github.com/team-mirae/ikarosu).

Some tools (`fw-emu/`, `hybrid-emu/`) read PFU's official firmware images from the git-ignored `../firmware/`.
They are vendor binaries: **never commit them**. Download them from PFU:

| File | Model | Version | Source |
|---|---|---|---|
| `HHKB820_FW_JP_A249.hfb` | HHKB Professional HYBRID (Type-S) JIS, PD-KB820* | A2.49 | https://origin.pfultd.com/downloads/hhkb/HHKB820_FW_JP_A249.hfb (listed only on https://happyhackingkb.com/jp/download/) |
| `HHKB800_FW_A048.hfb` | HHKB Professional HYBRID (Type-S) US/blank, PD-KB800* | A0.48 | https://origin.pfultd.com/downloads/hhkb/HHKB800_FW_A048.hfb |
| `PD-ID120_B209_JP.bin` | HHKB Studio JIS, PD-ID120B | B2.09 | https://origin.pfultd.com/downloads/hhkbstudio/fw/PD-ID120_B209_JP.bin |
| `PD-ID100_B009_US.bin` | HHKB Studio US, PD-ID100B | B0.09 | https://origin.pfultd.com/downloads/hhkbstudio/fw/PD-ID100_B009_US.bin |
