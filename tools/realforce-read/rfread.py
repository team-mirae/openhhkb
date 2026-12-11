#!/usr/bin/env python3
"""Read-only queries to a REALFORCE's vendor interface (interface 2, /dev/hidrawN on Linux).

Sends only 02 (getDeviceInfo), C1 (romRead) and C3 (ramRead); anything else is refused by an assert.
Logs every report to a jsonl file. Used on 2026-12-11 against a real X1P JP TKL (A1.13).

usage: sudo rfread.py /dev/hidrawN OUT.jsonl [info|connect|rom|ram|all]
  connect: the reads CONNECT makes while connecting, in its order
  rom/ram: C1 blocks 0-191 / C3 blocks 0-160 (the ranges the RC1 A0.12 application answers)
"""
import os, sys, select, json, time
ALLOWED = {0x02, 0xC1, 0xC3}
dev, out = sys.argv[1], sys.argv[2]
what = sys.argv[3] if len(sys.argv) > 3 else "info"
fd = os.open(dev, os.O_RDWR)
log = open(out, "a")
t0 = time.monotonic()

def drain():
    while select.select([fd], [], [], 0.02)[0]:
        os.read(fd, 64)

def req(cmd, payload=b""):
    assert cmd in ALLOWED, f"command {cmd:#x} is not a read"
    pkt = (bytes([0xAA, 0xAA, cmd, 0x00, len(payload)]) + payload).ljust(64, b"\0")
    drain()
    os.write(fd, b"\0" + pkt)   # report ID 0: interface 2 has no report IDs
    log.write(json.dumps({"t": round(time.monotonic() - t0, 4), "dir": "out", "hex": pkt.hex()}) + "\n")
    end = time.monotonic() + 1.0
    while time.monotonic() < end:
        if select.select([fd], [], [], 0.05)[0]:
            r = os.read(fd, 64)
            log.write(json.dumps({"t": round(time.monotonic() - t0, 4), "dir": "in", "hex": r.hex()}) + "\n")
            if r[:3] == b"\x55\x55" + bytes([cmd]):
                return r
    log.write(json.dumps({"t": round(time.monotonic() - t0, 4), "event": f"timeout {cmd:02x}"}) + "\n")
    return None

def show(name, r):
    if r is None:
        print(name, "-> no reply"); return
    n = r[5]
    print(f"{name} -> status {r[3]} x {r[4]} len {n}: {r[6:6+n].hex(' ')}  {r[6:6+n].decode('ascii','replace')!r}")

if what in ("info", "all"):
    show("02", req(0x02))
if what == "connect":
    show("02", req(0x02))
    show("C1 [0x00]", req(0xC1, bytes([0])))
    show("C3 [0x9d]", req(0xC3, bytes([0x9d])))
    for a in [0xbf, 0x31] + list(range(0x40, 0x60)) + [0x2d] + list(range(0x07, 0x28)) + [0x30] + list(range(0x38, 0x40)):
        show(f"C1 [{a:#04x}]", req(0xC1, bytes([a])))
if what in ("rom", "all"):
    for b in range(192):
        r = req(0xC1, bytes([b])); show(f"C1 [{b}]", r)
        if r is None or r[3] != 0: break
if what in ("ram", "all"):
    for b in range(161):
        r = req(0xC3, bytes([b])); show(f"C3 [{b}]", r)
        if r is None or r[3] != 0: break
