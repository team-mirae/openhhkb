"""engineer.py STOCK.rfb OUT.rfb : stock C1HJ A0.12 with the USB product string renamed to TEAMMIRAE C1H, both CRCs redone."""
import sys
def crc16(d):   # CRC-16/MCRF4XX
    c = 0xFFFF
    for b in d:
        c ^= b
        for _ in range(8): c = (c >> 1) ^ 0x8408 if c & 1 else c >> 1
    return c
f = bytearray(open(sys.argv[1], "rb").read())
OLD, NEW = b"REALFORCE C1H\x00\x00\x00C1H\x00", b"TEAMMIRAE C1H\x00\x00\x00C1H\x00"
i = f.find(OLD); assert i > 0 and f.find(OLD, i + 1) < 0
f[i:i + len(NEW)] = NEW
f[2:4] = crc16(f[4:4 + 0x20000]).to_bytes(2, "little")
f[0:2] = crc16(f[2:]).to_bytes(2, "little")
open(sys.argv[2], "wb").write(f)
