#!/usr/bin/env python3
"""Live key-sensor reads from a REALFORCE RC1 (A0.12) over hidbridge (macOS). Read-only.

Sends only 02 (getDeviceInfo) and C3 (ramRead); anything else is refused by an assert. Every reply is logged to a
jsonl file with a host timestamp. C3 block n is the key with key number n + 1 (docs/spec/calibration.md in
ikarosu-rc1): word 0 high byte = pressed, word 1 = raw ADC count, word 2 = rest, word 3 = span (big-endian).

usage: rflive.py OUT.jsonl one SLOT SECONDS      poll one key as fast as the channel allows
       rflive.py OUT.jsonl all SECONDS [SLOTS]   cycle through the populated keys, print every press/release
       rflive.py OUT.jsonl rate                  time 200 reads (how fast the vendor channel answers)
"""
import json, subprocess, sys, time

ALLOWED = {0x02, 0xC3}
HB = "/Users/themrsung/Projects/openhhkb/tools/passthrough/hidbridge"
POPULATED = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27,
             29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55,
             56, 57, 59, 60, 63, 64, 65, 66, 67, 69, 75, 78, 82, 83, 88, 109, 111, 112, 113, 114, 115, 116, 117, 118,
             119, 120, 121, 122]

out = open(sys.argv[1], "a")
mode = sys.argv[2]
p = subprocess.Popen([HB, "0853", "031a", "2"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
line = p.stdout.readline().strip()
if not line.startswith("READY"):
    sys.exit(f"bridge: {line}")
t0 = time.monotonic()


def req(cmd, payload=b""):
    assert cmd in ALLOWED, hex(cmd)
    pkt = (bytes([0xAA, 0xAA, cmd, 0x00, len(payload)]) + payload).ljust(64, b"\0")
    p.stdin.write(f"W {pkt.hex()}\n"); p.stdin.flush()
    end = time.monotonic() + 2
    while time.monotonic() < end:
        l = p.stdout.readline().strip()
        if l.startswith("R "):
            r = bytes.fromhex(l[2:])
            if r[:3] == b"\x55\x55" + bytes([cmd]):
                return r
        elif l.startswith("ERR"):
            sys.exit(l)
    sys.exit(f"timeout on {cmd:#04x} {payload.hex()}")


def key(slot):
    r = req(0xC3, bytes([slot]))
    w = [int.from_bytes(r[6 + 2 * i:8 + 2 * i], "big") for i in range(12)]
    rec = {"t": round(time.monotonic() - t0, 4), "slot": slot, "st": w[0] >> 8, "rt": w[0] & 0xFF,
           "raw": w[1], "rest": w[2], "span": w[3]}
    if w[4:] != [280, 420, 560, 700, 840, 980, 1120, 1260]:
        rec["k"] = w[4:]
    out.write(json.dumps(rec) + "\n")
    return rec


info = req(0x02)
out.write(json.dumps({"t": 0, "info": info.hex(), "mode": sys.argv[2:]}) + "\n")
if mode == "rate":
    s = time.monotonic()
    for i in range(200):
        key(POPULATED[i % len(POPULATED)])
    print(f"{(time.monotonic() - s) / 200 * 1000:.2f} ms per read")
elif mode == "one":
    slot, secs = int(sys.argv[3]), float(sys.argv[4])
    lo = hi = None; n = 0; prev = None
    while time.monotonic() - t0 < secs:
        r = key(slot); n += 1
        lo = r["raw"] if lo is None else min(lo, r["raw"]); hi = r["raw"] if hi is None else max(hi, r["raw"])
        if prev is not None and r["st"] != prev:
            print(f"{r['t']:8.3f} {'PRESS  ' if r['st'] else 'release'} raw {r['raw']} rest {r['rest']} span {r['span']}", flush=True)
        prev = r["st"]
    print(f"{n} reads, raw {lo}..{hi}")
elif mode == "all":
    secs = float(sys.argv[3])
    slots = [int(x) for x in sys.argv[4].split(",")] if len(sys.argv) > 4 else POPULATED
    state = {}; peak = {}
    while time.monotonic() - t0 < secs:
        for s in slots:
            r = key(s)
            peak[s] = max(peak.get(s, 0), r["raw"] - r["rest"])
            if s in state and r["st"] != state[s]:
                print(f"{r['t']:8.3f} slot {s:3d} {'PRESS  ' if r['st'] else 'release'} raw {r['raw']} rest {r['rest']} "
                      f"d {r['raw'] - r['rest']} span {r['span']}", flush=True)
            state[s] = r["st"]
    print("peak delta per slot:", json.dumps(peak))
p.stdin.write("Q\n"); p.stdin.flush(); p.wait(timeout=5)
