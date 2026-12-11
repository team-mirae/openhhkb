#!/usr/bin/env python3
"""vrc1 for the CONNECT ONLINE shim: a virtual REALFORCE RC1 (C1HJ, A0.12) on stdin/stdout.

stdin : "OUT <hex>"  one 64-byte output report from CONNECT ONLINE
stdout: "IN <hex>"   an input report back
        "RESET <before_s> <after_s> <product>"  the device drops off and comes back (E0, E3)
        "LOG <text>"
Modelled on openhhkb tools/responder/rules/realforce-rc1-jis.py (application replies match Topre's A0.12 in the
emulator), with ROM writes added: C2/C8 write a 32-byte block, C0 01 (Flush) commits. The bootloader part (E1-E3)
is a model. A firmware image that passes E3 is saved to fw/ so it can be checked and booted elsewhere.
"""
import os, sys, json, time, hashlib, pathlib
HERE = pathlib.Path(__file__).resolve().parent
MODEL = b"C1HJ0000"
ROM_BLOCKS, RAM_BLOCKS, BLOCK = 192, 161, 32
STREAM_SIZE, APP_SIZE = 0x2001E, 0x20000
E0_RESET_S = 4.85

def crc16(d):
    c = 0xFFFF
    for b in d:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0x8408 if c & 1 else c >> 1
    return c

def reply(cmd, data=b"", status=0):
    return (bytes([0x55, 0x55, cmd, status, 0, len(data)]) + bytes(data)).ljust(64, b"\0")

def emit(*a):
    print(*a, flush=True)

def log(t):
    emit("LOG", t)

d = json.load(open(HERE / "vrc1" / "vrc1-rom-defaults.json"))
rom = [bytearray(BLOCK) for _ in range(ROM_BLOCKS)]
ram = [bytearray(BLOCK) for _ in range(RAM_BLOCKS)]
for k, v in d["rom"].items(): rom[int(k)][:] = bytes.fromhex(v).ljust(BLOCK, b"\0")[:BLOCK]
# ROM 0xBF: the emulator leaves it zero, but CONNECT refuses a device whose bytes 2-3 (the FW CRC) are zero.
# The X1P holds 00 00 80 6a 00 00 00 08 there. vrc1 stores the running application's CRC (file[2:4]) the same
# way, and copies the X1P's 0x08 at byte 7 (CONNECT keeps that byte; its meaning is not known yet).
rom[0xBF][2:4] = (0xE7DA).to_bytes(2, "little"); rom[0xBF][7] = 0x08
for k, v in d["ram"].items(): ram[int(k)][:len(bytes.fromhex(v))] = bytes.fromhex(v)
ram_len = {int(k): len(bytes.fromhex(v)) for k, v in d["ram"].items()}
pending = {}                    # written but not flushed
S = {"running": "application", "version": bytes.fromhex(os.environ.get("VRC1_VERSION", "0a000102")), "boot_record": 0,
     "product": "REALFORCE C1H", "update": None}

def reset(before, to_updater):
    S["running"] = "updater" if to_updater else "application"
    S["update"] = None
    emit("RESET", before, 2.0, S["product"] if not to_updater else S["product"])
    log(f"reset: back as the {S['running']}")

def application(cmd, payload):
    if cmd == 0x01: return reply(0x01)
    if cmd == 0x02: return reply(0x02, MODEL + S["version"])
    if cmd == 0xC0:
        rid = payload[0] if payload else 0
        if rid == 1 and pending:
            for b, data in pending.items(): rom[b][:] = data
            log(f"C0 01 Flush: committed ROM blocks {sorted(pending)}")
            pending.clear()
        elif rid == 2 and pending:
            log(f"C0 02 Revert: dropped ROM blocks {sorted(pending)}"); pending.clear()
        else:
            log(f"C0 {rid:02x}")
        return reply(0xC0)
    if cmd in (0xC1, 0xC7):
        b = payload[0] if payload else 0
        if b >= ROM_BLOCKS: return reply(cmd, status=1)
        return reply(cmd, pending.get(b, rom[b]))
    if cmd in (0xC2, 0xC8):
        b = payload[0] if payload else 0
        if b >= ROM_BLOCKS or len(payload) != 1 + BLOCK: return reply(cmd, status=1)
        pending[b] = bytearray(payload[1:])
        return reply(cmd)
    if cmd == 0xC3:
        b = payload[0] if payload else 0
        if b >= RAM_BLOCKS: return reply(0xC3, status=1)
        return reply(0xC3, ram[b][:ram_len.get(b, 24)])
    if cmd == 0xE0:
        S["boot_record"] = 1
        reset(E0_RESET_S, True)
        return reply(0xE0)
    return reply(cmd, status=1)

def check(s, e1crc):
    if len(s) != STREAM_SIZE: return f"got {len(s)} B, expected {STREAM_SIZE}"
    if crc16(s) != e1crc & 0xFFFF: return f"stream CRC {crc16(s):#06x} != E1's {e1crc & 0xFFFF:#06x}"
    inner = int.from_bytes(s[0:2], "little")
    if crc16(s[2:2 + APP_SIZE]) != inner: return f"application CRC {crc16(s[2:2+APP_SIZE]):#06x} != {inner:#06x}"
    if s[0x20002:0x20006] != b"FMT2": return "no FMT2 footer"
    if s[0x2000E:0x20016].rstrip(b"#") != MODEL[:4]: return "wrong model tag"
    return None

def updater(cmd, payload):
    up = S["update"]
    if cmd in (0x01, 0xE0): return reply(cmd)
    if cmd == 0x02: return reply(0x02, MODEL + S["version"])
    if cmd == 0xE1:
        size = int.from_bytes(payload[0:4], "little"); crc = int.from_bytes(payload[4:8], "little")
        if size != STREAM_SIZE:
            log(f"E1 refused: size {size}"); return reply(0xE1, status=1)
        S["update"] = {"size": size, "crc": crc, "stream": bytearray(), "next": 0}
        log(f"E1: size {size}, CRC {crc:#06x}; application area erased")
        return reply(0xE1)
    if cmd == 0xE2:
        if up is None: return reply(0xE2, status=1)
        blk = int.from_bytes(payload[0:2], "little")
        if blk != up["next"]: return reply(0xE2, payload[0:2], status=1)
        up["stream"] += payload[2:]; up["next"] += 1
        if up["next"] % 500 == 0: log(f"E2 block {blk}")
        return reply(0xE2, payload[0:2])
    if cmd == 0xE3:
        if up is None: return reply(0xE3, status=1)
        s = bytes(up["stream"]); why = check(s, up["crc"])
        if why:
            log(f"E3 refused: {why}"); S["update"] = None; return reply(0xE3, status=1)
        img = crc16(s).to_bytes(2, "little") + s
        h = hashlib.sha256(img).hexdigest()
        out = HERE / "fw" / f"received-{time.strftime('%H%M%S')}.rfb"; out.write_bytes(img)
        i = s.find(b"\0\0\0C1H\0C1HJ")
        name = s[s.rfind(b"\0", 0, i) + 1:i].decode("ascii", "replace") if i > 0 else "?"
        S["version"] = s[0x20016:0x2001A]; S["product"] = name; S["boot_record"] = 0
        rom[0xBF][2:4] = s[0:2]
        log(f"E3 ok: {up['next']} blocks, image sha256 {h}, product string {name!r}, saved {out.name}")
        reset(0.3, False)
        return reply(0xE3)
    return reply(cmd, status=1)

for line in sys.stdin:
    parts = line.split()
    if len(parts) != 2 or parts[0] != "OUT": continue
    data = bytes.fromhex(parts[1])
    if data[:2] != b"\xaa\xaa": continue
    cmd, n = data[2], data[4]
    payload = data[5:5 + n]
    r = application(cmd, payload) if S["running"] == "application" else updater(cmd, payload)
    emit("IN", r.hex())
