"""Reply rules for a virtual HHKB Professional Hybrid Type-S (JIS), faithful to the real keyboard.

Two firmwares answer on the vendor interface (2), as on the real board:

- the application (Bank 2, A2.49), which runs normally;
- PFU's updater (Bank 1), a second complete keyboard firmware that takes over after E0 and receives E1-E3.

Sources, in order of weight: replies captured from a real keyboard through tools/passthrough (2026-11-17), firmware
installs on a real PD-KB820 (2026-11-27), and static analysis of the A2.49 application and of Bank 1
(analysis/firmware/e0-handoff.md, analysis/firmware/bank1-updater.md). Anything not confirmed there is marked
"guess" below.

Framing: request  AA AA <cmd> <chunk> <len> <payload...>          (64 B, no report ID)
         reply    55 55 <cmd> <status> <chunk> <len> <payload...>  (64 B, zero-padded; status 0 ok, 1 error)

Unless the responder runs with --fast, the keyboard's own delays are kept: the restart after E0 and E3, the
updater's ~13 s before it answers E1, and the nRF52832's acknowledgement of each Bluetooth-firmware block.
"""

import json
import pathlib
import time

VENDOR_IF = 2
SIZE = 64

FACTORY = pathlib.Path(__file__).resolve().parents[3] / "analysis/hhkb-hybrid-jis/factory-keymap.json"

# The identity a real unit keeps in data EEPROM (0x08080310 type, 0x08080324 revision, 0x08080328 serial). Type and
# revision are a real unit's (passthrough capture); the serial is made up.
TYPE_NUMBER = "PD-KB820BS"
REVISION = "A7"
SERIAL = "VHHKB0000000001"
APP_VERSION = bytes([0x0A, 0x02, 0x04, 0x09])   # A2.49, the latest application
BOOT_VERSION = bytes([0x0B, 0x02, 0x02, 0x06])  # B2.26, Bank 1 as found on real units

STM32_STREAM = 2 + 0x10000  # E2 data: inner CRC (2 B) + the 64 KB Bank 2 image, then the nRF section
NRF_FIRST_BLOCK = 1150      # the updater's E2 count from which packets go to the nRF52832 (Bank 1, 0x8000480)


def pad(b):
    return bytes(b) + bytes(SIZE - len(b))


def reply(cmd, payload=b"", chunk=0x00, status=0x00):
    return pad([0x55, 0x55, cmd, status, chunk, len(payload)] + list(payload))


def error(cmd):
    return reply(cmd, status=0x01)


def unknown():
    """Both firmwares answer a command they don't handle with command byte 0x99, status 1."""
    return error(0x99)


def ascii_field(s, n):
    return s.encode("ascii")[:n].ljust(n, b"\x00")


def crc16(data):
    """CRC-16/MCRF4XX (reflected 0x8408, init 0xFFFF): the .hfb's outer and inner CRC, and what E3 checks."""
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc


def init(state):
    """The board as a unit is found: DIP SW1 and SW5 ON (as on both real units seen), application running."""
    if "eeprom" in state:
        return
    state["running"] = "application"
    state["eeprom"] = {
        "boot_flag": 1,              # 0x08080360: Bank 1 may boot Bank 2
        "bank2_crc": None,           # 0x08080370: CRC tag of Bank 2 (None: matches what is installed)
        "update_requested": 0,       # 0x08081350
        "app_version": APP_VERSION,  # 0x08081338: written by the application, reported by Bank 1
    }
    state["dipsw"] = [1, 0, 0, 0, 1, 0]  # SW1..SW6, 1 = ON
    state["sleep"] = 0x3C                # GetSleepSetting on a real unit (passthrough capture)


def keyboard_mode(state):
    """The active profile: DIP SW1 and SW2 (0 HHK, 1 Mac, 2 Lite, 3 Secret). A real unit with SW1 ON reports 1."""
    d = state["dipsw"]
    return d[0] | d[1] << 1


def keyboard_info(state, running_state):
    # 55 55 02 00 00 39, then: 6..26 type number, 26..30 revision, 30..46 serial, 46..50 app version,
    # 54..58 boot version, 62 running firmware (0 application, 1 updater).
    b = bytearray(reply(0x02, bytes(0x39)))
    b[6:26] = ascii_field(TYPE_NUMBER, 20)
    b[26:30] = ascii_field(REVISION, 4)
    b[30:46] = ascii_field(SERIAL, 16)
    b[46:50] = state["eeprom"]["app_version"]
    b[54:58] = BOOT_VERSION
    b[62] = running_state
    return bytes(b)


def dipsw_info(state):
    """12 bytes: one per switch (1 = ON), then 6 zeros."""
    return reply(0x05, bytes(state["dipsw"]) + bytes(6))


def factory_keymap(mode, fn):
    """Factory default, captured from the tool's factory reset (served for every profile; guess for profiles other
    than 0). The shortcut maps (mode | 0x10) are empty on a real unit (passthrough capture)."""
    if mode & 0x10:
        return bytes(128)
    f = json.loads(FACTORY.read_text())
    return bytes.fromhex(f["fn"] if fn else f["standard"])


def get_keymap(state, payload):
    mode, fn = (payload[0], payload[1]) if len(payload) >= 2 else (0, 0)
    km = state.setdefault("keymap", {}).get((mode, fn)) or factory_keymap(mode, fn)
    return [reply(0x87, km[0:58], chunk=0x41), reply(0x87, km[58:116], chunk=0x82),
            reply(0x87, km[116:128], chunk=0xC3)]


def set_keymap(state, chunk, payload):
    """Chunk 0x41 = mode, fn + positions 0..56; 0x82 = 57..115; 0xC3 = 116..127. Every chunk is acked."""
    if chunk == 0x41:
        state["write_key"] = (payload[0], payload[1]) if len(payload) >= 2 else (0, 0)
        state["write_buf"] = bytearray(payload[2:])
    else:
        state.setdefault("write_buf", bytearray()).extend(payload)
    if chunk == 0xC3 and len(state["write_buf"]) == 128 and "write_key" in state:
        state.setdefault("keymap", {})[state["write_key"]] = bytes(state["write_buf"])
        print(f"=== stored keymap mode {state['write_key'][0]:#04x} fn {state['write_key'][1]}")
    return reply(0x86)


def restart(state, after=2.0):
    """The firmware resets: the device drops off USB and Bank 1 decides what runs (0x800dae4). Bank 2 runs only when
    the boot flag is 1 and Bank 2's CRC matches its tag (the calibration-valid flag, also checked, is set on real
    units). Back on the bus after about 2 s (guess: Bank 1 waits up to 10 s for the nRF52832 at power-up)."""
    e = state["eeprom"]
    to_app = e["boot_flag"] == 1 and e["bank2_crc"] in (None, state.get("bank2_written_crc"))
    state["running"] = "application" if to_app else "updater"
    state.pop("update", None)
    state["reenumerate"] = {"after": 0.3 if state.get("fast") else after, "as": None if to_app else "updater"}
    print(f"=== reset: back as the {state['running']}")


def redact(iface, data):
    """Keep vendor firmware out of capture logs: drop the data bytes of E2 (firmware block) packets."""
    if iface == VENDOR_IF and data[:3] == b"\xaa\xaa\xe2":
        return bytes(data[:7])
    return data


def handle(iface, data, state):
    if iface != VENDOR_IF or len(data) < 5 or data[0:2] != b"\xaa\xaa":
        return []
    init(state)
    cmd, chunk, n = data[2], data[3], data[4]
    payload = bytes(data[5:5 + n])
    bare = chunk == 0 and n == 0
    if state["running"] == "application":
        replies = application(state, cmd, chunk, n, payload, bare)
    else:
        replies = updater(state, cmd, chunk, n, payload, bare, data)
    return [(iface, r) for r in replies]


def handoff(state, bare):
    """E0: only the bare request. Writes three EEPROM words (boot flag 0, CRC tag 0, update requested 1), acks,
    and resets into Bank 1. Both firmwares do the same."""
    if not bare:
        return [error(0xE0)]
    e = state["eeprom"]
    e["boot_flag"], e["bank2_crc"], e["update_requested"] = 0, 0, 1
    restart(state)
    return [reply(0xE0)]


def application(state, cmd, chunk, n, payload, bare):
    """The A2.49 application (dispatcher 0x0801aa20). Argument checks and the commands 03, E4, E5 and D0 were
    confirmed by running the real firmware in tools/hybrid-emu (2026-11-28)."""
    if state.get("nrf_update") is not None:  # after E5: only the Bluetooth-firmware update is served
        return nrf_update(state, cmd)
    if cmd == 0x01:  # NotifyApplicationState(0 = tool starting, 1 = done): len 1 only, otherwise no reply
        if n != 1:
            return []
        return [reply(0x01) if chunk == 0 else error(0x01)]
    if cmd == 0x02:  # GetKeyboardInformation
        return [keyboard_info(state, 0) if bare else error(0x02)]
    if cmd == 0x03:  # restore the factory keymaps of every profile (0x0801aad0), sleep back to 30 min
        if not bare:
            return [error(0x03)]
        state.pop("keymap", None)
        state["sleep"] = 30
        return [reply(0x03)]
    if cmd == 0x04:  # ConfirmKeymap
        return [reply(0x04) if bare else error(0x04)]
    if cmd == 0x05:  # GetDipswInformation
        return [dipsw_info(state) if bare else error(0x05)]
    if cmd == 0x06:  # GetKeyboardMode
        return [reply(0x06, bytes([keyboard_mode(state)]))]
    if cmd == 0x07:  # ResetDIPSW(slot): stores the DIP state (SW2-SW6) at 0x08080500 + 4 * (slot != 0)
        return [reply(0x07) if chunk == 0 and n == 1 else error(0x07)]
    if cmd == 0x08:  # ResetSleepSetting(minutes)
        if payload:
            state["sleep"] = payload[0]
        return [reply(0x08)]
    if cmd == 0x09:  # GetSleepSetting
        return [reply(0x09, bytes([state["sleep"]])) if bare else error(0x09)]
    if cmd == 0x86:
        return [set_keymap(state, chunk, payload)]
    if cmd == 0x87:  # GetKeymap(mode, fn): three chunks; chunk 0 and len 2 only
        if chunk != 0 or n != 2:
            return [error(0x87)]
        if payload[0] & 0x0F == 3:  # there is no fourth profile: no reply at all
            return []
        return get_keymap(state, payload)
    if cmd == 0xE0:
        return handoff(state, bare)
    if cmd == 0xE4:  # restart: acks, sets 0x08081350 = 1 (update requested), resets; comes back as the application
        if not bare:
            return [error(0xE4)]
        state["eeprom"]["update_requested"] = 1
        restart(state)
        return [reply(0xE4)]
    if cmd == 0xE5:  # Bluetooth-firmware update start (len 8); then E6 blocks
        if chunk != 0 or n != 8:
            return [error(0xE5)]
        state["nrf_update"] = 0
        return [reply(0xE5)]
    if cmd == 0xD0:  # bare: the application streams its own flash in 58-byte replies (not modelled: vendor code)
        return [] if not bare else [unknown()]
    if cmd in (0xE1, 0xE2, 0xE3, 0xE6, 0xE7):  # the update itself goes to Bank 1: the application refuses it
        return [error(cmd)]
    return [unknown()]


def nrf_update(state, cmd):
    """After E5: E6 answers with its packet count (like the updater's E2); other commands get an error with their own
    command byte (seen: 02). E7 and the nRF side are not modelled."""
    if cmd == 0xE6:
        count = state["nrf_update"]
        state["nrf_update"] = count + 1
        return [reply(0xE6, count.to_bytes(2, "little"))]
    return [error(cmd)]


def updater(state, cmd, chunk, n, payload, bare, data):
    """PFU's Bank 1 updater (dispatcher 0x800b3d8)."""
    up = state.get("update")
    if up is not None:  # after E1 only E2 and E3 are answered; anything else (E1 included) gets no reply
        if cmd == 0xE2:
            return e2(state, up, data, n)
        if cmd == 0xE3:
            return e3(state, up)
        print(f"--- updater in update mode: {cmd:#04x} gets no reply")
        return []

    if cmd == 0x01:  # chunk 0 and len 1 only; any other length gets no reply at all
        if n != 1:
            return []
        return [reply(0x01) if chunk == 0 else error(0x01)]
    if cmd == 0x02:
        return [keyboard_info(state, 1) if bare else error(0x02)]
    if cmd in (0x03, 0x04):
        return [reply(cmd) if bare else error(cmd)]
    if cmd == 0x05:
        return [dipsw_info(state) if bare else error(0x05)]
    if cmd == 0x06:
        return [reply(0x06, bytes([keyboard_mode(state)])) if bare else error(0x06)]
    if cmd == 0x07:
        return [reply(0x07) if chunk == 0 and n == 1 else error(0x07)]
    if cmd == 0x86:
        return [set_keymap(state, chunk, payload)]
    if cmd == 0x87:
        return get_keymap(state, payload)
    if cmd == 0xE0:  # Bank 1 comes back as itself
        return handoff(state, bare)
    if cmd == 0xE1:  # FirmupStart: checks only chunk 0 and len 8 (the size and outer CRC are not used)
        if chunk != 0 or n != 8:
            return [error(0xE1)]
        print(f"!!! E1: size {int.from_bytes(payload[0:4], 'little')}; erasing Bank 2")
        if not state.get("fast"):
            time.sleep(12)  # nRF link flush + SPI handshake + erase: E1's reply took about 13 s on hardware
        state["update"] = {"count": 0, "stream": bytearray()}
        state["eeprom"]["bank2_crc"] = 0
        state["bank2_written_crc"] = -1  # Bank 2 is erased: nothing matches until E3 succeeds
        return [reply(0xE1)]
    if cmd in (0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7):  # before E1
        return [error(cmd)]
    return [unknown()]  # 0x00, 0x08, 0x09 and anything else


def e2(state, up, data, n):
    """FirmupSend: <block LE16> <data>. The block number is not checked: data is taken in arrival order, and the
    reply carries the updater's own packet count (from 0), not the host's block number."""
    count = up["count"]
    up["stream"].extend(data[7:5 + n])
    up["count"] = count + 1
    if count >= NRF_FIRST_BLOCK and not state.get("fast"):
        time.sleep(0.03)  # the reply waits for the nRF52832's acknowledgement over SPI (guess: ~30 ms, which fits
        #                   the ~2 min 40 s a real install takes)
    return [reply(0xE2, count.to_bytes(2, "little"))]


def e3(state, up):
    """FirmupEnd: CRC-16 over all of Bank 2 (unwritten bytes read 0xFF) against the inner CRC, the stream's first
    two bytes. A mismatch is an error and the updater stays as it is. On success it stores the CRC tag; the boot
    flag is set only when the nRF section was sent too, so an STM32-only upload comes back in the updater."""
    stream = bytes(up["stream"])
    image = stream[2:STM32_STREAM].ljust(0x10000, b"\xff")
    inner = int.from_bytes(stream[0:2], "little") if len(stream) >= 2 else -1
    got = crc16(image)
    if got != inner:
        print(f"!!! E3: Bank 2 CRC {got:#06x} != inner CRC {inner:#06x}: refused, still in the updater")
        return [error(0xE3)]
    e = state["eeprom"]
    e["bank2_crc"] = state["bank2_written_crc"] = got
    nrf = len(stream) > STM32_STREAM
    if nrf:
        e["boot_flag"] = 1
        tail = stream.rstrip(b"\xff")  # the container ends "<model id> <version 4 B>" + 6 x FF
        if len(tail) >= 4:
            e["app_version"] = tail[-4:]  # the new application writes its version at boot
    out = FACTORY.parent / "captures" / f"firmware-upload-{len(stream)}B.bin"  # git-ignored (vendor binary)
    out.write_bytes(stream)
    print(f"=== E3 ok: {len(stream)} B ({'with' if nrf else 'without'} the nRF section), wrote {out.name}")
    restart(state)
    return [reply(0xE3)]
