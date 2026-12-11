#!/usr/bin/env python3
"""Logging proxy from the CONNECT ONLINE shim to a real REALFORCE's vendor interface (/dev/hidrawN). Run as root.

Same stdin/stdout protocol as vrc1_backend.py. Guards, whatever CONNECT sends:
  - E0-E3 (firmware update) never reach the keyboard: refused with status 1.
  - C2/C8 (ROM writes) and C0 (Flush/Revert/Reload requests) reach it only while the file ALLOW_WRITES exists
    next to this script; otherwise they are answered with a synthetic ack and logged as BLOCKED.
  - 01, 02, C1, C3, C7 pass through.
"""
import os, sys, select, threading, pathlib
HERE = pathlib.Path(__file__).resolve().parent
dev = sys.argv[1]
fd = os.open(dev, os.O_RDWR)
lock = threading.Lock()

def emit(*a):
    with lock:
        print(*a, flush=True)

def reader():
    while True:
        if select.select([fd], [], [], 0.5)[0]:
            r = os.read(fd, 64)
            emit("IN", r.hex())
threading.Thread(target=reader, daemon=True).start()

def ack(cmd, status=0):
    return bytes([0x55, 0x55, cmd, status, 0, 0]).ljust(64, b"\0")

for line in sys.stdin:
    p = line.split()
    if len(p) != 2 or p[0] != "OUT": continue
    data = bytes.fromhex(p[1])
    cmd = data[2] if data[:2] == b"\xaa\xaa" else None
    if cmd in (0xE0, 0xE1, 0xE2, 0xE3):
        emit("LOG", f"REFUSED {cmd:02x}: firmware commands never go to the real keyboard")
        emit("IN", ack(cmd, 1).hex()); continue
    if cmd in (0xC0, 0xC2, 0xC8) and not (HERE / "ALLOW_WRITES").exists():
        emit("LOG", f"BLOCKED {cmd:02x} (writes off): {data[:5 + data[4]].hex()}")
        emit("IN", ack(cmd).hex()); continue
    if cmd in (0xC0, 0xC2, 0xC8):
        emit("LOG", f"WRITE {cmd:02x} sent to the keyboard: {data[:5 + data[4]].hex()}")
    os.write(fd, b"\0" + data)
