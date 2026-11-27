#!/usr/bin/env python3
"""Replay the requests of a passthrough capture (tools/passthrough, "out->real" / "real->in") against hybrid-emu and
compare the firmware's replies with the real keyboard's.

    replay.py --flash flash-128k.bin --eeprom eeprom-6k.bin analysis/hhkb-hybrid-jis/captures/<x>-passthrough.jsonl

The capture may come from another unit (other serial, firmware version, keymaps); differences in those fields are
expected. The serial is masked in the output.
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from hybrid_emu import Hybrid, load_images  # noqa: E402


def mask(b):
    b = bytearray(b)
    if b[:3] == b"\x55\x55\x02":
        b[30:46] = b"#" * 16
    return bytes(b).rstrip(b"\0").hex(" ") or "(empty)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flash", required=True)
    ap.add_argument("--eeprom", required=True)
    ap.add_argument("--app")
    ap.add_argument("capture")
    a = ap.parse_args()

    steps = []  # (request, [real replies])
    for line in open(a.capture):
        j = json.loads(line)
        if j.get("dir") == "out->real":
            steps.append((bytes.fromhex(j["hex"]), []))
        elif j.get("dir") == "real->in" and steps:
            steps[-1][1].append(bytes.fromhex(j["hex"]))

    emu = Hybrid(*load_images(a))
    emu.boot()
    emu.wait(1500)
    same = 0
    for req, real in steps:
        req = req[:64]
        cmd, chunk, n = req[2], req[3], req[4]
        got = emu.request(cmd, chunk, req[5:5 + n], replies=max(len(real), 1), timeout_ms=500)
        ok = [mask(r) for r in got] == [mask(r) for r in real]
        same += ok
        print(f"{'same' if ok else 'DIFF'}  {mask(req)[:47]}")
        if not ok:
            for r in real:
                print(f"    real      {mask(r)}")
            for r in got:
                print(f"    firmware  {mask(r)}")
    print(f"\n{same}/{len(steps)} requests answered identically")


if __name__ == "__main__":
    main()
