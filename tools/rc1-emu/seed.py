#!/usr/bin/env python3
"""Seed the emulated RC1's settings flash from a local read-only dump, so that A0.12 in the emulator reports the
model, factory calibration, APC maps and keymap of the unit the dump was read from.

    from seed import seeded_flash
    flash = seeded_flash(load_app(rfb), "../../firmware/rc1-dump-20261220-004522.json")

    python3 seed.py --rfb C1HJ_verA012.rfb --dump ../../firmware/rc1-dump-....json   # self-check, prints counts only

The dump (`openrealforce` C1 blocks 0-191, git-ignored) is read at run time and never written anywhere. The flash
pages are rebuilt by inverting A0.12's C1 block table (ikarosu-rc1 docs/spec/flash-layout.md, "ROM blocks"):

- the identity page (0x08030000) from blocks 0, 1, 3 and 55. Block 2 holds the unit's serial number: it is never
  read from the dump; the page gets PLACEHOLDER instead, so block 2 of the seeded keyboard differs from the dump;
- both settings banks (0x08032000, 0x08039000) from A0.12's own freshly formatted bank, overwritten with every
  settings byte that a C1 block carries, then given a sequence number and their CRC-16/MCRF4XX;
- the boot record (0x08030800) from block 191 and the small journal (0x08031000) from block 190.

Bank bytes that no C1 block carries keep A0.12's factory values. The APC map blocks (46, 47, 136, 137) carry one
bit per key; the bank byte behind it is set to 0 or 1.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rc1_emu as E  # noqa: E402

ID, BOOT, SJ = 0x30000, 0x30800, 0x31000
BANKS, BANK_SIZE = (0x32000, 0x39000), 0x7000
PLACEHOLDER = b"00000000"   # stands in for the unit number (identity bytes 96-127)
SERIAL_BLOCK = 2


def crc16(data):
    """CRC-16/MCRF4XX (reflected 0x8408, init 0xFFFF)."""
    c = 0xFFFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0x8408 if c & 1 else c >> 1
    return c


def slot(fields):
    """A 32-byte journal slot: the given bytes, marker 0x03 at byte 30, byte 31 = NOT of the sum of bytes 0-30."""
    s = bytearray(32)
    s[:len(fields)] = fields
    s[30] = 0x03
    s[31] = ~sum(s[:31]) & 0xFF
    return bytes(s)


def R(k):
    return 0x2800 + 0x80 * (k - 1)


def load_dump(path):
    """The dump's C1 blocks as {n: 32 bytes}, without block 2 (the serial number never leaves the file)."""
    d = json.load(open(path))
    rom = {}
    for k, v in d["rom"].items():
        n = int(k)
        if n == SERIAL_BLOCK:
            continue
        b = bytes.fromhex(v)
        rom[n] = b[6:38] if len(b) >= 38 and b[:3] == b"\x55\x55\xc1" else b[:32]
    return rom


def apply_settings(S, rom):
    """Write every bank byte that a C1 block carries (flash-layout.md, "ROM blocks") into bank image S."""
    def be16(off, b, i):
        S[off], S[off + 1] = b[i + 1], b[i]

    if 4 in rom:
        for p in range(16):
            S[0x104 + 8 * p] = rom[4][2 * p]
    for blk, base in ((5, 0x100), (6, 0x102)):
        if blk in rom:
            for p in range(16):
                be16(base + 8 * p, rom[blk], 2 * p)
    if 7 in rom:
        S[0x003] = rom[7][0]
    for n in range(8):
        if 8 + 4 * n in rom:
            S[0x800 + 0xC0 * n:0x810 + 0xC0 * n] = rom[8 + 4 * n][:16]
        for m in range(3):
            b = rom.get(9 + 4 * n + m)
            if b:
                for j in range(16):
                    be16(0x820 + 0xC0 * n + 2 * (16 * m + j), b, 2 * j)
    for i in range(5):
        if 40 + i in rom:
            S[0x020 + 32 * i:0x040 + 32 * i] = rom[40 + i]
    if 45 in rom:
        for i in range(16):
            S[0x180 + 8 * i], S[0x181 + 8 * i] = rom[45][2 * i], rom[45][2 * i + 1]
    for e, blk in enumerate((46, 47, 136, 137)):
        b = rom.get(blk)
        if b:
            for i in range(16):
                for bit in range(8):
                    k = 8 * i + bit + 1
                    S[R(k) + 8 * e + 1] = (b[i] >> bit) & 1
                    S[R(k) + 8 * e + 2] = (S[R(k) + 8 * e + 2] & ~1) | ((b[16 + i] >> bit) & 1)
    if 48 in rom:
        S[0x001] = rom[48][0]
        for e in range(4):
            S[R(1) + 8 * e + 3] = rom[48][16 + e]
    for blk, off in ((49, 0x002), (50, 0x0C0), (51, 0x0C1), (52, 0x0E0), (53, 0x005)):
        if blk in rom:
            S[off] = rom[blk][0]
    if 54 in rom:
        S[0x0E1:0x0E4] = rom[54][:3]
    for e, first in enumerate((56, 60, 138, 142)):
        for q in range(4):
            b = rom.get(first + q)
            if b:
                for j in range(32):
                    S[R(32 * q + j + 1) + 8 * e] = b[j]
    for first, f in ((64, 0x20), (72, 0x22), (80, 0x28), (88, 0x2A), (146, 0x30), (154, 0x32), (162, 0x38), (170, 0x3A)):
        for q in range(8):
            b = rom.get(first + q)
            if b:
                for j in range(16):
                    be16(R(16 * q + j + 1) + f, b, 2 * j)
    if 191 in rom:
        S[0x000] = rom[191][4]
        S[0x200] = rom[191][8]


def identity_page(rom):
    page = bytearray(b"\xff" * 0x800)
    page[0:32] = rom[0]
    page[32:64] = rom[1]
    page[64:96] = rom[3]
    page[96:128] = PLACEHOLDER.ljust(32, b"\0")
    b55 = rom[55]
    page[128], page[130], page[131] = b55[0], b55[1], 0
    page[132:144] = b55[2:14]
    return bytes(page)


def formatted_flash(app_flash, ms=1500):
    """Flash after A0.12's first start on blank settings: it formats both banks with its factory values."""
    m = E.RC1(app_flash)
    m.boot()
    m.wait(ms)
    return bytearray(m.uc.mem_read(0x08000000, E.FLASH_SIZE))


def seeded_flash(app_flash, dump_path, formatted=None):
    rom = load_dump(dump_path)
    fl = formatted if formatted is not None else formatted_flash(app_flash)
    fl = bytearray(fl)
    S = bytearray(fl[BANKS[0]:BANKS[0] + BANK_SIZE])
    apply_settings(S, rom)
    for seq, base in ((1, BANKS[0]), (0, BANKS[1])):
        S[0x6FFD] = seq
        c = crc16(S[:0x6FFE])
        S[0x6FFE], S[0x6FFF] = c & 0xFF, c >> 8
        fl[base:base + BANK_SIZE] = S
    fl[ID:ID + 0x800] = identity_page(rom)
    fl[BOOT:BOOT + 0x800] = b"\xff" * 0x800
    if 191 in rom:
        b = rom[191]
        fl[BOOT:BOOT + 32] = slot(bytes([b[3], b[2], b[0]]))
    fl[SJ:SJ + 0x800] = b"\xff" * 0x800
    if 190 in rom and rom[190][:5] != b"\xff" * 5:
        fl[SJ:SJ + 32] = slot(rom[190][:5])
    return bytes(fl)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rfb", required=True)
    ap.add_argument("--dump", required=True)
    a = ap.parse_args()
    app = E.load_app(open(a.rfb, "rb").read())
    m = E.RC1(seeded_flash(app, a.dump))
    m.boot()
    m.wait(1000)
    rom = load_dump(a.dump)
    same = [n for n in rom if m.request(0xC1, 0, bytes([n]))[0][6:38] == rom[n]]
    diff = sorted(set(rom) - set(same))
    model = m.request(0x02)[0]
    print(f"02: model {model[6:12].decode(errors='replace')!r}")
    print(f"C1: {len(same)}/{len(rom)} blocks equal to the dump (block {SERIAL_BLOCK} not compared)"
          + (f"; differing: {diff}" if diff else ""))


if __name__ == "__main__":
    main()
