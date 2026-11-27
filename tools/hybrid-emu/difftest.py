#!/usr/bin/env python3
"""Differential test: the virtual Hybrid used by vhhkb (tools/responder/rules/hhkb-hybrid-jis.py) against PFU's real
firmware running in hybrid-emu on a developer's dumps. Same requests, replies compared byte for byte.

    difftest.py --flash flash-128k.bin --eeprom eeprom-6k.bin

The responder is given the dump's identity (type, revision, serial, sleep setting, DIP switches) first, so only
behaviour is compared. The serial is masked in the output.
"""
import argparse
import importlib.util
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from hybrid_emu import Hybrid, load_images  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]


def load_responder(path=None):
    spec = importlib.util.spec_from_file_location("rules", path or ROOT / "tools/responder/rules/hhkb-hybrid-jis.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ascii_at(ee, off, n):
    return ee[off:off + n].split(b"\0")[0].decode("ascii", "replace")


def requests(modes):
    """(label, cmd, chunk, payload, expected replies)"""
    out = [
        ("01 start", 0x01, 0, b"\x00", 1),
        ("01 len 0", 0x01, 0, b"", 1),
        ("01 chunk 1", 0x01, 1, b"\x00", 1),
        ("02 info", 0x02, 0, b"", 1),
        ("02 len 1", 0x02, 0, b"\x00", 1),
        ("04 confirm", 0x04, 0, b"", 1),
        ("04 len 1", 0x04, 0, b"\x00", 1),
        ("05 dipsw", 0x05, 0, b"", 1),
        ("05 chunk 1", 0x05, 1, b"", 1),
        ("06 mode", 0x06, 0, b"", 1),
        ("07 len 0", 0x07, 0, b"", 1),
        ("09 sleep", 0x09, 0, b"", 1),
        ("09 len 1", 0x09, 0, b"\x00", 1),
        ("00", 0x00, 0, b"", 1),
        ("0a", 0x0A, 0, b"", 1),
        ("33", 0x33, 0, b"", 1),
        ("85", 0x85, 0, b"", 1),
        ("88", 0x88, 0, b"", 1),
        ("e0 len 1", 0xE0, 0, b"\x00", 1),
        ("e4 len 1", 0xE4, 0, b"\x00", 1),
        ("d0 len 1", 0xD0, 0, b"\x00", 1),
        ("e1", 0xE1, 0, bytes(8), 1),
        ("e2", 0xE2, 0, bytes(10), 1),
        ("e3", 0xE3, 0, b"", 1),
        ("e5", 0xE5, 0, b"", 1),
        ("e6", 0xE6, 0, b"", 1),
        ("e7", 0xE7, 0, b"", 1),
        ("ff", 0xFF, 0, b"", 1),
    ]
    for mode in modes:
        for fn in (0, 1):
            out.append((f"87 mode {mode:#04x} fn {fn}", 0x87, 0, bytes([mode, fn]), 3))
    out += [
        ("87 len 0", 0x87, 0, b"", 3),
        ("87 len 1", 0x87, 0, b"\x01", 3),
        ("87 chunk 1", 0x87, 1, b"\x01\x00", 3),
        ("08 sleep 60", 0x08, 0, b"\x3c", 1),
        ("09 after 08", 0x09, 0, b"", 1),
        ("08 sleep 30", 0x08, 0, b"\x1e", 1),
    ]
    return out


# Commands with lasting effects: each list runs on a freshly booted board.
STAGES = [
    ("03 (bare)", [("03", 0x03, 0, b"", 1), ("87 mode 1 fn 0 after 03", 0x87, 0, b"\x01\x00", 3),
                   ("09 after 03", 0x09, 0, b"", 1)]),
    ("E5 nRF update", [("e5 len 8", 0xE5, 0, bytes(8), 1), ("e6 after e5", 0xE6, 0, bytes(4), 1),
                       ("02 after e5", 0x02, 0, b"", 1), ("e7 after e5", 0xE7, 0, b"", 1)]),
    ("D0", [("d0", 0xD0, 0, b"", 1), ("02 after d0", 0x02, 0, b"", 1)]),
    ("E4", [("e4", 0xE4, 0, b"", 1), ("02 after e4", 0x02, 0, b"", 1)]),
    ("E0 -> Bank 1 updater", [
        ("e0", 0xE0, 0, b"", 1),
        ("upd 01 len 1", 0x01, 0, b"\x00", 1), ("upd 01 len 0", 0x01, 0, b"", 1), ("upd 01 chunk 1", 0x01, 1, b"\x00", 1),
        ("upd 02", 0x02, 0, b"", 1), ("upd 02 len 1", 0x02, 0, b"\x00", 1), ("upd 03", 0x03, 0, b"", 1),
        ("upd 04", 0x04, 0, b"", 1), ("upd 05", 0x05, 0, b"", 1), ("upd 06", 0x06, 0, b"", 1),
        ("upd 07 len 1", 0x07, 0, b"\x01", 1), ("upd 07 len 0", 0x07, 0, b"", 1), ("upd 08", 0x08, 0, b"\x1e", 1),
        ("upd 09", 0x09, 0, b"", 1), ("upd 87", 0x87, 0, b"\x01\x00", 3), ("upd 33", 0x33, 0, b"", 1),
        ("upd e2 before e1", 0xE2, 0, bytes(10), 1), ("upd e3 before e1", 0xE3, 0, b"", 1),
        ("upd e4", 0xE4, 0, b"", 1), ("upd e1 len 0", 0xE1, 0, b"", 1),
        ("upd e1", 0xE1, 0, bytes(8), 1), ("upd 02 after e1", 0x02, 0, b"", 1),
        ("upd e2 #0", 0xE2, 0, bytes(59), 1), ("upd e2 #1", 0xE2, 0, bytes(59), 1),
        ("upd e3 bad crc", 0xE3, 0, b"", 1)]),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flash", required=True)
    ap.add_argument("--eeprom", required=True)
    ap.add_argument("--app")
    ap.add_argument("-v", action="store_true", help="print matching replies too")
    ap.add_argument("--rules", help="another rules file to compare (default: responder/rules/hhkb-hybrid-jis.py)")
    a = ap.parse_args()
    flash, ee = load_images(a)

    rules = load_responder(a.rules)
    rules.TYPE_NUMBER = ascii_at(ee, 0x310, 20)
    rules.REVISION = ascii_at(ee, 0x324, 4)
    rules.SERIAL = ascii_at(ee, 0x328, 16)
    rules.BOOT_VERSION = ee[0x1330:0x1334]
    state = {"fast": True}
    rules.init(state)
    state["eeprom"]["app_version"] = ee[0x1338:0x133C]
    state["sleep"] = ee[0x520]

    def fresh():
        e = Hybrid(flash, ee)
        e.boot()
        e.wait(1500)
        return e

    def fresh_state():
        st = {"fast": True}
        rules.init(st)
        st["eeprom"]["app_version"] = ee[0x1338:0x133C]
        st["sleep"] = ee[0x520]
        st["dipsw"] = [1, 0, 0, 0, 1, 0]
        return st

    emu = fresh()
    state = fresh_state()

    def mask(r):
        r = bytearray(r)
        if r[:3] == b"\x55\x55\x02":
            r[30:46] = b"#" * 16
        return bytes(r)

    def show(r):
        r = r.rstrip(b"\0")
        return r.hex(" ") if r else "(nothing)"

    same = diff = 0
    plan = [("harmless", requests([0, 1, 2, 3, 0x10, 0x11, 0x12, 0x13]))] + STAGES
    for stage, reqs in plan:
        if stage != "harmless":
            emu, state = fresh(), fresh_state()
        print(f"--- {stage}")
        for label, cmd, chunk, payload, n in reqs:
            req = bytes([0xAA, 0xAA, cmd, chunk, len(payload)]) + payload
            before = emu.eeprom()
            resets = emu.resets
            try:
                want = [mask(r) for r in emu.request(cmd, chunk, payload, replies=n, timeout_ms=300)]
            except TimeoutError as e:
                want = [f"({e})".encode()]
            emu.wait(300)
            after = emu.eeprom()
            fx = [f"{0x08080000 + i:#x}={after[i]:02x}" for i in range(len(after)) if after[i] != before[i]]
            if emu.resets != resets:
                fx.append("RESET")
                emu.run(5_000_000, until=lambda: emu.usb.host.state == "configured")
                emu.wait(1500)
            got = [mask(r) for _, r in rules.handle(2, req.ljust(64, b"\0"), state)]
            side = f"   firmware side effects: {' '.join(fx[:12])}{' ...' if len(fx) > 12 else ''} ({len(fx)})" if fx else ""
            if want == got:
                same += 1
                if a.v or side:
                    print(f"  same  {label:<22} {' | '.join(show(r) for r in want)}")
                    if side:
                        print(side)
                continue
            diff += 1
            print(f"DIFF  {label:<22}")
            print(f"   firmware  {' | '.join(show(r) for r in want) or '(nothing)'}")
            print(f"   responder {' | '.join(show(r) for r in got) or '(nothing)'}")
            if side:
                print(side)
    print(f"\n{same} same, {diff} different")


if __name__ == "__main__":
    main()
