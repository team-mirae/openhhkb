"""Reply rules for a virtual REALFORCE RC1 (JIS, C1HJ), "vrc1".

Two parts, kept apart on purpose:

- The application (Topre A0.12). Every reply here was read off Topre's own application running in
  tools/rc1-emu (2026-12-11), and tools/rc1-emu/difftest.py checks these rules against it, the ROM map's edit
  commands (C2 writes, C0 01 save, C0 02 revert, C0 05/06 keymap reset) included. The reads, a RAM remap and
  CONNECT's settings traffic have since been seen on a real RC1 through tools/passthrough (2026-12-19).
- The updater. Topre's bootloader (0x08000000-0x0800FFFF) is not in the .rfb, so its code has not been read. A0.12 in the
  emulator refuses E1-E3 and will not reach its main loop while E0's flag is set, so the receiver is in there. This part
  is a MODEL: the framing is REALFORCE CONNECT's (analysis/realforce-x1p-jp-tkl/connect-protocol.md), and the
  checks are the ones the .rfb container makes possible (CRC-16/MCRF4XX, the FMT2 footer's model tag). It accepts a
  genuine C1HJ .rfb and refuses anything else. A real RC1 took openrealforce's E1-E3 on 2026-12-20 (same-version
  A0.12, updater on 0853:031a), which fits this model; no update has been captured byte-for-byte through the proxy.

  request  AA AA <cmd> <param> <len> <data...>
  reply    55 55 <cmd> <status> 00 <len> <data...>
"""
import pathlib

VENDOR_IF = 2
SIZE = 64

HERE = pathlib.Path(__file__).resolve()
ROM_DEFAULTS = HERE.parents[3] / "analysis/realforce-rc1-jis/vrc1-rom-defaults.json"

MODEL = b"C1HJ0000"                              # 02 and ROM block 0 (A0.12 0x08027918)
APP_VERSION = bytes([0x0A, 0x00, 0x01, 0x02])    # A0.12, the application's own constant
ROM_BLOCKS, RAM_BLOCKS, BLOCK = 192, 161, 32

# The .rfb container (analysis/realforce-rc1-jis/firmware-analysis.md):
#   [0:2] outer CRC over [2:]   [2:4] inner CRC over [4:0x20004]   [4:0x20004] application, linked at 0x08010000
#   [0x20004] "FMT2"   [0x20010] model tag "C1HJ####"   [0x20018] version (4 B)
# CONNECT sends file[2:] (the stream): E1 carries len(stream) and its CRC, E2 the stream in 57-byte blocks.
STREAM_SIZE = 0x2001E
APP_SIZE = 0x20000

# C0 05 / C0 06 put keymap surface A (ROM 64-79) / B (80-95) back to the factory default; toprelinux calls them
# "reload keymap", but on A0.12 they drop unsaved and saved edits alike from RAM (flash keeps the saved ones).
KEYMAP_RESET = {0x05: range(64, 80), 0x06: range(80, 96)}

# A0.12: E0 arms a software timer of 500 ms and then calls NVIC_SystemReset. The main loop counts 125 us per TIM7
# event (1 ms = 8 events); 0.5 s in tools/rc1-emu. The 4.85 s seen before 2026-12-20 came from a main loop stalled by
# HAL timeouts on the missing fuel gauge and radio. Not timed on hardware (openrealforce allows 15 s).
E0_RESET_MS = 500


def crc16(data):
    """CRC-16/MCRF4XX (reflected 0x8408, init 0xFFFF): the same CRC as the HHKB .hfb and CONNECT's calcCRC."""
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc


def reply(cmd, data=b"", status=0x00):
    return (bytes([0x55, 0x55, cmd, status, 0x00, len(data)]) + bytes(data)).ljust(SIZE, b"\x00")


def refuse(cmd):
    """A0.12 answers a command it does not take with its own command byte and status 1 (the Hybrid uses 0x99)."""
    return reply(cmd, status=0x01)


def init(state):
    if "rom" in state:
        return
    rom = [bytearray(BLOCK) for _ in range(ROM_BLOCKS)]
    ram = [bytearray(BLOCK) for _ in range(RAM_BLOCKS)]
    if ROM_DEFAULTS.exists():
        import json
        d = json.loads(ROM_DEFAULTS.read_text())
        for k, v in d.get("rom", {}).items():
            rom[int(k)][:] = bytes.fromhex(v)
        for k, v in d.get("ram", {}).items():
            ram[int(k)][:len(bytes.fromhex(v))] = bytes.fromhex(v)
        state["ram_len"] = {int(k): len(bytes.fromhex(v)) for k, v in d.get("ram", {}).items()}
    else:
        rom[0][:] = MODEL + b"\xff" * (BLOCK - len(MODEL))
    state["rom"], state["ram"] = rom, ram
    state["flash"] = [bytearray(b) for b in rom]     # what C0 01 last saved
    state["factory"] = [bytes(b) for b in rom]       # what C0 05 / C0 06 restore
    state["running"] = "application"
    state["version"] = APP_VERSION
    state["boot_record"] = 0   # 0x08030800 record byte 2: 1 = E0 asked the bootloader for an update


def handle(iface, data, state):
    if iface != VENDOR_IF or len(data) < 5 or data[0:2] != b"\xaa\xaa":
        return []
    init(state)
    cmd, param, n = data[2], data[3], data[4]
    payload = bytes(data[5:5 + n])
    if state["running"] == "application":
        out = application(state, cmd, param, n, payload)
    else:
        out = updater(state, cmd, param, n, payload)
    return [(iface, r) for r in out]


def application(state, cmd, param, n, payload):
    if cmd == 0x01:  # appLaunchNotification
        return [reply(0x01)]
    if cmd == 0x02:  # getDeviceInfo: model (8 ASCII) + version (4 B)
        return [reply(0x02, MODEL + state["version"])]
    if cmd == 0xC0:  # general request; A0.12 acks every subcommand, these four change the ROM map
        sub = payload[0] if payload else None
        if sub == 0x01:    # RAM -> ROM: the edited map is written to flash and survives a restart
            state["flash"] = [bytearray(b) for b in state["rom"]]
        elif sub == 0x02:  # revert: the map is read back from flash
            state["rom"] = [bytearray(b) for b in state["flash"]]
        elif sub in KEYMAP_RESET:  # keymap surface back to its factory default (in RAM; flash is untouched)
            for blk in KEYMAP_RESET[sub]:
                state["rom"][blk][:] = state["factory"][blk]
        return [reply(0xC0)]
    if cmd == 0xC2:  # romWrite(block, data): edits the in-RAM copy of the map that C1 reads; C0 01 saves it
        if payload and payload[0] < ROM_BLOCKS:  # A0.12 acks a block >= 192 too; what that does is not modelled
            state["rom"][payload[0]][:] = (payload[1:] + bytes(BLOCK))[:BLOCK]  # a short write is zero-filled
        return [reply(0xC2)]
    if cmd == 0xC1:  # romRead(block)
        blk = payload[0] if payload else 0
        if blk >= ROM_BLOCKS:
            return [refuse(0xC1)]
        return [reply(0xC1, state["rom"][blk])]
    if cmd == 0xC3:  # ramRead(block): live data, lengths as A0.12 gives them
        blk = payload[0] if payload else 0
        if blk >= RAM_BLOCKS:
            return [refuse(0xC3)]
        k = state.get("ram_len", {}).get(blk, 24)
        return [reply(0xC3, state["ram"][blk][:k])]
    if cmd == 0xE0:  # enterFirmwareUpdateMode: boot record, ack, and a reset about 5 s later
        state["boot_record"] = 1
        restart(state, before=0.0 if state.get("fast") else E0_RESET_MS / 1000)
        return [reply(0xE0)]
    return [refuse(cmd)]  # E1-E3 and anything not taken: status 1


def restart(state, before=0.0):
    """NVIC_SystemReset, `before` seconds from now (the device keeps answering until then on hardware). MODEL: the bootloader stays in the updater while the boot record asks for an update (or the
    application is missing), and starts the application otherwise."""
    state.pop("update", None)
    state["rom"] = [bytearray(b) for b in state["flash"]]  # edits not saved with C0 01 are lost (emulated)
    to_updater = state["boot_record"] == 1 or state.get("app_crc_ok") is False
    state["running"] = "updater" if to_updater else "application"
    state["reenumerate"] = {"before": before, "after": 0.3 if state.get("fast") else 2.0,
                            "as": "updater" if to_updater else None}
    print(f"=== reset: back as the {state['running']}")


def updater(state, cmd, param, n, payload):
    """MODEL of Topre's bootloader, from CONNECT's update sequence. Unconfirmed: see the module docstring."""
    up = state.get("update")
    if cmd == 0x02:  # assumption: the updater identifies itself as the same model, version unknown
        return [reply(0x02, MODEL + state["version"])]
    if cmd == 0x01:
        return [reply(0x01)]
    if cmd == 0xE0:
        return [reply(0xE0)]
    if cmd == 0xE1:  # firmup start: size LE32 + CRC (LE32) of the stream CONNECT is about to send
        if len(payload) < 8:
            return [refuse(0xE1)]
        size = int.from_bytes(payload[0:4], "little")
        crc = int.from_bytes(payload[4:8], "little")
        if size != STREAM_SIZE:
            print(f"!!! E1: size {size} is not an RC1 stream ({STREAM_SIZE}): refused")
            return [refuse(0xE1)]
        state["update"] = {"size": size, "crc": crc, "stream": bytearray(), "next": 0}
        state["app_crc_ok"] = False  # the application area is erased
        print(f"!!! E1: size {size}, CRC {crc:#06x}; application area erased")
        return [reply(0xE1)]
    if cmd == 0xE2:  # firmup block: block LE16 + up to 57 bytes; the reply echoes the block number
        if up is None or len(payload) < 2:
            return [refuse(0xE2)]
        blk = int.from_bytes(payload[0:2], "little")
        if blk != up["next"]:
            print(f"!!! E2: block {blk}, expected {up['next']}: refused")
            return [reply(0xE2, payload[0:2], status=0x01)]
        up["stream"].extend(payload[2:])
        up["next"] += 1
        if len(up["stream"]) > up["size"]:
            return [reply(0xE2, payload[0:2], status=0x01)]
        return [reply(0xE2, payload[0:2])]
    if cmd == 0xE3:  # firmup end: check, install, reset
        if up is None:
            return [refuse(0xE3)]
        ok, why = check_stream(bytes(up["stream"]), up["crc"])
        if not ok:
            print(f"!!! E3: {why}: refused, still in the updater")
            state.pop("update", None)
            return [refuse(0xE3)]
        s = bytes(up["stream"])
        state["version"] = s[0x20016:0x2001A]
        state["boot_record"] = 0
        state["app_crc_ok"] = True
        state["installed"] = s[2:2 + APP_SIZE]
        print(f"=== E3 ok: {s[0x2000E:0x20016].decode('ascii', 'replace')} "
              f"{state['version'].hex(' ')} installed; resetting into the application")
        restart(state)
        return [reply(0xE3)]
    return [refuse(cmd)]


def check_stream(s, e1_crc):
    """The checks the container allows. Which of them Topre's bootloader really makes is not known yet."""
    if len(s) != STREAM_SIZE:
        return False, f"got {len(s)} B, expected {STREAM_SIZE}"
    if crc16(s) != e1_crc & 0xFFFF:
        return False, f"stream CRC {crc16(s):#06x} != E1's {e1_crc & 0xFFFF:#06x}"
    inner = int.from_bytes(s[0:2], "little")
    if crc16(s[2:2 + APP_SIZE]) != inner:
        return False, f"application CRC {crc16(s[2:2 + APP_SIZE]):#06x} != inner CRC {inner:#06x}"
    if s[0x20002:0x20006] != b"FMT2":
        return False, "no FMT2 footer"
    tag = s[0x2000E:0x20016].rstrip(b"#")
    if tag != MODEL[:4]:
        return False, f"model tag {tag!r} is not {MODEL[:4]!r}"
    return True, "ok"


def redact(iface, data):
    """Keep vendor firmware out of capture logs: drop the data bytes of E2 packets."""
    if iface == VENDOR_IF and data[:3] == b"\xaa\xaa\xe2":
        return bytes(data[:7])
    return data
