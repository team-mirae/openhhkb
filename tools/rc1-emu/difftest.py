#!/usr/bin/env python3
"""Check the vrc1 responder rules against Topre's own RC1 application running in the emulator.

    python3 difftest.py --rfb ../../firmware/C1HJ_verA012.rfb            # compare
    python3 difftest.py --rfb ../../firmware/C1HJ_verA012.rfb --dump     # also write the vrc1 ROM/RAM defaults

Boots A0.12, waits out its Bluetooth bring-up, sends every application command the rules answer (01, 02, C0, all
192 ROM blocks, all 161 RAM blocks, commands it refuses, E0), and compares each reply byte for byte with what the
rules give. Then it checks that E0 resets the board about 5 s later with the update flag set in the boot record.

--dump writes analysis/realforce-rc1-jis/vrc1-rom-defaults.json (gitignored: it is data read out of Topre's
firmware), which the rules load so that vrc1 answers ROM/RAM reads exactly as A0.12 does.
"""
import argparse, importlib.util, json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import rc1_emu as E

RULES = ROOT / "tools/responder/rules/realforce-rc1-jis.py"
DEFAULTS = ROOT / "analysis/realforce-rc1-jis/vrc1-rom-defaults.json"
REFUSED = (0x03, 0x05, 0x10, 0x99, 0xE1, 0xE2, 0xE3)


def load_rules():
    spec = importlib.util.spec_from_file_location("rc1_rules", RULES)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rfb", required=True)
    ap.add_argument("--dump", action="store_true")
    a = ap.parse_args()

    m = E.RC1(E.load_app(open(a.rfb, "rb").read()))
    m.stand_in_bootloader = True
    m.boot()
    m.wait(6500)

    seq = [(0x01, b""), (0x02, b""), (0xC0, b"")]
    seq += [(0xC1, bytes([b])) for b in range(192)]
    seq += [(0xC3, bytes([b])) for b in range(161)]
    seq += [(c, b"") for c in REFUSED]
    got = []
    for cmd, p in seq:
        r = m.request(cmd, 0, p)
        got.append(r[0] if r else None)

    if a.dump:
        rom = {str(b): got[3 + b][6:6 + got[3 + b][5]].hex() for b in range(192)}
        ram = {str(b): got[195 + b][6:6 + got[195 + b][5]].hex() for b in range(161)}
        DEFAULTS.write_text(json.dumps({"source": "A0.12 in tools/rc1-emu, fresh settings", "rom": rom, "ram": ram}, indent=0))
        print(f"wrote {DEFAULTS.relative_to(ROOT)}")

    rules = load_rules()
    st = {"fast": True}
    bad = 0
    for (cmd, p), g in zip(seq, got):
        want = rules.handle(2, bytes([0xAA, 0xAA, cmd, 0, len(p)]) + p, st)
        w = want[0][1] if want else None
        if cmd == 0xC3 and not DEFAULTS.exists():   # live RAM: without the dump only the length can match
            same = g is not None and w is not None and g[:6] == w[:6]
        else:
            same = g == w
        if not same:
            bad += 1
            print(f"DIFF {cmd:02X} {p.hex()}: firmware {g[:16].hex(' ') if g else None}  rules {w[:16].hex(' ') if w else None}")
    print(f"application: {len(seq) - bad}/{len(seq)} replies match")

    t0 = m.now
    r = m.request(0xE0)
    w = rules.handle(2, bytes([0xAA, 0xAA, 0xE0, 0, 0]), st)[0][1]
    print("E0:", "match" if r and r[0] == w else f"DIFF firmware {r[0][:8].hex(' ') if r else None} rules {w[:8].hex(' ')}")
    m.run(8_000_000, until=lambda: m.halted)
    dt = (m.now - t0) / 1e3
    ok_reset = m.halted == "updater" and abs(dt - rules.E0_RESET_MS) < 500
    print(f"E0 reset: {'ok' if ok_reset else 'DIFF'}: reset {dt:.0f} ms after E0 (rules {rules.E0_RESET_MS}), "
          f"update flag {'set' if m.update_requested() else 'clear'}; rules now run the {st['running']}")
    bad += (r[0] != w if r else 1) + (not ok_reset) + (st["running"] != "updater")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
