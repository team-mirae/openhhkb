"""Reply rules for vhhkb backed by the real firmware: every request goes to PFU's own code running in
tools/hybrid-emu on a developer's dumps, and the firmware's replies go back to the official tool.

    HHKB_EMU_FLASH=.../flash-128k.bin HHKB_EMU_EEPROM=.../eeprom-6k.bin \\
        python3 tools/responder/responder.py hhkb-hybrid-jis-emu

Optional: HHKB_EMU_SAVE=<path> writes the emulated EEPROM there after every request that changed it (never
over the input dump). HHKB_EMU_APP=<.hfb> instead of HHKB_EMU_FLASH runs the application without Bank 1.

The responder needs unicorn (pip install unicorn). Vendor images are read from the given paths only; nothing is
bundled or logged (E2 data is redacted as in the plain rules).
"""
import os
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "hybrid-emu"))
from hybrid_emu import Hybrid  # noqa: E402

VENDOR_IF = 2
MAX_CATCH_UP_S = 2.0  # emulated time advanced between requests, at most (keeps the nRF heartbeat alive)


def _load():
    flash_path, app_path = os.environ.get("HHKB_EMU_FLASH"), os.environ.get("HHKB_EMU_APP")
    ee_path = os.environ.get("HHKB_EMU_EEPROM")
    if not ee_path or not (flash_path or app_path):
        raise RuntimeError("set HHKB_EMU_EEPROM and HHKB_EMU_FLASH (or HHKB_EMU_APP)")

    class A:
        flash, app, eeprom = flash_path, app_path, ee_path
    from hybrid_emu import load_images
    emu = Hybrid(*load_images(A))
    emu.boot()
    emu.wait(2500)
    print(f"=== hybrid-emu: booted from {pathlib.Path(ee_path).name}", file=sys.stderr)
    return emu


def redact(iface, data):
    if iface == VENDOR_IF and data[:3] == b"\xaa\xaa\xe2":
        return bytes(data[:7])
    return data


def handle(iface, data, state):
    if iface != VENDOR_IF or len(data) < 5 or data[:2] != b"\xaa\xaa":
        return []
    emu = state.get("emu")
    if emu is None:
        emu = state["emu"] = _load()
        state["wall"] = time.monotonic()
    now = time.monotonic()
    emu.wait(min(now - state["wall"], MAX_CATCH_UP_S) * 1000)
    state["wall"] = now

    cmd, chunk, n = data[2], data[3], data[4]
    expect = 3 if cmd == 0x87 else 1
    before_resets, before_ee = emu.resets, emu.eeprom()
    try:
        replies = emu.request(cmd, chunk, bytes(data[5:5 + n]), replies=expect,
                              timeout_ms=20000 if cmd == 0xE1 else 500)
    except TimeoutError as e:
        print(f"--- {e}", file=sys.stderr)
        replies = []

    if cmd in (0xE0, 0xE3, 0xE4) and replies and replies[0][3] == 0:  # acked: the reset follows the ack
        emu.run(15_000_000, until=lambda: emu.resets != before_resets)
    if emu.resets != before_resets:  # the firmware reset itself: re-enumerate like the real board
        emu.run(10_000_000, until=lambda: emu.usb.host.state == "configured")
        updater = emu.vtor < 0x08010000  # Bank 1 kept running: PFU's updater
        state["reenumerate"] = {"after": 0.3 if state.get("fast") else 2.0, "as": "updater" if updater else None}
        print(f"=== firmware reset: back as the {'updater' if updater else 'application'}", file=sys.stderr)

    save = os.environ.get("HHKB_EMU_SAVE")
    if save and emu.eeprom() != before_ee:
        if pathlib.Path(save).resolve() == pathlib.Path(os.environ["HHKB_EMU_EEPROM"]).resolve():
            print("--- HHKB_EMU_SAVE is the input dump: not overwriting it", file=sys.stderr)
        else:
            pathlib.Path(save).write_bytes(emu.eeprom())
    return [(VENDOR_IF, r) for r in replies]
