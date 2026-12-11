# openhhkb

Scope: HHKB (PFU) and Topre REALFORCE keyboards. `openhhkb` speaks the HHKB Hybrid's protocol, `openrealforce`
Topre's REALFORCE protocol (`cli/README.md`). Notes live in `analysis/<keyboard>/` (index: `analysis/README.md`).

## Ground rule
Read-only until the protocol is understood. Never send reports, feature requests or control transfers to a
keyboard without the user's explicit OK. This holds for every keyboard, HHKB or REALFORCE.

- Write switches stay off unless the user has said yes for that session: `PASSTHROUGH_ALLOW_WRITES` /
  `PASSTHROUGH_ALLOW_FIRMWARE` (`tools/passthrough`), the `ALLOW_WRITES` file (`tools/connect-online`), and
  `--confirm` on the CLIs. Remove `ALLOW_WRITES` as soon as the approved write is done.
- Never flash a real REALFORCE without the user's explicit OK for that one flash, given after you have told them
  that its bootloader has not been seen running and no recovery route is known
  (`analysis/realforce-rc1-jis/vrc1.md`). Test firmware updates against vrc1 first.
- Never send `C0 05` or `C0 06` to a REALFORCE after a write: they reset keymap surface A or B to factory.
- Back up before any approved write (all 192 ROM blocks with `tools/realforce-read`, or the printed backup from
  `tools/keymap`), and read back afterwards.

## Vendor firmware
`.hfb` and `.rfb` files are PFU's and Topre's binaries. Keep them in the git-ignored `firmware/` and never commit
them or bytes copied from them. Logs that hold a real keyboard's settings stay out of git too (see `.gitignore`).

## macOS: Karabiner-Elements
Karabiner-Elements can open a keyboard exclusively (seize it). That locks out other programs, including the
official keymap tools and our own tooling, and changes what scans show about who has the device open.

Before doing anything with a keyboard on macOS (scans, listening, captures, running a keymap tool):

1. **Check** whether Karabiner is running and holding the device:
   - `pgrep -fl Karabiner-Core-Service`
   - `ioreg -w0 -l -r -n '<Product>@<locationID>' | grep -A6 Karabiner`: a client with `"ClientOpened"=Yes`
     means Karabiner has it open. Other clients showing `"ClientSeized"=Yes` means they are locked out.
   - `~/.config/karabiner/karabiner.json`: the selected profile's `devices` entry for the VID/PID, `"ignore": true/false`.
2. **Disable temporarily** for that device: set `"ignore": true` on its `devices` entry in the selected profile
   (Karabiner reloads the file on save; keep a backup first), or ask the user to toggle it in
   Karabiner-Elements → Devices. Re-check with `ioreg` that the Karabiner client shows `"ClientOpened"=No`.
3. **Restore** the previous setting when finished, unless it was already ignored before you started.
   Tell the user what you changed and that it was restored.

Note that a device may have several entries (keyboard / pointing device). Only touch the ones for the device in use.
