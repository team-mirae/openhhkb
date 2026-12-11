#!/usr/bin/env python3
"""A responder device on stdin/stdout instead of in the VM: lets a CLI talk to the virtual keyboard directly.

    OPENREALFORCE_VIRTUAL="python3 tools/responder/pipe.py realforce-rc1-jis --fast" openrealforce list

Same profiles and rules as responder.py, no VM and no HID: the client sends one JSON object per line and gets one back.

    {"op": "list"}                      -> {"present": true, "gen": 0, "vid": 2131, "pid": 794, "product": ..., "serial": ...}
    {"op": "req", "gen": 0, "hex": ...} -> {"ok": true, "replies": [hex, ...]}  (64-byte bodies, report ID dropped)
                                           {"ok": false, "error": "gone"}      (the device reset since `gen`)

A rule's state["reenumerate"] is played out in real time: the device stays for `before` seconds, is off the bus for
`after`, then comes back under the profile variant `as` with `gen` one higher, so old handles stop working as they
would on USB. --pid-updater overrides the updater variant's PID, to test a client against an updater that enumerates
under its own ID. Never talks to real hardware.
"""
import argparse, importlib.util, json, pathlib, sys, time

ROOT = pathlib.Path(__file__).resolve().parents[2]
HERE = pathlib.Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("device")
    ap.add_argument("--fast", action="store_true", help="skip the device's real delays (rules see state['fast'])")
    ap.add_argument("--pid-updater", type=lambda s: int(s, 0), help="PID the 'updater' variant enumerates under")
    ap.add_argument("--serial", default="", help="USB serial string to report (the profiles have none)")
    a = ap.parse_args()

    profile = json.loads((HERE / "profiles" / f"{a.device}.json").read_text())
    if a.pid_updater is not None:
        profile.setdefault("variants", {}).setdefault("updater", {})["pid"] = hex(a.pid_updater)
    spec = importlib.util.spec_from_file_location("rules", HERE / "rules" / f"{a.device}.py")
    rules = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rules)
    state = {"fast": a.fast}

    # The rules print their own notes; keep them off the reply channel.
    out_ch, sys.stdout = sys.stdout, sys.stderr

    dev = {"gen": 0, "variant": None, "off_at": None, "on_at": None, "next": None}

    def tick():
        now = time.monotonic()
        if dev["off_at"] is not None and now >= dev["off_at"]:
            dev["gen"] += 1
            dev["off_at"] = None
            print(f"[pipe] off the bus", file=sys.stderr)
        if dev["on_at"] is not None and dev["off_at"] is None and now >= dev["on_at"]:
            dev["variant"], dev["on_at"] = dev["next"], None
            print(f"[pipe] back as {dev['variant'] or 'default'}", file=sys.stderr)

    def present():
        return dev["off_at"] is not None or dev["on_at"] is None

    def identity():
        v = profile.get("variants", {}).get(dev["variant"], {}) if dev["variant"] else {}
        p = dict(profile, **v)
        return {"vid": int(p["vid"], 16), "pid": int(p["pid"], 16), "product": p.get("product", ""),
                "serial": a.serial}

    for line in sys.stdin:
        msg = json.loads(line)
        tick()
        if msg["op"] == "list":
            out = {"present": present(), "gen": dev["gen"], **identity()}
        elif msg["op"] == "req":
            if not present() or msg.get("gen") != dev["gen"]:
                out = {"ok": False, "error": "gone"}
            else:
                data = bytes.fromhex(msg["hex"])
                replies = rules.handle(2, data, state)
                re = state.pop("reenumerate", None)
                if re:
                    now = time.monotonic()
                    dev["off_at"] = now + re.get("before", 0.0)
                    dev["on_at"] = dev["off_at"] + re["after"]
                    dev["next"] = re.get("as")
                out = {"ok": True, "replies": [r.hex() for _, r in replies]}
        else:
            out = {"ok": False, "error": f"unknown op {msg['op']!r}"}
        out_ch.write(json.dumps(out) + "\n")
        out_ch.flush()


if __name__ == "__main__":
    main()
