#!/usr/bin/env python3
"""Package a firmware body into a loadable .hfb by prepending the CRC-16 header.

The .hfb format is: [CRC-16 LE, 2 bytes] + body, where CRC-16 (reflected, poly 0x8408,
init 0xFFFF) is computed over the body. The official keymap tool verifies this outer CRC; the keyboard's
updater gets it in E1 but never checks it (it checks the inner CRC below at E3). See analysis/firmware/hfb-checksum.md.

    python3 gen/pack_hfb.py <body.bin> <out.hfb>

The body must already be the full image-after-the-2-CRC-bytes, including the model/version footer
(e.g. "AHJX01" followed directly by the 4 version bytes, 0A 02 04 09 = A2.49) that the tool checks.
Building that body from our own firmware image is a separate step (needs the exact footer offset/padding the bootloader expects).

Update 2026-11-26: the body also starts with a 2-byte inner CRC (same algorithm) over the 64 KB STM32 image
at file[4:0x10004], and must carry the vendor nRF52832 section; this script does NOT compute the inner CRC.
The Hybrid Type-S JIS container is 282,672 bytes. Layout in analysis/firmware/hfb-checksum.md.
"""
import sys


def hfb_crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc & 0xFFFF


def pack(body: bytes) -> bytes:
    crc = hfb_crc16(body)
    return bytes([crc & 0xFF, (crc >> 8) & 0xFF]) + body


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    body = open(sys.argv[1], "rb").read()
    out = pack(body)
    open(sys.argv[2], "wb").write(out)
    print(f"wrote {sys.argv[2]}: {len(out)} bytes, CRC {out[0] | out[1] << 8:#06x}")
