#!/usr/bin/env python3
"""Flash an .rfb into vrc1 (the responder rules for a virtual RC1) the way REALFORCE CONNECT does, with no VM.

    python3 vrc1_flash.py ../../firmware/C1HJ_verA012.rfb [more.rfb/.hfb ...]
    python3 vrc1_flash.py --cases ../../firmware/C1HJ_verA012.rfb ../../firmware/C1HK_verA012.rfb

CONNECT's sequence (analysis/realforce-x1p-jp-tkl/connect-protocol.md): 02, E0, wait for the device to come back,
E1 (size + CRC of file[2:]), E2 in 57-byte blocks, E3, then 02 again. --cases adds the refusals: the other layout's
file, a corrupted byte, a truncated file, and E1 sent to the application. Nothing here reaches a real keyboard.
"""
import argparse, importlib.util, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
RULES = ROOT / "tools/responder/rules/realforce-rc1-jis.py"


def load_rules():
    spec = importlib.util.spec_from_file_location("rc1_rules", RULES)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class VRC1:
    def __init__(self, rules):
        self.r, self.st = rules, {"fast": True}

    def req(self, cmd, payload=b""):
        out = self.r.handle(2, bytes([0xAA, 0xAA, cmd, 0, len(payload)]) + payload, self.st)
        self.st.pop("reenumerate", None)   # the host sees it go and come back
        d = out[0][1]
        return d[3], d[6:6 + d[5]]

    def info(self):
        s, d = self.req(0x02)
        return f"{d[:8].decode('ascii', 'replace')} {d[8:12].hex(' ')} ({self.st['running']})"


def flash(rules, data, label):
    v = VRC1(rules)
    print(f"--- {label}: {len(data)} B")
    print("  02  ->", v.info())
    s, _ = v.req(0xE0)
    print("  E0  -> status", s, "| now", v.st["running"])
    e = data[2:]
    s, _ = v.req(0xE1, len(e).to_bytes(4, "little") + rules.crc16(e).to_bytes(4, "little"))
    print("  E1  -> status", s)
    if s:
        return v, False
    blocks = [e[i:i + 57] for i in range(0, len(e), 57)]
    for n, b in enumerate(blocks):
        s, d = v.req(0xE2, n.to_bytes(2, "little") + b)
        if s or int.from_bytes(d[:2], "little") != n:
            print(f"  E2 #{n} -> status {s}, echo {d[:2].hex()}")
            return v, False
    print(f"  E2  -> {len(blocks)} blocks acked")
    s, _ = v.req(0xE3)
    print("  E3  -> status", s)
    print("  02  ->", v.info())
    return v, s == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--cases", action="store_true")
    a = ap.parse_args()
    rules = load_rules()
    results = []
    for f in a.files:
        data = pathlib.Path(f).read_bytes()
        _, ok = flash(rules, data, pathlib.Path(f).name)
        results.append((pathlib.Path(f).name, ok))
    if a.cases:
        good = pathlib.Path(a.files[0]).read_bytes()
        bad = bytearray(good); bad[0x1234] ^= 0x01
        results.append(("one flipped byte", flash(rules, bytes(bad), "one flipped byte")[1]))
        results.append(("truncated", flash(rules, good[:-57], "truncated by 57 B")[1]))
        v = VRC1(rules)
        s, _ = v.req(0xE1, (0x2001E).to_bytes(4, "little") + bytes(4))
        print(f"--- E1 to the application -> status {s}")
        results.append(("E1 to the application", s == 0))
    print("\nresult:")
    for name, ok in results:
        print(f"  {'accepted' if ok else 'refused '}  {name}")


if __name__ == "__main__":
    main()
